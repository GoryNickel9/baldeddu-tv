"""Read-only diagnosis of the frozen quota90 decisions. No API calls."""

from collections import Counter, defaultdict
import json
import subprocess
import numpy as np
from research.offline.offline_balanced_sample import parents, catalog, RESERVED
from research.offline.offline_joint_compare import ROOT, choice, read
from research.offline.offline_neighbours113 import family

D = ROOT / "unseen2000"
SPECIAL = {
    "0": "Tema incerto",
    "117": "Musica e concerti",
    "118": "Podcast e interviste",
}


def arrays(file):
    with np.load(D / file, allow_pickle=False) as z:
        return dict(z)


def main():
    for path in [
        "unseen2000.sha256",
        "unseen2000/predictions.sha256",
        "unseen2000/frozen.sha256",
    ]:
        subprocess.run(["sha256sum", "--quiet", "-c", path], check=True)
    d, q, c = map(arrays, ["predictions.npz", "query.npz", "coverage.npz"])
    keys = d["keys"]
    ref = read(D / "labels.json")
    meta = read(D / "meta.json")
    assert len(set(keys)) == len(keys) == 2000 and np.array_equal(keys, q["keys"])
    y = np.array([str(ref[k]) for k in keys])
    assert set(y) <= set(parents) | set(SPECIAL)
    names = catalog["labels"]
    membership = (family(q["leaves"])[:, None] == q["branches"]).astype(float)
    inputs = [q["prob"], q["lexical"] @ membership, q["knn"] @ membership]
    mix = 0.6 * inputs[0] + 0.2 * inputs[1] + 0.2 * inputs[2]
    votes = np.array([choice(x, q["branches"])[0] for x in inputs]).T
    mixed = choice(mix, q["branches"])[0]
    stages = ["adaptive"] + ["quota" + str(n) for n in [25, 40, 50, 60, 70, 80, 90]]
    out = np.where(d["explicit"], "", np.where(d["leaf"] != "", d["leaf"], c["quota90"]))
    errors = []
    totals = Counter()
    assigned = Counter()
    bands = Counter()
    missed = Counter()
    alternatives = {m: Counter() for m in ["Principale", "Lessicale", "Vicini", "Seconda scelta"]}
    channels = set()
    byyt = defaultdict(Counter)
    for i, k in enumerate(keys):
        fine = bool(d["leaf"][i])
        target = parents.get(y[i], "")
        label = SPECIAL[y[i]] if y[i] in SPECIAL else names[target]
        if not out[i]:
            missed[label] += 1
            continue
        pred = parents[out[i]] if fine else out[i]
        stage = next(s for s in stages if fine or c[s][i])
        assert fine or c[stage][i] == out[i]
        totals[label] += 1
        assigned[names[pred]] += 1
        bands[stage] += 1
        ok = y[i] not in SPECIAL and out[i] == (y[i] if fine else target)
        v = list(votes[i])
        rank = 0
        if not fine and not d["rescue"][i]:
            assert mixed[i] == pred
            idx = np.argsort(-mix[i], kind="stable")
            second = q["branches"][idx[1]]
            if y[i] not in SPECIAL:
                rank = int(np.flatnonzero(q["branches"][idx] == target)[0]) + 1
            for m, guess in zip(alternatives, [*v, second]):
                hit = bool(
                    guess and guess not in RESERVED and guess == target and y[i] not in SPECIAL
                )
                alternatives[m]["guadagni" if hit else "perdite"] += int(hit != ok)
        if pred == "c:Comicità e intrattenimento":
            byyt[meta[k]["category"]]["ok" if ok else "errori"] += 1
        if ok:
            continue
        channels.add(meta[k]["channel"])
        if y[i] in SPECIAL:
            cause = label
        elif target in RESERVED:
            cause = "Categoria bloccata"
        elif fine and pred == target:
            cause = "Solo sottocategoria"
        elif target in v:
            cause = "Alternativa presente"
        elif v == [pred] * 3:
            cause = "Errore unanime"
        else:
            cause = "Disaccordo senza riferimento"
        errors.append(
            dict(
                numero=i + 1,
                riferimento=label,
                prevista=names[pred],
                causa=cause,
                fascia=stage,
                livello="Sottocategoria" if fine else "Categoria",
                dettaglio_ref=names.get(y[i], label),
                dettaglio_locale=names[out[i]],
                principale=names.get(v[0], "-"),
                lessicale=names.get(v[1], "-"),
                vicini=names.get(v[2], "-"),
                posizione=rank or "",
                categoria_youtube=meta[k]["category"],
            )
        )
    assert (
        len(errors) == 587
        and sum(totals.values()) == sum(bands.values()) == 1800
        and sum(missed.values()) == 200
    )
    report = read(D / "report.json")
    n = e = 0
    for s in stages:
        n += bands[s]
        e += sum(r["fascia"] == s for r in errors)
        rec = report["methods"][s]["all"]["total"]
        assert (n, n - e) == (rec["local"], rec["correct"])
    result = dict(
        intrattenimento=byyt,
        errori=errors,
        riferimento=totals,
        prevista=assigned,
        fascia=bands,
        astensioni=missed,
        alternative=alternatives,
        canali=len(channels),
    )
    (ROOT / "errori587.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
    for field in ("causa", "riferimento", "prevista", "fascia", "posizione"):
        print(Counter(r[field] for r in errors).most_common(7))
    print(byyt)
    print(
        Counter((r["riferimento"], r["prevista"]) for r in errors).most_common(6),
        alternatives,
        bands,
        len(channels),
    )


if __name__ == "__main__":
    main()
