"""Generate a local, aggregate-only comparison of the frozen video experiments."""

from pathlib import Path
import csv
import json

out = Path(__file__).resolve().parents[2] / "build"
data = json.loads((out / "partial113.json").read_bytes())


def pct(p):
    return "—" if p is None else f"{100 * p:.2f}%".replace(".", ",")


def frac(v):
    return f"{v['correct']}/{v['local']}" if v["local"] else "—"


labels = {
    "previous": "Small · 65 canali",
    "expanded": "Small · 238 canali",
    "base": "Base · 238 canali",
    "small_plain": "Small · senza profili né conferma",
    "base_plain": "Base · senza profili né conferma",
}
arms = {
    "sum": "Somma per categoria",
    "router": "Classificatore di categoria",
    "blend": "Media dei due punteggi",
}
sets = {
    "both": "Verifiche unite",
    "prior": "Verifica da 1.000",
    "fresh": "Verifica da 816",
    "cal": "Calibrazione",
}


def name(k):
    tag, arm = k.rsplit("_", 1)
    return labels[tag], arms[arm]


def validate():
    assert data["train"] == 9603 and len(data["methods"]) == 15
    for k, r in data["methods"].items():
        assert sum(data["exceptions"][k].values()) == r["both"]["excluded"]
        for part, n in zip(sets, (1816, 1000, 816, 2783), strict=True):
            s = r[part]
            assert s["total"]["n"] == n
            for field in ("local", "correct"):
                assert s["total"][field] == s["leaf"][field] + s["parent"][field]
            for level in ("leaf", "parent", "total"):
                v = s[level]
                assert 0 <= v["correct"] <= v["local"] <= n
                if part == "cal" and v["local"]:
                    assert v["local"] >= 50 and v["agreement"] >= 0.95
                for field in ("local", "correct"):
                    assert (
                        r["both"][level][field]
                        == r["prior"][level][field] + r["fresh"][level][field]
                    )
    for k in ("previous", "expanded", "base"):
        assert data["profile"][k]["channels"] == (65 if k == "previous" else 238)
    assert data["benchmarks"]["base-bench"]["n"] == data["benchmarks"]["small-bench"]["n"] == 256


validate()
with (out / "confronto-gerarchico.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(
        [
            "Modello",
            "Metodo per la categoria",
            "Campione",
            "Video",
            "Margine sottocategoria",
            "Margine categoria",
            "Decisioni precise",
            "Concordi precise",
            "Decisioni solo categoria",
            "Concordi solo categoria",
            "Totale decisioni",
            "Totale concordi",
            "Copertura",
            "Concordanza",
            "Wilson 95% minimo",
            "Wilson 95% massimo",
            "Fuori tassonomia accettati",
        ]
    )
    for k, r in data["methods"].items():
        for part, title in sets.items():
            s = r[part]
            t = s["total"]
            w.writerow(
                [
                    *name(k),
                    title,
                    t["n"],
                    *[
                        str(r[x]).replace(".", ",") if r[x] else ""
                        for x in ("leaf_cut", "parent_cut")
                    ],
                    *[
                        s[level][x]
                        for level in ("leaf", "parent", "total")
                        for x in ("local", "correct")
                    ],
                    pct(t["coverage"]),
                    pct(t["agreement"]),
                    *[pct(v) for v in t["wilson95"] or [None, None]],
                    s["excluded"],
                ]
            )
page = """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Video · Confronto gerarchico</title>
<style>body{background:#f6f7fa;color:#192637;font:16px/1.5 system-ui;margin:0 auto;max-width:1120px;padding:4vw}h1{font-size:clamp(28px,4vw,48px);letter-spacing:-.04em;margin:.3em 0}h2{font-size:22px;margin-top:1.75em}p{max-width:85ch}small{color:#246458;font-weight:700;letter-spacing:.07em}section{overflow:auto;background:white;border-radius:12px;border:1px solid #dfe4ea}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:12px;border-bottom:1px solid #edf0f3;white-space:nowrap}th{background:#e8eef5}td:first-child,th:first-child{text-align:left}tr:hover{background:#f0f8f6}summary{cursor:pointer;padding:12px 0;font-weight:650}b{color:#116e59}em{font-style:normal;color:#a33018;font-weight:650}a{color:#205795}</style>
<small>BALDEDDU TV · 15 DICEMBRE 2026 · SOLO VIDEO</small><h1>Quanto copre il modello locale?</h1>
<p>Il modello prova prima a identificare la sottocategoria. Se si astiene, può indicare la sola categoria generale. Ogni video riceve al massimo una decisione. La copertura conta entrambe, la concordanza verifica solo il livello dichiarato rispetto alle etichette DeepSeek.</p>
<p>Le soglie richiedono almeno il 95% su almeno 50 decisioni per livello nei 2.783 casi di calibrazione. I due campioni di verifica sono già stati usati nei confronti precedenti. Servono per confrontare i metodi, senza garantire lo stesso risultato sui prossimi video.</p>"""


def table(header, rows):
    return (
        "<section><table><thead><tr>"
        + "".join(f"<th>{h}</th>" for h in header)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in rows)
        + "</tbody></table></section>"
    )


def compare(part, arm):
    rows = []
    for tag in labels:
        r = data["methods"][tag + "_" + arm][part]
        t = r["total"]
        rows.append(
            [
                labels[tag],
                frac(r["leaf"]),
                frac(r["parent"]),
                t["local"],
                f"<b>{pct(t['coverage'])}</b>",
                pct(t["agreement"]),
                r["excluded"],
            ]
        )
    return table(
        [
            "Configurazione",
            "Sottocategoria",
            "Solo categoria",
            "Accettati",
            "Copertura",
            "Concordanza",
            "Fuori tassonomia",
        ],
        rows,
    )


page += """<h2>Risultato principale</h2><p>Con 238 profili, Small assegna 65 sottocategorie e 302 categorie generali. Su 367 decisioni, 342 concordano con DeepSeek. <strong>Base non supera la calibrazione per le sottocategorie.</strong> Sommando i suoi punteggi per categoria concorda in 253 casi su 266, di cui 104 su 115 nella prima verifica e 149 su 151 nella seconda. L’obiettivo del 95% non regge su entrambi i campioni.</p><p>Con il classificatore di categoria separato, quando Base si astiene su tutte le sottocategorie le 377 decisioni dipendono interamente dal classificatore precedente. Non misurano il contributo di Base.</p>"""
page += (
    "<h2>Classificatore di categoria · 1.816 video</h2><p>Le frazioni indicano le decisioni concordi sul totale accettato. Le prime tre righe richiedono la conferma di almeno due altri modelli sulla sottocategoria.</p>"
    + compare("both", "router")
)
for part in ("prior", "fresh", "cal"):
    page += (
        "<details><summary>" + sets[part] + "</summary>" + compare(part, "router") + "</details>"
    )
page += "<h2>Alternative per la categoria generale</h2><p>La prima variante somma i punteggi delle sottocategorie dello stesso ramo. La seconda fa la media fra questa somma e il classificatore di categoria. Il trattino indica che il metodo si è astenuto.</p>"
for arm in ("sum", "blend"):
    page += "<details><summary>" + arms[arm] + "</summary>" + compare("both", arm) + "</details>"
page += "<h2>Prima scelta fra 113 interessi</h2><p>Su 1.720 video con interesse di riferimento, chiedendo sempre una sottocategoria, Small con 65 profili concorda in 908 casi, Small con 238 in 910 e Base con 238 in 960. Questo confronto precede i filtri di confidenza.</p>"
page += "<h2>Decisioni da controllare</h2><p>Ogni assegnazione a musica, casi incerti o contenuti identificati solo dal formato conta come errore. I profili usano da 3 a 6 pubblicazioni recenti per canale. Questa simulazione usa i profili disponibili oggi anche per video più vecchi.</p>"
page += table(
    ["Con classificatore di categoria", "Incerti", "Musica", "Solo formato"],
    [
        [
            labels[tag],
            *[data["exceptions"][tag + "_router"][k] for k in ("0", "117", "118")],
        ]
        for tag in ("previous", "expanded", "base")
    ],
)
page += "<h2>Raspberry Pi 5 · due thread CPU</h2><p>Stessi 256 testi, gruppi di 16, massimo 64 token. I tempi di codifica escludono caricamento e riscaldamento. La memoria indica il picco del processo completo.</p>"
bench = []
for tag in ("small", "base"):
    v = data["benchmarks"][tag + "-bench"]
    bench.append(
        [
            tag.capitalize(),
            f"{v['size'] / 2**20:.1f} MiB",
            f"{v['load']:.2f} s",
            f"{v['seconds']:.2f} s",
            f"{v['peak_kib'] / 1024:.0f} MiB",
        ]
    )
page += table(["E5 quantizzato", "File ONNX", "Caricamento", "Codifica", "RAM"], bench)
page += '<p><a href="confronto-gerarchico.csv">Tabella CSV</a> · <a href="partial113.json">Metriche JSON</a></p></html>'
(out / "confronto-gerarchico.html").write_text(page, encoding="utf-8")
