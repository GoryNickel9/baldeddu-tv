"""Development-only title ablations. The source rows and labels stay immutable."""

from research.goal90.offline_goal90_host import ROOT, D
from research.offline.offline_e5 import vectors
from collections import Counter
import re, os, json, hashlib
import numpy as np


FORMAT = re.compile(
    r"\b(?:podcast|intervist[ae]|interviews?|talk show|diretta|livestream|live stream|tutorial|documentari[oi]|documentary|recensione|review|reaction|vlog|trailer|episodi[oi]|episodes?|puntat[ae]|ep|lezione|lezioni|lesson|webinar|corso|short film|carton[ei] animat[oi]|cartoons?)(?:\s*(?:n[.°]?|#)?\s*\d+)?\b",
    re.I,
)
AUDIENCE = re.compile(
    r"\b(?:per (?:i |le |gli )?(?:bambin[ie]|ragazz[ie]|principianti|studenti|adulti|genitori|famiglie|piccoli|bimbi|esperti)|for (?:kids|children|beginners|students|parents|adults)|para (?:niños|niñas|principiantes)|pour (?:enfants|débutants))\b",
    re.I,
)
SEP = re.compile(r"\s*(?:[|•]| - | — | – )\s*")


def cleaned(title, pattern):
    if not pattern.search(title):
        return title
    text = " ".join(pattern.sub(" ", title).split()).strip(" #|:-–—•.,()")
    return text if sum(c.isalpha() for c in text) >= 4 else title


def variants(rows, groups):
    parts = [SEP.split(t) for t, _ in rows]
    hits = Counter(
        (g, c.casefold())
        for g, r in zip(groups, parts)
        for c in set(t.casefold() for t in r)
        if len(c) >= 5
    )
    result = {name: [] for name in ("format", "audience", "both", "series", "all")}
    for g, r, (t, a) in zip(groups, parts, rows):
        f = cleaned(t, FORMAT)
        u = cleaned(t, AUDIENCE)
        both = cleaned(u, FORMAT)
        kept = [c for c in r if hits[g, c.casefold()] < 3]
        short = " | ".join(kept)
        series = short if len(kept) < len(r) and sum(c.isalpha() for c in short) >= 4 else t
        for key, text in [
            ("format", f),
            ("audience", u),
            ("both", both),
            ("series", series),
            ("all", cleaned(cleaned(series, AUDIENCE), FORMAT)),
        ]:
            result[key].append([text, a])
    return result


def main():
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    mem = {
        r.split(":")[0]: int(r.split()[1])
        for r in open("/proc/meminfo")
        if r.startswith(("MemAvailable:", "SwapFree:"))
    }
    assert mem["MemAvailable"] >= 3200000 and mem["SwapFree"] > 300000
    raw = (D / "public.json").read_bytes()
    rows = json.loads(raw)
    s = np.load(D / "signals.npz")
    assert len(rows) == len(s["groups"]) == 2000
    assert cleaned("Intervista 3 | Una storia", FORMAT) == "Una storia"
    assert cleaned("Intervista", FORMAT) == "Intervista"
    assert cleaned("Fiabe per bambini", AUDIENCE) == "Fiabe"
    assert cleaned("I bambini crescono", AUDIENCE) == "I bambini crescono"
    result = variants(rows, s["groups"])
    items = list(
        dict.fromkeys(
            tuple(r) for batch in result.values() for r, old in zip(batch, rows) if r != old
        )
    )
    print("unique", len(items), flush=True)
    data = vectors(items)
    assert np.isfinite(data).all() and np.allclose(np.linalg.norm(data, axis=1), 1)
    lookup = {r: i for i, r in enumerate(items)}
    out = {}
    for key, batch in result.items():
        ind = np.array([lookup[tuple(r)] if r != old else -1 for r, old in zip(batch, rows)])
        out[key] = ind
        print(key, (ind >= 0).sum())
    assert raw == (D / "public.json").read_bytes()
    np.savez(D / "masked-terms.npz", digest=hashlib.sha256(raw).hexdigest(), emb=data, **out)


if __name__ == "__main__":
    main()
