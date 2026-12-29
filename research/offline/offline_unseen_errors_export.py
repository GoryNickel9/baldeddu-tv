"""Export an offline diagnostic report and a pseudonymous CSV."""

from pathlib import Path
from collections import Counter
import csv
import json
from html import escape

D = Path(__file__).resolve().parents[2] / "build"
a = json.loads((D / "errori587.json").read_bytes())
rows = a["errori"]
assert len(rows) == len(set(r["numero"] for r in rows)) == 587
assert sum(a["fascia"].values()) == 1800
with (D / "errori587.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0], delimiter=";")
    w.writeheader()
    w.writerows(sorted(rows, key=lambda r: (r["riferimento"], r["causa"], r["prevista"])))


def table(header, records):
    def line(row, tag):
        return "<tr>" + "".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in row) + "</tr>"

    return (
        "<div><table><thead>"
        + line(header, "th")
        + "</thead><tbody>"
        + "".join(line(r, "td") for r in records)
        + "</tbody></table></div>"
    )


def pct(e, n):
    return f"{100 * e / n:.1f}%".replace(".", ",") if n else "—"


def counts(k):
    return Counter(r[k] for r in rows)


def grouped(k):
    errors = counts(k)
    for label, n in sorted(a[k].items(), key=lambda x: -errors[x[0]]):
        e = errors[label]
        sub = Counter(
            r["prevista" if k == "riferimento" else "riferimento"] for r in rows if r[k] == label
        )
        lead = " · ".join(f"{name} ({m})" for name, m in sub.most_common(2))
        yield label, n, e, pct(e, n), lead


causes = counts("causa")
assert sum(causes.values()) == 587
bands = counts("fascia")
assert sum(bands["quota" + str(n)] for n in range(50, 91, 10)) == 519
notes = {
    "Categoria bloccata": "Un video di danza e uno di teatro appartengono alla famiglia riservata della musica.",
    "Alternativa presente": "Almeno un modello sceglie il tema di riferimento, ma la decisione finale lo scarta.",
    "Disaccordo senza riferimento": "I modelli discordano o si astengono. Nessuno mette il tema di riferimento al primo posto.",
    "Errore unanime": "Tutti e tre scelgono la stessa categoria diversa dal riferimento.",
    "Solo sottocategoria": "Il modello riconosce la famiglia e sbaglia il dettaglio.",
    "Tema incerto": "DeepSeek non indica un tema.",
    "Podcast e interviste": "DeepSeek indica solo il formato.",
    "Musica e concerti": "Il filtro lascia passare il video.",
}
parts = [
    """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Baldeddu TV · 587 errori</title>
<style>body{margin:32px auto;padding:0 16px;max-width:970px;background:#101826;color:#eff4ff;font:16px/1.53 system-ui}a,small{color:#7ee5d1}h1,h2{line-height:1.16}h2{margin-top:42px}p{max-width:78ch}div{overflow:auto;border-radius:12px}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:10px 12px;border-bottom:1px solid #35435c}th{background:#264362}tr:nth-child(odd){background:#192639}td:first-child{font-weight:600}tr:hover{background:#2b4662}b{color:#ffd68f}</style>
<small>BALDEDDU TV / LABORATORIO VIDEO · 15 DIC 2026</small>
<h1>Da dove arrivano i 587 errori</h1>
<p>Su 2.000 video di 395 canali sconosciuti, il modello decide 1.800 volte. Concorda con DeepSeek 1.213 volte (67,39%). I 587 scarti riguardano 231 canali. Per il 90% servono altre 407 concordanze nette a parità di copertura.</p>
<p><b>519 errori su 587</b> arrivano dai 1.000 video aggiunti oltre il 40% di copertura. Negli ultimi 200 il modello concorda con DeepSeek solo 52 volte.</p>
<a href="errori587.csv">Scarica i 587 casi</a> · <a href="errori587.json">Dati JSON</a>
<h2>Diagnosi per caso</h2><p>Ogni caso compare una volta. Prima si separano i riferimenti senza tema utilizzabile e la musica, poi gli errori di dettaglio e infine le scelte dei tre modelli. Questi segnali indicano dove indagare. Solo una revisione indipendente può stabilire chi ha ragione.</p>""",
    table(
        ["Segnale", "Casi", "Quota", "Interpretazione"],
        [(k, n, pct(n, 587), notes[k]) for k, n in causes.most_common()],
    ),
    """<h2>Dove cala la precisione</h2><p>Ogni riga dopo la prima conta solo i nuovi video aggiunti, in ordine di affidabilità stimata.</p>""",
    table(
        ["Fino a", "Aggiunti", "Errori", "Concordanza dei nuovi"],
        [
            (
                k.replace("quota", "") + "%" if k != "adaptive" else "Soglia automatica · 24,25%",
                n,
                bands[k],
                pct(n - bands[k], n),
            )
            for k, n in sorted(a["fascia"].items())
        ],
    ),
    """<h2>Quali categorie perde il modello</h2><p>Il denominatore comprende solo i video classificati. I 200 casi senza decisione restano fuori. Una sottocategoria errata conta anche se la famiglia coincide. Le percentuali su pochi esempi sono instabili.</p>""",
    table(
        ["DeepSeek", "Decisi", "Errori", "Tasso", "Destinazioni più frequenti"],
        grouped("riferimento"),
    ),
    """<h2>Quali categorie assegna troppo spesso</h2><p>Su 146 decisioni di Comicità e intrattenimento, 116 divergono dal riferimento. Nella categoria YouTube 23 concordano 14 su 16, contro 6 su 31 nella 22, 3 su 43 nella 24 e 3 su 33 nella 1. È un indizio da verificare su altri canali.</p>""",
    table(
        ["Modello locale", "Assegnati", "Errori", "Tasso", "Riferimenti più frequenti"],
        grouped("prevista"),
    ),
    """<h2>Che cosa succede cambiando voto</h2><p>Solo per le decisioni aggiunte dalla combinazione dei tre modelli, simuliamo la sostituzione sistematica con una singola scelta. Una risposta vuota o vietata perde il punto. Nessuna sostituzione migliora il totale.</p>""",
    table(
        ["Alternativa", "Recuperi", "Concordanze perse", "Saldo"],
        [
            (m, v["guadagni"], v["perdite"], v["guadagni"] - v["perdite"])
            for m, v in a["alternative"].items()
        ],
    ),
    """<p>Nel CSV il numero identifica la riga del campione congelato. La posizione indica il rango della categoria DeepSeek nella combinazione 60% modello principale, 20% lessicale e 20% vicini. Rimane vuota fuori da questa fase o senza riferimento tematico. A parità di punteggio vale l’ordine delle categorie. Nessuna nuova chiamata API.</p></html>""",
]
(D / "errori587.html").write_text("".join(parts), encoding="utf-8")
