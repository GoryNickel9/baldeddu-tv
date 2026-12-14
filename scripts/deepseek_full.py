"""Second, isolated experiment. Run in a private directory on the Pi."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import hashlib
import json
from pathlib import Path
import os
import random
import re
import sys
import threading
import time

if __package__:
    from . import deepseek_pilot as api
    from .deepseek_sample import clean
else:
    import deepseek_pilot as api
    from deepseek_sample import clean

LOCK = threading.Lock()
MAX_MICRO_USD = 500000  # reserve at peak rates, including incomplete calls
SIZE = 90
REVISION = """Rivedi questa tassonomia pilota con un campione più ampio della cronologia.
Accorpa le sovrapposizioni (finanza personale, medicina, animali, giochi), crea Scacchi
come sottocategoria dedicata, separa teatro e contenuti in diretta, conserva poker,
evita di generalizzare da un solo canale. Non usare generi come 'live', 'video', 'spettacolo'
da soli. Per scegliere nomi considera anche i titoli ricorrenti. """
RULES = """Classifica secondo il tema principale del video, in base al titolo e al contesto.
Il canale è un indizio secondario. Non dedurre il tema di un video ambiguo dal solo canale.
Rispondi con un oggetto JSON {"risultati":[[1,3],[2,0]]} con una coppia [posizione,codice]
per ogni posizione fornita, in ordine, senza omissioni o duplicati. Usa il codice numerico
della sottocategoria, 0 se mancano informazioni. Se fornita, la terza colonna è una breve
descrizione del video: ignora annunci, link e richieste promozionali. Tassonomia: """


def sanitized(vid, pair):
    def scrub(text, length):
        value = clean(text, length).replace(vid, "")
        return re.sub(r"\bUC[\w-]{22}\b|(?<!\w)@[\w.-]+|(?:\+?\d[\s-]*){9,}", "", value).strip()
    return [scrub(pair[0], 160), scrub(pair[1], 70)]


def ask(prompt, info, limit, validate, send):
    body = api.encode(dict(model=api.MODEL, thinking={"type":"disabled"}, temperature=0,
                           max_tokens=limit, response_format={"type":"json_object"},
                           messages=[dict(role="system", content=api.SYSTEM),
                                     dict(role="user", content=prompt+"\n"+api.encode(info).decode())]))
    dest = Path(hashlib.sha256(body).hexdigest()+".reply")
    if dest.exists():
        return validate(json.loads(dest.read_bytes()))
    if not send:
        raise RuntimeError("Cache miss")
    ledger = Path("costs.json")
    with LOCK:
        costs = json.loads(ledger.read_bytes()) if ledger.exists() else {}
        reserve = api.peak_cost(len(body)+512, 0, limit)
        if sum(x["peak"] for x in costs.values())+reserve > MAX_MICRO_USD:
            raise RuntimeError("Budget")
        key = str(time.time_ns())
        costs[key] = {"peak":reserve}
        api.save(ledger, api.encode(costs))
    response = api.request(body)
    stats = api.usage_key(response["usage"])
    stats["peak"] = api.peak_cost(stats["input"], stats["hit"], stats["output"])
    stats["at"] = response["created"]
    with LOCK:
        costs = json.loads(ledger.read_bytes())
        costs[key] = stats
        api.save(ledger, api.encode(costs))
    choice = response["choices"][0]
    if choice["finish_reason"] != "stop":
        raise ValueError("Incomplete response")
    data = json.loads(choice["message"]["content"])
    api.save(dest, api.encode(data))
    result = validate(data)
    return result


def consolidate(data):
    """Review overlap in the December taxonomy without enforcing exact model wording."""
    tree = dict(data["categorie"])
    if "Geografia e luoghi" in tree and "Viaggi e turismo" in tree:
        tree["Viaggi e geografia"] = tree.pop("Viaggi e turismo") + tree.pop("Geografia e luoghi")
    for cat, drop in [("Divulgazione scientifica", "Medicina e salute"),
                      ("Economia e finanza", "Lavoro e carriere"),
                      ("Musica e spettacolo", "Contenuti in diretta"),
                      ("Salute e benessere", "Fitness e recupero"),
                      ("Cinema e serie TV", "Analisi e critica cinematografica")]:
        if drop in tree.get(cat, []):
            tree[cat] = [v for v in tree[cat] if v != drop]
    if "Economia e finanza" in tree and "Fisco e tasse" not in tree["Economia e finanza"]:
        tree["Economia e finanza"] = tree["Economia e finanza"] + ["Fisco e tasse"]
    if "Musica e spettacolo" in tree and "Musica e arti dello spettacolo" not in tree:
        tree["Musica e arti dello spettacolo"] = tree.pop("Musica e spettacolo")
    rename = {"Biologia e natura":"Biologia e genetica", "Geopolitica e esteri":"Geopolitica e politica estera"}
    return api.taxonomy({"categorie": {k:[rename.get(v,v) for v in values] for k,values in tree.items()}})


def revise(rows, send):
    if Path("tree.json").exists():
        return api.taxonomy(json.loads(Path("tree.json").read_bytes()))
    old = Path("../deepseek-pilot-500-v1")
    _, codes, _, _ = api.run(old)
    tree = {}
    for cat, topic in codes.values():
        tree.setdefault(cat, []).append(topic)
    sample = random.Random(15).sample([v for v in rows.values() if v[0]], min(950, sum(bool(v[0]) for v in rows.values())))
    revised = ask("Vincolo: usa esattamente 20 categorie e 5 sottocategorie ciascuna. "+REVISION+api.TREE, dict(pilota=tree, titoli=sample), 5000, consolidate, send)
    tree = {}
    for cat, topic in revised.values():
        tree.setdefault(cat, []).append(topic)
    api.save(Path("tree.json"), api.encode(dict(categorie=tree)))
    return revised


def classify(rows, codes, phase, send):
    path = Path(phase+".json")
    done = json.loads(path.read_bytes()) if path.exists() else {}
    todo = [k for k in rows if rows[k][0] and k not in done]
    random.Random(23).shuffle(todo)
    prompt = RULES+api.encode(codes).decode()
    def work(ids):
        payload = dict(enumerate((rows[k] for k in ids), 1))
        try:
            labels = ask(prompt, payload, 1600, lambda v: api.assignments(v, codes, len(ids)), send)
        except (ValueError, KeyError, TypeError):
            if len(ids) <= 12:
                raise
            mid = len(ids)//2
            work(ids[:mid])
            work(ids[mid:])
            return
        with LOCK:
            done.update(zip(ids, labels, strict=True))
            api.save(path, api.encode(done))
            if len(done) % 900 == 0:
                print(phase, len(done), Counter(done.values())[0], flush=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(work, [todo[i:i+SIZE] for i in range(0,len(todo),SIZE)]))
    print(phase, len(done), Counter(done.values())[0], flush=True)
    return done


def main():
    import fcntl
    os.umask(0o077)
    lock = open("full.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    send = "--send" in sys.argv
    rows = {k:sanitized(k,v) for k,v in json.loads(Path("history.json").read_bytes()).items()}
    codes = revise(rows, send)
    print("Topics", len(codes), flush=True)
    if "--revise" in sys.argv:
        return
    first = classify(rows, codes, "initial", send)
    if "--descriptions" in sys.argv:
        extra = json.loads(Path("metadata.json").read_bytes())
        todo = {k: v for k,v in extra.items() if not first.get(k) and v and (v[2] or not rows[k][0])}
        classify(todo, codes, "second", send)


if __name__ == "__main__":
    main()
