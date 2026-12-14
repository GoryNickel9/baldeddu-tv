"""Host-side classifier. Only provision explicitly authorized, split accounts."""
import argparse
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
else:
    from deepseek_full import api, RULES, sanitized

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
    body = api.encode(dict(model=api.MODEL, thinking={"type":"disabled"}, temperature=0,
                           max_tokens=1024, response_format={"type":"json_object"},
                           messages=[dict(role="system", content=api.SYSTEM), dict(role="user",content=text)]))
    # Charge the entire reservation on an ambiguous failure, including process death.
    book = read(ledger) if ledger.exists() else {}
    month = datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m")
    reserve = api.peak_cost(len(body)+2048, 0, 1024)
    if book.get(month, 0)+reserve > limit:
        raise RuntimeError("Monthly classification budget reached")
    book[month] = book.get(month, 0)+reserve
    api.save(ledger, api.encode(book))
    result = api.request(body)
    u = api.usage_key(result["usage"])
    book[month] += api.peak_cost(u["input"], u["hit"], u["output"])-reserve
    api.save(ledger, api.encode(book))
    choice = result["choices"][0]
    if choice["finish_reason"] != "stop":
        raise ValueError("Truncated classification")
    return api.assignments(json.loads(choice["message"]["content"]), codes, len(pairs))


def update(data, snapshot, ledger):
    if not snapshot.get("learn") or not snapshot.get("home"):
        return 0
    count = 0
    for kind in KINDS:
        cache = data[kind]["ids"]
        todo = {}
        for vid, pair in snapshot.get(kind, {}).items():
            if vid in cache or not re.fullmatch(r"[\w-]{11}", vid):
                continue
            safe = sanitized(vid, pair)
            if safe[0]:
                todo[vid] = safe
            if len(todo) == BATCH:
                break
        if todo:
            values = classify(list(todo.values()), data, ledger)
            for vid, code in zip(todo, values, strict=True):
                cache[vid] = str(code) if code else ""
                count += 1
    return count


# The key stays on the host. Read only the queue and switches from the container.
READ = """
import sys,json,pathlib
p=pathlib.Path('/data/users')/sys.argv[1]
state=json.loads((p/'shorts.json').read_bytes())
data=state.get('taxonomy_v1',{})
print(json.dumps(dict(learn=state.get('learn') and 'format_profiles_v1' in state,
 home=state.get('home'), **{k:data.get(k,{}).get('pending',{}) for k in ('long','short')})))
"""
PUBLISH = """
import sys,json,pathlib,os
p=pathlib.Path('/data/users')/sys.argv[1]
if not (p/'shorts.json').is_file(): raise ValueError()
content=sys.stdin.buffer.read()
if json.loads(content)['owner']!=sys.argv[1]: raise ValueError()
os.umask(0o077)
tmp=p/'topics.catalog.tmp'
tmp.write_bytes(content)
tmp.replace(p/'topics.catalog.json')
"""


def main():
    import fcntl
    parser = argparse.ArgumentParser()
    parser.add_argument("user")
    parser.add_argument("--prepare", action="store_true")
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
    if args.tick:
        snapshot = json.loads(subprocess.check_output(cmd+[READ,args.user]))
        count = update(data, snapshot, Path("monthly.json"))
        if count:
            api.save(path, api.encode(data))
        elif not args.publish and not Path("publish.pending").exists():
            return
        print("Classified", count)
    marker = Path("publish.pending")
    if args.publish or args.tick:
        marker.touch()
        subprocess.run(cmd+[PUBLISH,args.user],input=api.encode(data),check=True)
        marker.unlink()


if __name__ == "__main__":
    main()
