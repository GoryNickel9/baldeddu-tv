"""Host-side classifier. Only provision explicitly authorized, split accounts."""
import argparse
import hashlib
from collections import Counter, defaultdict
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

if __package__:
    from .deepseek_full import api, RULES, sanitized
    from .topics_discovery import discover
    from .topics_train import train, _topic_local
    from server.parts.topic_local import _linear_load
else:
    from deepseek_full import api, RULES, sanitized
    from topics_discovery import discover
    from topics_train import train, _topic_local
    from topic_local import _linear_load

MONTHLY = 5_000_000  # micro USD, both formats together
BATCH = 50
KINDS = ("long", "short")


def read(path):
    return json.loads(path.read_bytes())


def dominant(table, minimum, ratio):
    out = {}
    for key, counts in table.items():
        topic, n = counts.most_common(1)[0]
        if n >= minimum and n >= ratio*sum(counts.values()):
            out[key] = topic
    return out


def prepare(root, user):
    tree = api.taxonomy(read(root/"tree.json"))
    channels = read(root/"channels.json")["ids"]
    labels, parents = {}, {}
    for number, (parent, name) in tree.items():
        key = str(number)
        labels["c:"+parent] = parent
        labels[key] = name
        parents[key] = "c:"+parent
    if len(set(labels.values())) != len(labels):
        raise ValueError("Ambiguous category labels")
    data = dict(version=1, owner=user, labels=labels, parents=parents)
    for kind in KINDS:
        folder = root if kind == "long" else root/"shorts"
        if api.taxonomy(read(folder/"tree.json")) != tree:
            raise ValueError("Different taxonomy")
        ids = read(folder/"initial.json")
        if kind == "long":
            ids.update(read(folder/"second.json"))
        by_channel, terms = defaultdict(Counter), defaultdict(Counter)
        history = read(folder/"history.json")
        for vid, code in ids.items():
            if not code:
                continue
            if code not in tree:
                raise ValueError("Unknown topic")
            if channels.get(vid):
                by_channel[channels[vid]][str(code)] += 1
            for term in set(re.findall(r"[^\W_]{4,}", history[vid][0].casefold())):
                terms[term][str(code)] += 1
        data[kind] = dict(ids={k:str(v) if v else "" for k,v in ids.items()},
                          history=dict(Counter(str(v) for v in ids.values() if v)),
                          seedIds=dict.fromkeys(ids, 1),
                          channels=dominant(by_channel, 3, 0.7), clues=dominant(terms, 5, 0.85))
    if data["long"]["ids"].keys() & data["short"]["ids"].keys():
        raise ValueError("Overlapping formats")
    return data


def classify(pairs, catalog, ledger, limit=MONTHLY):
    codes = {int(k): [catalog["labels"][p], catalog["labels"][k]] for k,p in catalog["parents"].items()}
    text = RULES+api.encode(codes).decode()+"\n"+api.encode(dict(enumerate(pairs,1))).decode()
    result = completion(text, ledger, limit, 1024)
    return api.assignments(result, codes, len(pairs))


def completion(text, ledger, limit, max_tokens):
    body = api.encode(dict(model=api.MODEL, thinking={"type":"disabled"}, temperature=0,
                           max_tokens=max_tokens, response_format={"type":"json_object"},
                           messages=[dict(role="system", content=api.SYSTEM), dict(role="user",content=text)]))
    # Charge the entire reservation on an ambiguous failure, including process death.
    book = read(ledger) if ledger.exists() else {}
    month = datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m")
    reserve = api.peak_cost(len(body)+2048, 0, max_tokens)
    if book.get(month, 0)+reserve > limit:
        raise RuntimeError("Monthly classification budget reached")
    book[month] = book.get(month, 0)+reserve
    api.save(ledger, api.encode(book))
    result = api.request(body)
    u = api.usage_key(result["usage"])
    book[month] += api.peak_cost(u["input"], u["hit"], u["output"])-reserve
    api.save(ledger, api.encode(book))
    print("DeepSeek tokens", u["input"], u["hit"], u["output"])
    choice = result["choices"][0]
    if choice["finish_reason"] != "stop":
        raise ValueError("Truncated classification")
    return json.loads(choice["message"]["content"])


def collect_examples(data, snapshot, path):
    """Keep labels separate from feedback, history, scores and server responses."""
    if not enabled(data, snapshot) or data.get("preview") is not True:
        return None
    samples = read(path) if path.exists() else dict(owner=data["owner"], long={}, short={}, revision=0)
    if samples["owner"] != data["owner"]:
        raise ValueError("Wrong training account")
    before = samples["revision"]
    for kind in KINDS:
        lane = data[kind]
        examples = samples[kind]
        rows = {**snapshot.get("candidates", {}).get(kind, {}),
                **snapshot.get("history", {}).get(kind, {})}
        for vid, row in rows.items():
            code = lane.get("predicted", {}).get(vid)
            if vid in lane.get("confirmed", {}):
                code = lane["ids"].get(vid)
            if (not code or code not in data["parents"] or vid in data.get("musicOnly", {})
                    or vid in lane["seedIds"] or vid in examples):
                continue
            pair = sanitized(vid, row[:2])
            if pair[0]:
                examples[vid] = [*pair, code]
                samples["revision"] += 1
        if len(examples) > 20000:
            samples[kind] = dict(list(examples.items())[-20000:])
    if before != samples["revision"]:
        api.save(path, api.encode(samples))
    return samples["revision"]


def refresh_linear(data, snapshot):
    if not data.get("linearOptIn"):
        return
    revision = collect_examples(data, snapshot, Path("topics.examples.json"))
    if revision is None:
        return
    model = Path("topics.linear.json")
    if not model.exists() or revision - data.get("linearRevision", 0) >= 200:
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        subprocess.run(["hybrid-env/bin/python", "-B", "topics_linear.py"],
                       check=True, env=env, timeout=220)
    raw = model.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if data.get("linear") != digest:
        doc = json.loads(raw)
        if doc["owner"] != data["owner"] or doc["version"] != 1:
            raise ValueError("Wrong model")
        data.update(linear=digest, linearRevision=doc["revision"])


def preview(data, snapshot, ledger, guard):
    """Classify candidates after watched items. No exposure contributes to scores."""
    if not enabled(data, snapshot) or data.get("preview") is not True:
        return 0
    count = 0
    for kind in KINDS:
        lane = data[kind]
        cache = lane.setdefault("predicted", {})
        todo = {}
        for vid, row in snapshot.get("candidates", {}).get(kind, {}).items():
            if vid in cache or vid in lane["ids"] or not re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
                continue
            safe = sanitized(vid, row)
            if safe[0] and not _topic_local(lane.get("localRules"), *safe, lane.get("_linear")):
                todo[vid] = safe
            if len(todo) == BATCH:
                break
        if not todo:
            continue
        if guard:
            guard(kind, todo, "candidates")
        try:
            values = classify(list(todo.values()), data, ledger, limit=MONTHLY-1_000_000)
        except (RuntimeError, ValueError, OSError) as exc:
            print("Candidate classification deferred", type(exc).__name__)
            continue
        for vid, code in zip(todo, values, strict=True):
            cache[vid] = str(code) if code else ""
            count += 1
        if len(cache) > 20000:
            lane["predicted"] = dict(list(cache.items())[-20000:])
    return count


def enabled(data, snapshot):
    return (bool(data.get("owner")) and data["owner"] == snapshot.get("owner")
            and snapshot.get("authorized") is True and snapshot.get("learn") is True
            and snapshot.get("home") is True and snapshot.get("hasHistory", any(snapshot.get("history", {}).get(k) for k in KINDS)))


def update(data, snapshot, ledger, guard=None, attempts=None):
    if not enabled(data, snapshot):
        return 0
    count = 0
    for kind in KINDS:
        history = snapshot["history"].get(kind, {})
        cache = data[kind]["ids"]
        todo = {}
        for vid in snapshot.get(kind, {}):
            if vid in cache or not re.fullmatch(r"[\w-]{11}", vid):
                continue
            if vid not in history:
                continue
            predicted = data[kind].get("predicted", {})
            if vid in predicted:
                cache[vid] = predicted.pop(vid)
                if cache[vid]:
                    data[kind].setdefault("confirmed", {})[vid] = True
                count += 1
                continue
            safe = sanitized(vid, history[vid][:2])
            local = _topic_local(data[kind].get("localRules"), *safe, data[kind].get("_linear"))
            if local:
                cache[vid] = local
                count += 1
            elif safe[0]:
                todo[vid] = safe
            if len(todo) == BATCH:
                break
        if todo:
            if guard:
                guard(kind, todo)
            try:
                values = classify(list(todo.values()), data, ledger)
            except (RuntimeError, ValueError, OSError) as exc:
                print("History classification deferred", type(exc).__name__)
            else:
                for vid, code in zip(todo, values, strict=True):
                    cache[vid] = str(code) if code else ""
                    if code:
                        data[kind].setdefault("confirmed", {})[vid] = True
                    count += 1
        def ask(prompt, payload):
            if guard:
                guard(kind, history)
            try:
                return completion(prompt+"\n"+api.encode(payload).decode(), ledger, MONTHLY, 2500)
            except RuntimeError as exc:
                # The guard above must still abort on revoked consent.
                raise OSError("Remote discovery unavailable") from exc

        unresolved = {vid for vid in history if cache.get(vid) == ""}
        try:
            added = discover(data, kind, history, ask, attempts=attempts)
        except (ValueError, OSError) as exc:
            print("Discovery deferred", type(exc).__name__)
        else:
            count += added
            if added:
                for vid in unresolved:
                    if cache.get(vid) and vid not in data[kind]["seedIds"]:
                        data[kind].setdefault("confirmed", {})[vid] = True
    return count + preview(data, snapshot, ledger, guard)


# Return local metadata only for relevant history entries. Do not trust a
# client-supplied title or the request's claimed format over stored history.
READ = """
import sys,json,pathlib,time,re
sys.path.insert(0,"/app/server")
import tubehaus_server as server
user=sys.argv[1]
p=pathlib.Path('/data/users')/user
state=json.loads((p/'shorts.json').read_bytes())
data=state.get('taxonomy_v1',{})
catalog=json.loads((p/'topics.catalog.json').read_bytes())
if not (catalog.get('owner')==user and data and 'format_profiles_v1' in state
        and state.get('home') is True and state.get('learn') is True):
    print('{}')
    sys.exit()
known=server._yt_known_shorts(state.get("seen",{}))
history={"long":{},"short":{}}
has_history=False
pending={kind:data.get(kind,{}).get("pending",{}) for kind in history}
for row in json.loads((p/'ytlib.json').read_bytes()).get("hist",[]):
    if not isinstance(row,dict): continue
    vid=row.get("id")
    kind=server._yt_kind(row,known)
    if kind not in history or not isinstance(vid,str) or not row.get("title"): continue
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}",vid) or vid in catalog.get("musicOnly",{}): continue
    has_history=True
    if not (vid in pending[kind] or catalog[kind]["ids"].get(vid)==""
            or vid in catalog[kind].get("confirmed",{})): continue
    if not data.get("seed") and vid not in data[kind].get("events",{}): continue
    history[kind][vid]=[row["title"],row.get("author",""),row.get("authorId","")]
candidates={}
if has_history and catalog.get("preview") is True:
    for kind in history:
        path=p/("topics.queue."+kind+".json")
        if path.is_file():
            candidates[kind]={vid:row[1:] for vid,row in json.loads(path.read_bytes()).items()
                              if row[0]>max(time.time()-86400,state.get("resetAt",0),state.get("homeAt",0))}
print(json.dumps(dict(owner=user,authorized=True,learn=True,home=True,history=history,
                      hasHistory=has_history,candidates=candidates,
                      **{k:list(v) for k,v in pending.items()})))
"""
PUBLISH = """
import sys,json,pathlib,os
p=pathlib.Path('/data/users')/sys.argv[1]
if not (p/'shorts.json').is_file(): raise ValueError()
content=sys.stdin.buffer.read()
if json.loads(content)['owner']!=sys.argv[1]: raise ValueError()
os.umask(0o077)
filename=sys.argv[2] if len(sys.argv)>2 else "topics.catalog.json"
if filename not in ("topics.catalog.json","topics.linear.json"): raise ValueError()
tmp=p/(filename+".tmp")
tmp.write_bytes(content)
tmp.replace(p/filename)
"""


def main():
    import fcntl
    parser = argparse.ArgumentParser()
    parser.add_argument("user")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--tick", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9_]{3,24}", args.user):
        raise ValueError("Invalid user")
    os.umask(0o077)
    lock = open("topics.lock","a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    path = Path("catalog.json")
    if args.prepare:
        if path.exists():
            raise ValueError("Catalog already exists")
        api.save(path, api.encode(prepare(Path.cwd(), args.user)))
    data = read(path)
    if data["owner"] != args.user:
        raise ValueError("Catalog belongs to another account")
    cmd = ["docker", "exec", "-i", "baldeddu-tv-server-1", "python3", "-B", "-c"]
    if args.train:
        train(Path.cwd(), data)
        data.pop("trainedOn", None)
        api.save(path, api.encode(data))
    if args.tick:
        def snapshot_now():
            if not Path("consent").is_file() or Path("consent").read_text().strip() != args.user:
                return {}
            return json.loads(subprocess.check_output(cmd+[READ,args.user]))

        snapshot = snapshot_now()
        if not enabled(data, snapshot):
            return

        def guard(kind, rows, section="history"):
            current = snapshot_now()
            if not enabled(data, current) or any(
                current.get(section, {}).get(kind, {}).get(vid) != snapshot[section][kind][vid] for vid in rows
            ):
                raise RuntimeError("Account history changed, retry on the next tick")

        before = api.encode(data)
        model_file = Path("topics.linear.json")
        if data.get("linear") and model_file.exists():
            for kind, model in _linear_load(model_file.read_bytes(), data).items():
                data[kind]["_linear"] = model
        count = update(data, snapshot, Path("monthly.json"), guard, Path("reviews.json"))
        for kind in KINDS:
            data[kind].pop("_linear", None)
        try:
            refresh_linear(data, snapshot)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print("Model refresh deferred", type(exc).__name__)
        if any("localRules" in data[k] for k in KINDS):
            # Learn only from actual watches labeled by DeepSeek. The candidate
            # cache and our own predictions must never reinforce themselves.
            signature = {k: sorted(v for v in data[k].get("confirmed", {})
                                   if v in snapshot["history"].get(k, {})) for k in KINDS}
            counts = {k: sum(data[k]["history"].values()) for k in KINDS}
            stamp = hashlib.sha256(api.encode([signature, counts])).hexdigest()
            if data.get("trainedOn") != stamp:
                train(Path.cwd(), data, recent=snapshot["history"])
                data["trainedOn"] = stamp
        if api.encode(data) != before:
            Path("publish.pending").touch()
            api.save(path, api.encode(data))
        elif not args.publish and not Path("publish.pending").exists():
            return
        print("Classified", count)
    marker = Path("publish.pending")
    if args.publish or args.tick:
        marker.touch()
        model_marker = Path("published.linear")
        if data.get("linear") and (args.publish or not model_marker.exists()
                                   or model_marker.read_text() != data["linear"]):
            raw = Path("topics.linear.json").read_bytes()
            if hashlib.sha256(raw).hexdigest() != data["linear"]:
                raise ValueError("Invalid model checksum")
            subprocess.run(cmd+[PUBLISH,args.user,"topics.linear.json"],input=raw,check=True)
            model_marker.write_text(data["linear"])
        subprocess.run(cmd+[PUBLISH,args.user],input=api.encode(data),check=True)
        marker.unlink()


if __name__ == "__main__":
    main()
