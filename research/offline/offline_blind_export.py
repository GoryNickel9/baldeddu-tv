"""Generate the aggregate Italian report. No video or account identifiers."""

from pathlib import Path
import csv
import json

out = Path(__file__).resolve().parents[2] / "build"
data = json.loads((out / "validazione-2000.json").read_bytes())
labels = {
    "previous": "Riferimento",
    "band_explicit": "Prudente",
    "rescue_tags": "Maggiore copertura",
}
samples = {"all": "Tutti", "profile": "Con profilo", "no_profile": "Senza profilo"}
levels = {"total": "Totale", "leaf": "Sottocategoria", "parent": "Solo categoria"}


def pct(x):
    return f"{100 * x:.2f}%".replace(".", ",") if x is not None else "—"


def ci(x):
    return " – ".join(map(pct, x))


rows = data["methods"]
assert data["n"] == 2000 and data["channels"] == 451
with (out / "validazione-2000.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(
        [
            "Variante",
            "Campione",
            "Livello",
            "Video",
            "Decisioni",
            "Concordi",
            "Discordanti",
            "Copertura",
            "Concordanza",
            "Wilson 95% minimo",
            "Wilson 95% massimo",
        ]
    )
    for k, m in rows.items():
        for s in samples:
            for level in levels:
                r = m[s][level]
                for field in ("n", "local", "correct"):
                    assert (
                        m["all"][level][field]
                        == m["profile"][level][field] + m["no_profile"][level][field]
                    )
                assert r["correct"] <= r["local"] <= r["n"]
                w.writerow(
                    [
                        labels[k],
                        samples[s],
                        levels[level],
                        r["n"],
                        r["local"],
                        r["correct"],
                        r["local"] - r["correct"],
                        pct(r["coverage"]),
                        pct(r["agreement"]),
                        *[pct(x) for x in r["wilson95"]],
                    ]
                )


def table(head, body):
    return (
        "<section><table><thead><tr>"
        + "".join(f"<th>{h}</th>" for h in head)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in body)
        + "</tbody></table></section>"
    )


def compare(s):
    values = []
    for k, m in rows.items():
        r = m[s]["total"]
        values.append(
            [
                labels[k],
                r["n"],
                r["local"],
                r["correct"],
                r["local"] - r["correct"],
                pct(r["coverage"]),
                pct(r["agreement"]),
            ]
        )
    return table(
        [
            "Variante",
            "Video",
            "Decisioni",
            "Concordi",
            "Errori",
            "Copertura",
            "Concordanza",
        ],
        values,
    )


page = """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Validazione su 2.000 video</title>
<style>body{background:#f6f7fa;color:#192637;font:16px/1.55 system-ui;margin:0 auto;max-width:1060px;padding:4vw}h1{font-size:clamp(28px,4vw,47px);letter-spacing:-.04em;margin:.3em 0}h2{font-size:22px;margin-top:1.75em}p{max-width:86ch}small{color:#246458;font-weight:700;letter-spacing:.07em}section{overflow:auto;background:white;border-radius:12px;border:1px solid #dfe4ea}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:12px;border-bottom:1px solid #edf0f3;white-space:nowrap}th{background:#e8eef5}td:first-child,th:first-child{text-align:left}tr:hover{background:#f0f8f6}summary{cursor:pointer;padding:12px 0;font-weight:650}b{color:#116e59}a{color:#205795}.bar{height:20px;display:flex;overflow:hidden;border-radius:6px}.bar i{display:block;background:#12675e}.bar i+i{background:#5997bd}.bar i+i+i{background:#dce1ea}</style>
<small>BALDEDDU TV · 15 DICEMBRE 2026 · VALIDAZIONE OFFLINE</small>
<h1>2.000 video da 451 canali</h1>
<p>La variante a maggiore copertura prende <b>46 decisioni in più</b> del riferimento. DeepSeek concorda con tutte e 46. Il guadagno riguarda soltanto la categoria generale.</p>"""
page += compare("all")
page += """<h2>Quanto dettaglio recuperiamo?</h2><div class="bar" role="img" aria-label="71 sottocategorie, 320 categorie generali e 1609 astensioni"><i style="width:3.55%"></i><i style="width:16%"></i><i style="width:80.45%"></i></div><p><b>71 sottocategorie</b> · 320 sole categorie generali · 1.609 astensioni</p>
<p>La variante a maggiore copertura concorda con DeepSeek su 68 sottocategorie e 315 categorie generali. Ogni video conta una sola volta. Le astensioni comprendono anche contenuti da escludere. Per la sola sottocategoria, l’intervallo di Wilson al 95% va dall’88,30% al 98,55%.</p>
<h2>Confronto con i test precedenti</h2>"""
page += table(
    [
        "Variante",
        "Copertura prima",
        "Copertura ora",
        "Concordanza prima",
        "Concordanza ora",
        "IC 95% per canale¹",
    ],
    [
        [
            labels[k],
            pct(v["historical"]["coverage"]),
            pct(v["all"]["total"]["coverage"]),
            pct(v["historical"]["agreement"]),
            pct(v["all"]["total"]["agreement"]),
            ci(v["precision_ci"]),
        ]
        for k, v in rows.items()
    ],
)
page += """<p>¹ Intervalli della concordanza ottenuti ricampionando i canali 5.000 volte. I campioni hanno composizioni diverse. Queste percentuali misurano il confronto con le etichette di DeepSeek e richiedono una verifica umana per stabilire l’accuratezza reale.</p>
<h2>Quanto conta il profilo del canale?</h2><p>Il profilo era disponibile per 1.156 video. Gli altri 844 provengono comunque da canali rappresentati nell’archivio di addestramento. Il confronto non misura l’effetto causale del profilo.</p>"""
for s in ("profile", "no_profile"):
    page += "<details><summary>" + samples[s] + "</summary>" + compare(s) + "</details>"
page += """<h2>Musica, costi e limiti</h2><p>Nessun metodo ha accettato i 58 video indicati come musicali. Anche il riferimento li aveva già scartati o lasciati senza decisione. La regola prudente identifica 34 video musicali e segnala anche 7 video idonei. Nessuno dei 7 aveva una decisione accettata. La regola sui soli hashtag non intercetta alcun caso in questo campione.</p>
<p>Il Raspberry ha codificato con Base 172 video per la variante a maggiore copertura (5,51 s) e 511 per la prudente (17,41 s). Tempi di codifica, esclusi il caricamento e gli altri modelli.</p>
<h2>Come è stata fatta la prova</h2><p>Video pubblici di oltre tre minuti, fino a sette per canale, selezionati dalle pubblicazioni dei canali presenti nei dati di addestramento. Esclusi ID e titoli già utilizzati. Soglie invariate. Previsioni locali salvate prima delle richieste a DeepSeek, che ha ricevuto titolo e canale. I 59 casi incerti, 58 musicali e 31 di solo formato rimangono nel denominatore e generano un errore se classificati come interessi.</p>
<p><a href="validazione-2000.csv">Tabella CSV</a> · <a href="validazione-2000.json">Metriche JSON</a></p></html>"""
(out / "validazione-2000.html").write_text(page, encoding="utf8")
