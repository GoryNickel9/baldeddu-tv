"""One-off approved validation and rare-class review. No writes to application data or models."""

import ast
import sys
import os
import json
import fcntl
import subprocess
import re
import hashlib
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
from research.offline.offline_balanced_sample import ids, catalog
from research.offline.offline_joint_compare import ROOT, read, datasets
import scripts.deepseek_pilot as api

LIVE = ROOT.parent / "deepseek-full-v1"
OUT = ROOT / ("rare113" if "--rare" in sys.argv else "validation113")
BATCH = 60
LIMIT = 1300
MONTH = "2026-12"


def guard():
    from research.paths import container_name

    user = catalog["owner"]
    assert re.fullmatch(r"[a-z0-9_]{3,24}", user) and (LIVE / "consent").read_text().strip() == user
    assert datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m") == MONTH
    code = next(
        ast.literal_eval(x.value)
        for x in ast.parse((LIVE / "topics_service.py").read_text()).body
        if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == "READ"
    )
    s = json.loads(
        subprocess.check_output(
            [
                "docker",
                "exec",
                "-i",
                container_name("SERVER"),
                "python3",
                "-B",
                "-c",
                code,
                user,
            ]
        )
    )
    assert s["owner"] == user and all(
        s[k] is True for k in ("authorized", "learn", "home", "hasHistory")
    )


def account(delta):
    from research.paths import monthly_limit

    with (LIVE / "topics.lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = LIVE / "monthly.json"
        book = read(path)
        v = book[MONTH] + delta
        extra = sum(read(ROOT.parent / "deepseek-pilot-500-v1/budget.json").values()) + sum(
            c["peak"] for p in (LIVE, LIVE / "shorts") for c in read(p / "costs.json").values()
        )
        if v < 0 or v + extra > monthly_limit():
            raise RuntimeError("Monthly cap")
        if delta:
            api.save(path, api.encode({**book, MONTH: v}))
        return v + extra


def review():
    guard()
    tax = read(ROOT / "approved113.json")["voci"]
    blocks = datasets()
    if "--rare" in sys.argv:
        from research.offline.offline_rare113 import rare_pool

        pool = rare_pool()
        train = list(pool)
        assert not set(train).intersection(sum(blocks.values(), []))
    else:
        pool = ids
        train = blocks["cal"] + blocks["prior"] + blocks["fresh"]
        assert len(set(train)) == len(train) == 4599
    live = read(LIVE / "catalog.json")
    assert live["owner"] == catalog["owner"]
    assert not any(
        k in live["short"]["ids"]
        or k in live["musicOnly"]
        or re.search(r"#shorts?\b", pool[k][0], re.I)
        for k in train
    )
    codes = {v["id"]: [v["categoria"], v["nome"]] for v in tax}
    rules = {v["id"]: v["criterio"] for v in tax if v["azione"] == "Chiarisci"}
    system = (
        api.SYSTEM
        + """
Classifica ciascun video indipendentemente con un codice del catalogo. Applica le definizioni vincolanti. La popolarità non è un tema. 117 solo per musica e concerti. Per podcast e interviste scegli il tema concreto, 118 solo se il tema resta ignoto. Se mancano elementi sufficienti per classificare usa 0. Rispondi con un oggetto JSON che associa ciascun numero progressivo al codice intero, senza spiegazioni. Esempio {"1":42,"2":0}.
Catalogo e regole:
"""
        + api.encode([codes, rules]).decode()
    )

    def prepare(keys):
        data = {i: pool[k][:2] for i, k in enumerate(keys, 1)}
        body = api.encode(
            dict(
                model="deepseek-flash",
                thinking={"type": "disabled"},
                temperature=0,
                max_tokens=LIMIT,
                response_format={"type": "json_object"},
                messages=[
                    dict(role="system", content=system),
                    dict(role="user", content=api.encode(data).decode()),
                ],
            )
        )
        return keys, body, OUT / (hashlib.sha256(body).hexdigest() + ".json")

    jobs = [prepare(train[i : i + BATCH]) for i in range(0, len(train), BATCH)]

    def reserve(b):
        return api.peak_cost(len(b) + 2048, 0, LIMIT)

    todo = [j for j in jobs if not j[2].exists()]
    print(
        "batches, pending, reserve, total before",
        len(jobs),
        len(todo),
        sum(reserve(b) for _, b, _ in todo),
        account(0),
        flush=True,
    )
    if "--run" not in sys.argv:
        return
    spend = OUT / "charged.json"
    charged = read(spend) if spend.exists() else {}

    def call(job):
        keys, body, path = job
        result = api.request(body)
        u = api.usage_key(result["usage"])
        cost = api.peak_cost(u["input"], u["hit"], u["output"])
        assert cost <= reserve(body)
        choice = result["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("truncated")
        a = json.loads(choice["message"]["content"])
        assert set(a) == set(map(str, range(1, len(keys) + 1)))
        assert all(type(x) is int and (x == 0 or x in codes) for x in a.values())
        api.save(
            path,
            api.encode(
                dict(
                    outputs=[a[str(i)] for i in range(1, len(keys) + 1)],
                    usage=u,
                    cost=cost,
                )
            ),
        )
        return cost

    with ThreadPoolExecutor(max_workers=5) as executor:
        for i in range(0, len(todo), 5):
            guard()
            group = todo[i : i + 5]
            total = sum(reserve(b) for _, b, _ in group)
            if sum(charged.values()) + total > 1000000:
                raise RuntimeError("Experiment cap")
            ticket = str(time.time_ns())
            charged[ticket] = total
            api.save(spend, api.encode(charged))
            account(total)
            actual = 0
            for j, future in [(j, executor.submit(call, j)) for j in group]:
                try:
                    actual += future.result()
                except Exception as e:
                    print("reserved failure", type(e).__name__, flush=True)
                    actual += reserve(j[1])
            account(actual - total)
            charged[ticket] = actual
            api.save(spend, api.encode(charged))
            print(i + len(group), sum(charged.values()), flush=True)
    labels = {}
    usage = Counter()
    for keys, _, path in jobs:
        if not path.exists():
            raise RuntimeError("Incomplete. Resume missing batches only.")
        batch = read(path)
        labels.update(zip(keys, batch["outputs"], strict=True))
        usage.update(batch["usage"])
    assert set(labels) == set(train)
    api.save(OUT / "labels.json", api.encode(labels))
    summary = dict(
        usage=usage,
        charged=sum(charged.values()),
        monthly=account(0),
        pairs=Counter((pool[k][2] + "-" + str(x)) for k, x in labels.items()),
    )
    api.save(OUT / "summary.json", api.encode(summary))
    print(usage, summary["monthly"])


if __name__ == "__main__":
    if "--rare" in sys.argv:
        from research.offline.offline_rare113 import D

        OUT = D
    os.umask(0o077)
    OUT.mkdir(exist_ok=True)
    with (OUT / "lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        review()
