"""Generate the aggregate Italian report. No video or account identifiers."""

from pathlib import Path
import csv
import json

out = Path(__file__).resolve().parents[2] / "build"
data = json.loads((out / "canali-nuovi-2000.json").read_bytes())
labels = {
    "previous": "Riferimento",
    "band_explicit": "Prudente",
    "rescue_tags": "Maggiore copertura",
}
labels["adaptive"] = "Soglia di affidabilità"
rates = [25, 40, 50, 60, 70, 80, 90]
for rate in rates:
    labels["quota" + str(rate)] = f"Quota {rate}%"


def pct(x):
    return f"{100 * x:.2f}%".replace(".", ",") if x is not None else "—"


def ci(x):
    return " – ".join(map(pct, x))


rows = data["methods"]
assert data["n"] == 2000 and data["channels"] == 395 and data["profile"] == 0
with (out / "canali-nuovi-2000.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(
        [
            "Configurazione",
            "Video",
            "Decisioni",
            "Concordi",
            "Errori",
            "Copertura",
            "Concordanza",
            "IC 95% minimo per canali",
            "IC 95% massimo per canali",
            "Sottocategorie",
            "Sottocategorie concordi",
            "Solo categoria",
            "Categorie concordi",
            "Musicali accettati",
            "Fuori tassonomia accettati",
            "Canali coperti",
            "Obiettivo 90/90",
        ]
    )
    for k, v in rows.items():
        a = v["all"]
        t = a["total"]
        assert t["local"] == a["leaf"]["local"] + a["parent"]["local"]
        assert t["correct"] == a["leaf"]["correct"] + a["parent"]["correct"]
        w.writerow(
            [
                labels[k],
                t["n"],
                t["local"],
                t["correct"],
                t["local"] - t["correct"],
                pct(t["coverage"]),
                pct(t["agreement"]),
                *map(pct, v["precision_ci"]),
                *[a[level][fld] for level in ("leaf", "parent") for fld in ("local", "correct")],
                a["music_accepted"],
                a["unknown_accepted"],
                v["channels_covered"],
                "Sì" if v["meets_target"] else "No",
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


page = """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Canali nuovi · Obiettivo 90/90</title>
<style>body{background:#f6f7fa;color:#192637;font:16px/1.55 system-ui;margin:0 auto;max-width:1060px;padding:4vw}h1{font-size:clamp(28px,4vw,47px);letter-spacing:-.04em;margin:.3em 0}h2{font-size:22px;margin-top:1.75em}p{max-width:86ch}small{color:#246458;font-weight:700;letter-spacing:.07em}section{overflow:auto;background:white;border-radius:12px;border:1px solid #dfe4ea}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:12px;border-bottom:1px solid #edf0f3;white-space:nowrap}th{background:#e8eef5}td:first-child,th:first-child{text-align:left}tr:hover{background:#f0f8f6}summary{cursor:pointer;padding:12px 0;font-weight:650}b{color:#116e59}a{color:#205795}.bar{height:20px;display:flex;overflow:hidden;border-radius:6px}.bar i{display:block;background:#12675e}.bar i+i{background:#5997bd}.bar i+i+i{background:#dce1ea}</style>

<small>15 DICEMBRE 2026 · VALIDAZIONE OFFLINE</small>
<h1>2.000 video da 395 canali nuovi</h1>
<p>Per raggiungere il 90% di copertura e il 90% di precisione, servono almeno 1.620 concordanze su 1.800 decisioni. Il modello ne ha ottenute 1.213. La differenza è di <strong>407 decisioni</strong>.</p>
<h2>Quanto costa aumentare la copertura?</h2>
<section style="padding:20px"><label for="quota">Copertura richiesta <b id="rate">90%</b></label><input id="quota" type="range" min="0" max="6" value="6" style="width:100%;accent-color:#12675e"><p id="stat" aria-live="polite"></p><div class="bar" aria-hidden="true"><i id="good"></i><i id="bad" style="background:#be5439"></i><i id="skip"></i></div><p id="legend"></p></section>
<p>Il cursore seleziona sette prove già calcolate. In ciascuna prova il modello conserva le scelte protette e completa la quota con le categorie generali stimate più affidabili. La quota vale per l’intero campione. Su una singola richiesta, la soglia automatica è il confronto più utile.</p>"""
page += (
    "<script>const rows="
    + json.dumps([rows["quota" + str(r)]["all"] for r in rates])
    + """;
const fmt=x=>(x*100).toLocaleString('it-IT',{maximumFractionDigits:2})+'%';
const get=id=>document.getElementById(id);
function update(){
const a=rows[get('quota').value],t=a.total;
get('rate').textContent=fmt(t.coverage);
get('stat').textContent='Concordanza '+fmt(t.agreement)+' · '+t.correct+' su '+t.local+' · '+a.music_accepted+(a.music_accepted===1?' video musicale accettato':' video musicali accettati');
get('good').style.width=t.correct/20+'%';
get('bad').style.width=(t.local-t.correct)/20+'%';
get('skip').style.width=(2000-t.local)/20+'%';
get('legend').textContent=t.correct+' concordi · '+(t.local-t.correct)+' errori · '+(2000-t.local)+' astensioni';
}
get('quota').oninput=update;update()</script>"""
)
page += "<h2>Confronto delle configurazioni</h2>"
page += table(
    [
        "Metodo",
        "Decisi",
        "Concordi",
        "Copertura",
        "Precisione",
        "IC 95%¹",
        "Musicali accettati",
    ],
    [
        [
            labels[k],
            v["all"]["total"]["local"],
            v["all"]["total"]["correct"],
            pct(v["all"]["total"]["coverage"]),
            pct(v["all"]["total"]["agreement"]),
            ci(v["precision_ci"]),
            v["all"]["music_accepted"],
        ]
        for k, v in rows.items()
    ],
)
page += """<p>¹ Intervalli ottenuti ricampionando i canali 5.000 volte. La precisione misura la concordanza con DeepSeek al livello dichiarato. Il 40% è la quota più alta tra quelle provate con concordanza osservata superiore al 90%. Il limite inferiore dell’intervallo scende sotto il 90%.</p>
<h2>Quanto incidono i canali nuovi?</h2>"""
page += table(
    [
        "Variante",
        "Copertura noti",
        "Copertura nuovi",
        "Precisione noti",
        "Precisione nuovi",
    ],
    [
        [
            labels[k],
            pct(v["historical"]["coverage"]),
            pct(v["all"]["total"]["coverage"]),
            pct(v["historical"]["agreement"]),
            pct(v["all"]["total"]["agreement"]),
        ]
        for k, v in rows.items()
        if "historical" in v
    ],
)
page += """<p>La composizione dei due campioni è diversa. L’assenza di un profilo è una delle differenze. Le tre configurazioni originali hanno soglie fisse. La soglia di affidabilità aggiuntiva è stata calibrata sui precedenti 2.000 video di canali noti.</p>
<h2>Limiti del test</h2>
<p>Ho selezionato video pubblici di oltre tre minuti tramite 30 ricerche in italiano. Ogni canale contribuisce da uno a sei video. Ho escluso i canali identificati negli archivi locali tramite ID e nome normalizzato, i video già presenti e i titoli duplicati. La verifica riguarda i modelli locali di Baldeddu TV. Il campione non riproduce la distribuzione della Home.</p>
<p>Le previsioni sono state salvate prima delle richieste a DeepSeek. Il riferimento comprende 58 casi incerti, 88 musicali e 30 di solo formato. Se ricevono un interesse contano come errori. A tutte le quote, le decisioni di sottocategoria sono 25 e 22 concordano. La copertura aggiuntiva riguarda solo la categoria generale.</p>
<p><a href="canali-nuovi-2000.csv">Esporta CSV</a> · <a href="canali-nuovi-2000.json">Metriche JSON</a></p></html>"""
(out / "canali-nuovi-2000.html").write_text(page, encoding="utf8")
