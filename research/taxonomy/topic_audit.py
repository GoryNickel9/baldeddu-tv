"""Offline preview only. Read the JSON from topic_contexts.py on stdin."""

from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import time

from research.taxonomy.topic_contexts import words
from research.paths import private_output

KEEP, REVIEW, DROP, MANUAL = "Mantieni", "Verifica", "Escludi", "Manuale"
NOMINAL = {"NOUN", "PROPN"}
VERBAL = {"VERB", "AUX"}
GENERIC = {
    "incredibile",
    "incredibili",
    "assurdo",
    "assurda",
    "assurdi",
    "assurde",
    "pazzesco",
    "pazzesca",
    "pazzeschi",
    "pazzesche",
}
LABELS = dict(
    NOUN="nome",
    PROPN="nome proprio",
    VERB="verbo",
    AUX="ausiliare",
    ADJ="aggettivo",
    ADV="avverbio",
    PRON="pronome",
    DET="determinante",
    ADP="preposizione",
    CCONJ="congiunzione",
    SCONJ="congiunzione",
    NUM="numero",
    PART="particella",
    X="incerto",
    INTJ="interiezione",
)


def evidence(doc, term):
    # Match complete token spans including names with hyphens or apostrophes.
    tokens = [(part, token) for token in doc for part in words(token.text)]
    key = words(term)
    n = len(key)
    votes = set()
    for i in range(len(tokens) - n + 1):
        if not n or [t[0] for t in tokens[i : i + n]] != key:
            continue
        span = [t[1] for t in tokens[i : i + n]]
        tags = {t.pos_ for t in span}
        if n == 1:
            votes.add(span[0].pos_)
        elif tags & NOMINAL and not tags & {"VERB", "AUX"}:
            votes.add("NOUN")
        else:
            votes.add("X")
    return votes.pop() if len(votes) == 1 else "X"


def verb_lemma(term):
    # A suffix alone would turn "cantiere" and "Cloudflare" into infinitives.
    import simplemma

    if not term.isalpha() or not simplemma.is_known(term, lang="it"):
        return ""
    lemma = simplemma.lemmatize(term, lang="it")
    if not lemma.endswith(("are", "ere", "ire")):
        return ""
    gerund = lemma[:-3] + ("ando" if lemma.endswith("are") else "endo")
    if simplemma.is_known(gerund, lang="it") and simplemma.lemmatize(gerund, lang="it") == lemma:
        return lemma
    return ""


def decide(row, votes, lemma=""):
    if row["edited"] or row["paused"]:
        return MANUAL, "Scelta personale protetta"
    term = row["word"]
    if lemma:
        if votes and set(votes) <= VERBAL and (len(votes) >= 2 or term == lemma):
            return DROP, "Verbo confermato dal dizionario"
        return REVIEW, "Possibile verbo senza conferma nel titolo"
    if not votes:
        return REVIEW, "Nessun titolo corrispondente"
    if re.search(r"[+#./\d]", term) or len(term) <= 3:
        return REVIEW, "Sigla, numero o grafia speciale"
    if set(votes) <= NOMINAL:
        return KEEP, "Espressione nominale" if len(words(term)) > 1 else "Uso nominale"
    if len(votes) < 2:
        return REVIEW, "Un solo contesto"
    if term in GENERIC and set(votes) == {"ADJ"}:
        return DROP, "Aggettivo generico"
    return REVIEW, "Uso ambiguo o categoria da verificare"


def audit(data, nlp):
    titles = list(dict.fromkeys(t for row in data["choices"] for t in row["samples"]))
    docs = dict(zip(titles, nlp.pipe(titles, batch_size=64), strict=True))
    for row in data["choices"]:
        # Identical titles on different videos provide just one linguistic context.
        votes = [evidence(docs[t], row["word"]) for t in dict.fromkeys(row.pop("samples"))]
        row["lemma"] = verb_lemma(row["word"])
        row["action"], row["reason"] = decide(row, votes, row["lemma"])
        row["labels"] = ", ".join(
            f"{LABELS.get(k, k)} ({v})" for k, v in Counter(votes).most_common()
        )
    return len(titles)


def report(data, total, version):
    esc = html.escape
    rows = data["choices"]
    counts = Counter(r["action"] for r in rows)
    order = [DROP, REVIEW, KEEP, MANUAL]
    filters = "".join(f'<button data-group="{a}">{a} <b>{counts[a]}</b></button>' for a in order)

    def priority(r):
        return order.index(r["action"]), not bool(r["lemma"]), not r["matches"], r["word"]

    lines = []
    for r in sorted(rows, key=priority):
        score = "In pausa" if r["paused"] else f"{r['score']:+.2f}".replace(".", ",")
        lemma = f" · {esc(r['lemma'])}" if r["lemma"] else ""
        lines.append(
            f'<tr data-action="{r["action"]}"><td><strong>{esc(r["word"])}</strong>'
            f"<small>{score}</small></td><td>{r['matches']}</td>"
            f"<td><b>{r['action']}</b><small>{esc(r['reason'])}{lemma}</small></td>"
            f"<td>{esc(r['labels']) or '—'}</td></tr>"
        )
    control = " ".join(
        f"«{esc(c['word'])}» · {esc(c['labels'])} · {c['action']}."
        for c in data.get("controls", [])
    )
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    fields = dict(
        total=len(rows),
        after=len(rows) - counts[DROP],
        videos=data["videos"],
        missing=sum(not r["matches"] and r["action"] == REVIEW for r in rows),
        sampled=total,
        version=esc(version),
        controls=control,
        buttons=filters,
        rows="".join(lines),
    )
    return re.sub(r"@(\w+)@", lambda m: str(fields[m[1]]), template)


def main():
    import spacy

    data = json.load(sys.stdin)
    nlp = spacy.load("it_core_news_sm", disable=["parser", "ner", "lemmatizer"])
    started = time.perf_counter()
    total = audit(data, nlp)
    data["controls"] = [r for r in data["choices"] if r.get("control")]
    rows = data["choices"] = [r for r in data["choices"] if not r.get("control")]
    print("Controls", len(data["controls"]))
    print(
        total,
        "titles",
        round(time.perf_counter() - started, 2),
        "seconds",
        data["videos"],
        "videos",
    )
    print(Counter(r["action"] for r in rows))
    if len(sys.argv) > 1:
        private_output(Path(sys.argv[1])).write_text(
            report(data, total, nlp.meta["version"]), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
