"""Audit development scores without launching inference. Raspberry only."""

from research.goal90.offline_goal90_host import D, ROOT
from pathlib import Path
import numpy as np
from collections import Counter
import json
import hashlib
from html import escape
import resource


def main():
    read = lambda p: json.loads(p.read_bytes())
    summary = read(D / "audit.json")["methods"]
    s = np.load(D / "signals.npz", allow_pickle=False)
    y = s["y"]
    valid = ~s["veto"] & (s["category"] != 10)
    keys = np.load(ROOT / "unseen2000/query.npz")["keys"]
    truth = read(ROOT / "unseen2000/labels.json")
    music = np.array([str(truth[k]) == "117" for k in keys])
    first = read(ROOT / "unseen2000/report.json")["methods"]["quota90"]["all"]["total"]
    assert first["local"] == 1800 and first["correct"] == 1213
    best = max(summary, key=lambda k: (summary[k]["hits"], -summary[k]["music"]))
    correct = np.zeros(len(y), bool)
    top3 = np.zeros(len(y), bool)
    votes = np.zeros((len(y), 25))
    for k, item in summary.items():
        name, version = k.split("/")
        p = D / (name + ".npz")
        assert hashlib.sha256(p.read_bytes()).hexdigest() == item["sha256"]
        with np.load(p, allow_pickle=False) as archive:
            q = archive[version]
        pred = q.argmax(axis=1)
        ix = np.flatnonzero(valid & (pred != 17))
        rank = ix[np.argsort(-q[ix].max(axis=1), kind="stable")][:1800]
        assert len(rank) == item["decisions"] and int((pred[rank] == y[rank]).sum()) == item["hits"]
        assert int(music[rank].sum()) == item["music"]
        correct |= valid & (pred == y) & (y != 17)
        top3 |= valid & (y != 17) & (q.argsort(axis=1)[:, -3:] == y[:, None]).any(axis=1)
        votes[np.arange(len(y)), pred] += 1
        if k == best:
            chosen = rank.copy()
            selected = pred.copy()
    misses = chosen[selected[chosen] != y[chosen]]
    parts = {
        "Riferimento senza tema utilizzabile": int((y[misses] == 25).sum()),
        "Musica e arti dello spettacolo": int((y[misses] == 17).sum()),
        "Prima scelta di almeno un’altra variante": int(correct[misses].sum()),
        "Solo tra le alternative al secondo o terzo posto": int(
            (~correct[misses] & top3[misses]).sum()
        ),
        "Fuori dalle prime tre di ogni variante": int(
            ((y[misses] != 25) & (y[misses] != 17) & ~top3[misses]).sum()
        ),
    }
    assert sum(parts.values()) == len(misses)
    info = {
        "best": best,
        "scores": len(summary),
        "any_first": int(correct.sum()),
        "any_top3": int(top3.sum()),
        "misses": parts,
    }
    info["oracle_fixed"] = int(correct[chosen].sum())
    assert info["oracle_fixed"] == summary[best]["hits"] + int(correct[misses].sum())
    names = list(s["names"]) + ["Tema incerto o solo formato"]
    info["pairs"] = Counter(f"{names[y[i]]} → {names[selected[i]]}" for i in misses).most_common(10)
    info["by_family"] = []
    for i, name in enumerate(names):
        n = int((y[chosen] == i).sum())
        e = int((y[misses] == i).sum())
        info["by_family"].append((name, n, e))
    info["by_family"].sort(key=lambda row: -row[-1])
    print(info["best"], info["scores"], info["any_first"], info["any_top3"], parts, flush=True)
    (D / "analysis.json").write_text(json.dumps(info, indent=2))

    def table(headers, rows):
        def row(values, tag):
            return (
                "<tr>"
                + "".join("<" + tag + ">" + escape(str(x)) + "</" + tag + ">" for x in values)
                + "</tr>"
            )

        return (
            "<div><table><thead>"
            + row(headers, "th")
            + "</thead><tbody>"
            + "".join(row(r, "td") for r in rows)
            + "</tbody></table></div>"
        )

    def pct(x):
        return f"{100 * x:.2f}%".replace(".", ",")

    lead = summary[best]
    assert lead["decisions"] == 1800
    reference = read(D / "repeatability.json")
    holdout = read(D / "validation/stats.json")
    assert (
        holdout["videos"] == 2000
        and holdout["overlap"] == 0
        and not (D / "validation/labels.json").exists()
    )
    contents = [
        """<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Prova 90/90 · Baldeddu TV</title><style>body{margin:36px auto;padding:0 16px;max-width:920px;background:#0d1523;color:#f0f3ff;font:16px/1.5 system-ui}h1,h2{line-height:1.2}h2{margin-top:36px}div{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:10px;border-bottom:1px solid #344057}th{background:#1d3858}tr:nth-child(odd){background:#162236}small,strong{color:#8debd9}p{max-width:78ch}</style>
<small>BALDEDDU TV · RASPBERRY PI 5 · 16 DICEMBRE 2026</small>
"""
        + f"""<h1>90% di copertura, {pct(lead["precision"])} di concordanza</h1>
<p>Il metodo {escape(best)} concorda con DeepSeek su <strong>{lead["hits"]} decisioni su 1.800</strong>. Ne mancano {lead["remaining"]} per raggiungere il 90%. Tra le {len(misses)} divergenze ci sono {lead["music"]} video che DeepSeek indica come musica o concerti.</p>
<p>Questi dati provengono dallo sviluppo su 2.000 video di 395 canali, divisi in cinque gruppi separati per canale. La prova indipendente riguarda altri 2.000 video di 402 canali. Non abbiamo richiesto le etichette finali.</p>
<h2>Confronto a parità di copertura</h2>"""
    ]
    methods = [("Prima prova, quota 90%", 1213, 6)]
    for name, key in [
        ("Parole del titolo e del canale", "cvtopics/words"),
        ("Combinazione di dodici varianti", "cvblend/base_2"),
        ("Descrizioni e tag", "cvdetails/fusion"),
        ("Modello semantico e metadati", "cvcombined/mean"),
        ("Stima dell’ambiguità", "cvambiguity/gate"),
        ("Modello di controllo combinato", "cvbank/control_blend"),
        ("Modello combinato con nuovi canali", "cvbank/extended_blend"),
        ("Media geometrica di controllo", "cvbank/control_log"),
        ("Media geometrica con nuovi canali", "cvbank/extended_log"),
        ("Confronto con esempi di altre sottocategorie", "cvnested/geometric"),
        ("Riduzione del peso del canale", "cvwithin/adaptive"),
        ("Specialista dei temi meno frequenti", "cvexpert/diverse"),
        ("E5 con definizioni e media geometrica", "cvlate/aligned_blend"),
        ("E5 e MiniLM con correzione per categoria", "cvbias/inclusive"),
    ]:
        methods.append((name, summary[key]["hits"], summary[key]["music"]))
    contents.append(
        table(
            ["Metodo", "Concordanze", "Precisione", "Musicali ammessi"],
            [(k, h, pct(h / 1800), m) for k, h, m in methods],
        )
    )
    ev = read(D / "evidence-analysis.json")
    contents.append("<h2>Annotazioni aggiuntive per i titoli ambigui</h2>")
    contents.append(
        f"<p>Abbiamo selezionato {ev['n']} video pubblici di altrettanti canali esterni. Per ciascuno, il video più simile di un altro canale con categoria diversa risultava almeno altrettanto vicino di quello con la stessa categoria. Nessuno dei canali appartiene allo sviluppo o alla verifica finale. DeepSeek ha ricevuto solo titolo e canale per ogni esempio, insieme al catalogo e alle istruzioni.</p>"
    )
    contents.append(
        f"<p>Con le nuove istruzioni DeepSeek conferma {ev['same']} categorie. Abbiamo verificato {ev['literal']} citazioni letterali del titolo e trovato {ev['alternative']} proposte alternative di una categoria diversa e utilizzabile. Il registro di spesa attribuisce alla prova {ev['cost'] / 1000000:.6f} USD, inclusi i tentativi scartati. I video valutati non ricevono queste annotazioni.</p>"
    )
    rows = []
    for key, label in [
        ("control", "Etichetta iniziale"),
        ("literal", "Citazione del titolo"),
        ("concept", "Tema concreto"),
        ("repeat", "Seconda classificazione"),
        ("alternative", "Categoria alternativa"),
        ("consensus", "Tema con peso maggiore se concorde"),
        ("all", "Tema e alternativa"),
    ]:
        h = ev["effects"][key][0]
        assert h == summary["cvevidence/" + key]["hits"]
        if key == "control":
            rows.append([label, h, 1447, 0, 0, "—"])
            continue
        total, plus, minus, lo, hi = ev["effects"][key + "_shift"]
        assert total == 1447 + plus - minus == summary["cvevidence/" + key + "_shift"]["hits"]
        rows.append([label, h, total, plus, minus, f"{lo:.1f} / {hi:.1f}"])
    contents.append(
        table(
            [
                "Addestramento",
                "Ausiliario",
                "Principale",
                "Guadagni",
                "Perdite",
                "Intervallo del saldo",
            ],
            rows,
        )
    )
    contents.append(
        "<p>Ogni prova usa gli stessi esempi. Dove manca una citazione valida usiamo il titolo originale. Per il modello principale trasferiamo solo la differenza di punteggio rispetto al controllo. Gli intervalli al 95% derivano da 10.000 ricampionamenti per canale. Nessuna variante migliora il totale iniziale.</p>"
    )
    masked = read(D / "masked-analysis.json")
    contents.append(
        "<h2>Tema, formato e pubblico</h2><p>Abbiamo creato copie dei titoli senza alcune espressioni che indicano il formato o il pubblico, come «intervista» e «per bambini». Per le serie abbiamo cercato blocchi di testo di almeno cinque caratteri, separati da punteggiatura e comuni ad almeno tre video dello stesso canale. Il nome del canale resta invariato. Le righe si sovrappongono.</p>"
    )
    sections = [
        ("format", "Formato"),
        ("audience", "Pubblico"),
        ("both", "Formato e pubblico"),
        ("series", "Parti ricorrenti"),
        ("all", "Tutti i filtri"),
    ]
    contents.append(
        table(
            [
                "Filtro",
                "Titoli modificati",
                "Selezionati",
                "Errori iniziali",
                "Esito DeepSeek variabile",
                "Cambio del classificatore ausiliario",
            ],
            [[label, *masked["groups"][key]] for key, label in sections],
        )
    )
    rows = []
    for key, label in sections:
        for kind, method in [("remove", "Rimozione"), ("split", "Segnale separato")]:
            k = kind + "_" + key
            changed, gain, loss, _, _ = masked["details"][k]
            assert summary["cvmasked/" + k]["hits"] == 1447 + gain - loss
            rows.append([label, method, changed, gain, loss, *masked["direct"][k]])
    contents.append(
        "<p>Con la rimozione abbiamo riclassificato il titolo abbreviato. Con il segnale separato abbiamo conservato anche la differenza fra la rappresentazione originale e quella abbreviata. La correzione cambia solo l’ordine delle categorie. Le ultime due colonne simulano la sostituzione diretta della risposta principale sui titoli interessati, contando gli esiti musicali come inutilizzabili.</p>"
    )
    contents.append(
        table(
            [
                "Filtro",
                "Metodo",
                "Cambi",
                "Correzioni",
                "Nuovi errori",
                "Guadagni diretti",
                "Perdite dirette",
            ],
            rows,
        )
    )
    contents.append(
        f"<p>Dei 353 disaccordi iniziali, {masked['unchanged']} riguardano titoli rimasti invariati dopo l’applicazione congiunta dei filtri. Anche scegliendo a posteriori fra la previsione iniziale e tutte le risposte dirette utilizzabili, il massimo sarebbe di {masked['ceiling']} concordanze. Le prove non dimostrano che rimuovere i riferimenti al formato o al pubblico migliori il risultato.</p>"
    )
    variability = read(D / "variability-analysis.json")
    transitions = read(D / "transitions-analysis.json")
    data = variability["table"]
    assert sum(r[0] for r in data) == 1800 and sum(r[1] for r in data) == 353
    contents.append(
        "<h2>Quanto cambia il riferimento di DeepSeek?</h2><p>Abbiamo ricostruito l’ordine dei 34 gruppi di richieste per ciascuna delle tre valutazioni. Sui 1.800 video scelti dal modello di partenza, le tre risposte danno rispettivamente 1.447, 1.451 e 1.439 concordanze con il modello. Il punteggio ufficiale usa la prima. Le tre coppie di valutazioni concordano fra loro su "
        + ", ".join(map(str, variability["agreement"]))
        + " video.</p>"
    )
    labels = [
        "Stessa sottocategoria utilizzabile",
        "Sottocategoria diversa nella stessa categoria",
        "Esito stabile senza categoria utilizzabile",
        "Cambio con almeno un esito inutilizzabile",
        "Cambio fra categorie utilizzabili",
    ]
    contents.append(
        table(
            [
                "Esito delle tre valutazioni",
                "Video",
                "Errori rispetto alla prima",
                "Una replica concorde col modello fra gli errori",
                "Entrambe concordi fra gli errori",
            ],
            [[label, *row] for label, row in zip(labels, data)],
        )
    )
    contents.append(
        "<p>Gli esiti inutilizzabili comprendono musica, tema incerto o solo formato. In 100 dei 353 disaccordi almeno una replica coincide con il modello. Anche correggendo tutti i 168 disaccordi con esito variabile, compresi quelli senza categoria ammessa, si arriverebbe aritmeticamente a 1.615. Con i vincoli effettivi si potrebbero recuperare al massimo 119 di questi casi. Servono almeno 54 correzioni fra quelli stabili, se la selezione resta fissa.</p>"
    )
    contents.append(
        f"<p>Scegliendo dopo aver letto tutte le risposte la categoria ammessa più frequente per ogni video, si otterrebbero {variability['fixed_max']} concordanze su 5.400, pari al {pct(variability['fixed_max'] / 5400)}. È un massimo retrospettivo sulla media delle tre valutazioni, non un limite per il punteggio ufficiale.</p>"
    )
    n, early, late, lo, hi = variability["position"]
    contents.append(
        f"<p>Fra le due repliche con ordine diverso, {n} video occupano una volta i primi 20 posti e una volta gli ultimi 20 di un gruppo da 60. La risposta coincide con la prima valutazione in {early} casi all’inizio e {late} alla fine. L’intervallo al 95% della differenza va da {lo:g} a {hi:g} punti percentuali su 10.000 ricampionamenti dei canali. Non emerge un effetto chiaro della posizione.</p>"
    )
    contents.append(
        "<h3>Scambi più frequenti fra le tre valutazioni</h3><p>Ogni video conta una volta per coppia di esiti diversi, in entrambi i versi. Un video con tre risposte distinte contribuisce a tre coppie.</p>"
    )
    contents.append(
        table(["Primo esito della coppia", "Secondo esito", "Video"], variability["changes"])
    )
    contents.append(
        "<h3>Errori per categoria proposta dal modello</h3><p>La tabella include le categorie proposte almeno 20 volte.</p>"
    )
    contents.append(
        table(
            [
                "Categoria prevista",
                "Video",
                "Errori con esito stabile",
                "Errori con esito variabile",
                "Errori con almeno una replica concorde",
            ],
            variability["classes"],
        )
    )
    contents.append(
        "<h3>Correzioni basate sugli scambi di categoria</h3><p>Le frequenze sono stimate solo sui canali di addestramento. Abbiamo cambiato artificialmente tutte le etichette del gruppo escluso e verificato che ciascuna correzione rimanesse identica a previsioni di partenza fisse.</p>"
    )
    rows = []
    for key, label in [
        ("symmetric", "Scambi in entrambi i versi"),
        ("directional", "Dalle repliche alla prima risposta"),
        ("sharpen", "Differenza fra i due versi"),
        ("avoid", "Priorità alle categorie stabili"),
    ]:
        h, plus, minus, replaced, a, b = transitions[key]
        assert h == 1447 + plus - minus == summary["cvtransitions/" + key]["hits"]
        rows.append([label, h, plus, minus, replaced, a, b])
    contents.append(
        table(
            [
                "Prova",
                "Concordanze",
                "Guadagni",
                "Perdite",
                "Video sostituiti",
                "Guadagni stabili",
                "Perdite stabili",
            ],
            rows,
        )
    )
    stack = read(D / "stacknet-analysis.json")
    comparisons = read(D / "stacknet-pairs.json")
    contents.append(
        "<h2>Imparare quando usare la rete specializzata</h2><p>Abbiamo ricostruito le previsioni della rete escludendo due gruppi di canali alla volta. In questo modo le risposte dei canali in verifica non entrano negli esempi usati per imparare a combinare i modelli. Il confronto usa cinque inizializzazioni della rete. Per la regressione logistica abbiamo usato lo stesso metodo di ottimizzazione Newton-CG in entrambe le condizioni.</p>"
    )
    rows = []
    for suffix, label in [
        ("", "Autonomo"),
        ("_mix", "Combinato"),
        ("_fixed", "Combinato a selezione fissa"),
    ]:
        for before, after, kind in [
            ("control", "neural", "Alberi"),
            ("linear_control", "linear", "Regressione"),
        ]:
            a, b = before + suffix, after + suffix
            left, right = stack[a][0], stack[b][0]
            delta, lo, hi = comparisons["pairs"][b]
            assert (
                left == summary["cvstacknet/" + a]["hits"]
                and right == summary["cvstacknet/" + b]["hits"]
            )
            assert right - left == delta
            rows.append([kind, label, left, right, delta, f"{lo:.1f} / {hi:.1f}"])
    contents.append(
        table(["Metodo", "Uso", "Senza rete", "Con rete", "Saldo", "Intervallo 95%"], rows)
    )
    fixed, union = comparisons["upper"]
    contents.append(
        f"<p>Il confronto misura le concordanze su 1.800 decisioni. Gli intervalli al 95% derivano da 10.000 ricampionamenti per canale. Nessuna variante supera le 1.447 concordanze di partenza. Se conoscessimo le risposte e potessimo scegliere la prima proposta corretta fra il modello di partenza e i quattro modelli autonomi, otterremmo al massimo {fixed} concordanze mantenendo i video iniziali. Considerando anche gli altri video accettati dai quattro modelli, il massimo salirebbe a {union}. Entrambi i limiti sono inferiori alle 1.620 concordanze richieste.</p>"
    )
    net = read(D / "network-analysis.json")
    runs = read(D / "seeds-analysis.json")
    contents.append(
        "<h2>Imparare categorie e sottocategorie insieme</h2><p>Le reti usano le rappresentazioni Qwen già calcolate per 16.324 video storici, poi si adattano ai soli canali di addestramento di ciascun gruppo. Lo strato condiviso ha 128 unità. Ogni prova sceglie una sola categoria generale per video. Nella rete con due uscite, la seconda impara i codici di dettaglio. Sommare le probabilità dei codici della stessa categoria permette di confrontare le uscite.</p>"
    )
    rows = []
    for key, label in [
        ("single", "Solo categorie"),
        ("joint", "Due livelli, uscita generale"),
        ("aggregate", "Due livelli, somma delle sottocategorie"),
        ("combined", "Due livelli, media delle uscite"),
        ("fine", "Solo sottocategorie"),
    ]:
        v = runs["seeds"][key]
        assert len(v) == 5 and v[0] == net[key][0]
        rows.append(
            [
                label,
                *v,
                summary["cvseeds/" + key]["hits"],
                summary["cvseeds/" + key + "_mix"]["hits"],
            ]
        )
    contents.append(
        table(
            [
                "Addestramento",
                "1",
                "2",
                "3",
                "4",
                "5",
                "Media dei punteggi",
                "Insieme al modello principale",
            ],
            rows,
        )
    )
    contents.append(
        "<p>Le prime cinque colonne mostrano le concordanze su 1.800 cambiando inizializzazione e ordine degli esempi. La penultima combina i punteggi delle cinque reti prima di decidere. L’ultima combina le previsioni con il modello principale e assegna alla rete il 20% del peso su scala logaritmica.</p>"
    )
    rows = []
    for key, label in [
        ("single_aggregate", "Somma delle sottocategorie rispetto alle sole categorie"),
        ("fine_aggregate", "Somma delle sottocategorie rispetto al solo dettaglio"),
        ("single_mix_aggregate_mix", "Con modello principale, rispetto alle sole categorie"),
        ("fine_mix_aggregate_mix", "Con modello principale, rispetto al solo dettaglio"),
        (
            "best_combined_mix",
            "Media delle due uscite con modello principale rispetto alle 1.447 concordanze di partenza",
        ),
    ]:
        delta, lo, hi = runs["compare"][key]
        rows.append([label, delta, f"{lo:.1f} / {hi:.1f}"])
    contents.append(table(["Confronto fra previsioni medie", "Saldo", "Intervallo 95%"], rows))
    contents.append(
        "<p>Gli intervalli derivano da 10.000 ricampionamenti dei canali con le previsioni fisse. Descrivono il campione di sviluppo. Le cinque inizializzazioni condividono i video e non equivalgono a cinque prove indipendenti.</p>"
    )
    shift = summary["cvseeds/aggregate_shift_mix"]["hits"]
    contents.append(
        f"<p>La correzione che trasferisce al modello principale solo la differenza fra i punteggi di dettaglio e quelli generali ottiene {shift} concordanze. Il miglior risultato precedente resta 1.447.</p>"
    )
    marco = read(D / "marco-analysis.json")
    assert marco["baseline"] == 345 and marco["ceiling"] == 483
    contents.append(
        "<h2>Pertinenza fra titolo e argomento</h2><p>Il modello mMARCO valuta quanto il secondo testo risponde alla ricerca espressa dal primo. Il titolo include il nome del canale. Il tema dettagliato unisce categoria e sottocategoria prevista. La quarta prova fa la media degli ultimi due punteggi. Restano fissi i 600 video, le tre alternative e il peso della correzione usato per mDeBERTa.</p>"
    )
    rows = []
    for key, label in [
        ("category", "Categoria → titolo"),
        ("detail", "Tema dettagliato → titolo"),
        ("reverse", "Titolo → tema dettagliato"),
        ("symmetric", "Media dei due versi"),
    ]:
        solo, gain, loss, hits, total, lo, hi = marco["effects"][key]
        assert (
            hits == marco["baseline"] + gain - loss and total == summary["cvmarco/" + key]["hits"]
        )
        rows.append([label, solo, gain, loss, hits, total, f"{lo:.1f} / {hi:.1f}"])
    contents.append(
        table(
            [
                "Ordine dei testi",
                "Da solo su 600",
                "Correzioni",
                "Nuovi errori",
                "Combinato su 600",
                "Totale su 1.800",
                "Intervallo del saldo",
            ],
            rows,
        )
    )
    contents.append(
        "<p>Il modello di partenza concorda con il riferimento su 345 dei 600 video. Solo 483 dei 600 hanno una categoria utilizzabile tra le tre alternative. Anche scegliendo perfettamente tra queste opzioni, il massimo complessivo sarebbe 1.585 su 1.800.</p>"
    )
    limits = read(D / "scope-ceilings.json")
    contents.append(
        "<h3>Quante decisioni bisogna riconsiderare?</h3><p>La tabella indica il massimo teorico di concordanze su 1.800 usando il riferimento già noto. Per ciascuna riga si riconsiderano i video meno sicuri, lasciando intatte le altre decisioni. Restano esclusi gli esiti musicali o senza tema utilizzabile. Un massimo superiore a 1.620 indica soltanto che le alternative includono abbastanza risposte corrette.</p>"
    )
    contents.append(
        table(
            [
                "Video riesaminati",
                "Prima scelta",
                "Prime 2",
                "Prime 3",
                "Prime 5",
                "Prime 10",
                "Tutte",
            ],
            [[n, *v] for n, v in limits.items()],
        )
    )
    contents.append(
        "<p>Il Raspberry ha elaborato 5.400 confronti in 149,6 secondi, con circa 275 MiB di memoria al picco. Nessuna variante mMARCO ha migliorato le 1.447 concordanze di partenza.</p>"
    )
    md = read(D / "deberta-analysis.json")
    mini = read(D / "hypotheses-analysis.json")
    assert md["baseline"] == mini["baseline"] and md["ceiling"] == mini["ceiling"]
    contents.append(
        "<h2>Confronto fra mDeBERTa e MiniLM</h2><p>Abbiamo ripetuto i 1.800 confronti fra titolo, canale e categoria generale sugli stessi 600 video, con le stesse tre alternative. Il modello locale mDeBERTa quantizzato ha superato i sei controlli su frasi affermative e negative. Il calcolo sul Raspberry ha richiesto 303,5 secondi per 1.800 coppie con un picco di circa 660 MiB. Il punteggio combinato può cambiare soltanto la categoria scelta. I 1.800 video accettati restano gli stessi.</p>"
    )
    rows = [["MiniLM", *mini["effects"]["channel"], "—"]]
    for key, label in [
        ("inclusive", "mDeBERTa"),
        ("contradiction", "mDeBERTa, penalità per contraddizione"),
        ("contrast", "mDeBERTa, confronto diretto"),
    ]:
        solo, gain, loss, hits, total, lo, hi = md["effects"][key]
        assert hits == md["baseline"] + gain - loss and total == summary["cvdeberta/" + key]["hits"]
        rows.append([label, solo, gain, loss, hits, total, f"{lo:.1f} / {hi:.1f}"])
    contents.append(
        table(
            [
                "Prova",
                "Da solo su 600",
                "Correzioni",
                "Nuovi errori",
                "Combinato su 600",
                "Totale su 1.800",
                "Intervallo del saldo",
            ],
            rows,
        )
    )
    contents.append(
        "<p>Le prime due righe usano lo stesso criterio di confronto fra conferma e altre risposte. Le successive misurano il contributo della contraddizione. Gli intervalli al 95% descrivono il saldo rispetto alle 1.447 concordanze di partenza su 10.000 ricampionamenti per canale, con previsioni fisse.</p>"
    )
    hypotheses = read(D / "hypotheses-analysis.json")
    contents.append("<h2>Il nome del canale e la definizione aiutano?</h2>")
    contents.append(
        f"<p>Sui 600 video meno sicuri fra i 1.800 scelti, il modello di partenza concorda con DeepSeek {hypotheses['baseline']} volte. La categoria corretta e utilizzabile rientra nelle prime tre in {hypotheses['ceiling']} casi. Le altre 1.200 decisioni restano identiche.</p>"
    )
    contents.append(
        "<p>Per ciascuna delle tre categorie candidate abbiamo chiesto a MiniLM di valutare la compatibilità con il testo. La prima prova usa il titolo e il nome della categoria. La seconda aggiunge il nome del canale. La terza sostituisce la categoria con la sottocategoria prevista e, quando disponibile, la prima frase di chiarimento del catalogo. La quarta e la quinta riga usano la differenza tra prove consecutive.</p>"
    )
    rows = []
    for k, label in [
        ("title", "Titolo"),
        ("channel", "Titolo e canale"),
        ("leaf", "Dettaglio della sottocategoria"),
        ("author_delta", "Solo effetto del canale"),
        ("leaf_delta", "Solo effetto del dettaglio"),
        ("adjusted_title", "Titolo calibrato"),
        ("adjusted_channel", "Canale calibrato"),
        ("adjusted_leaf", "Dettaglio calibrato"),
    ]:
        v = hypotheses["effects"][k]
        assert (
            v[-1] == summary["cvhypotheses/" + k]["hits"]
            and v[3] == hypotheses["baseline"] + v[1] - v[2]
        )
        rows.append([label, *v])
    contents.append(
        table(
            [
                "Prova",
                "Segnale da solo su 600",
                "Correzioni",
                "Nuovi errori",
                "Combinazione su 600",
                "Totale su 1.800",
            ],
            rows,
        )
    )
    before, after = hypotheses["correlation"]
    contents.append(
        f"<p>Le ultime tre righe sottraggono il punteggio medio assegnato alla stessa descrizione in presenza di quattro frasi generiche. La correlazione fra lunghezza della descrizione dettagliata e punteggio, misurata rispetto alla media delle tre alternative di ogni video, passa da {before:.2f} a {after:.2f}. La calibrazione attenua questa associazione. Nessuna combinazione supera il modello di partenza sulle 600 decisioni.</p>"
    )
    coverage = read(D / "coverage-analysis.json")
    contents.append(
        "<h2>Nuovi canali per i temi meno rappresentati</h2><p>Le 33 ricerche pubbliche hanno fornito 469 video ordinari di altrettanti canali nuovi. DeepSeek ha ricevuto il titolo e il nome del canale. La classificazione è costata "
        + f"{coverage['cost'] / 1000000:.6f}".replace(".", ",")
        + " USD. Restano 458 esempi dopo aver escluso gli esiti senza tema utilizzabile e la famiglia musicale.</p>"
    )
    contents.append(
        "<p>Consideriamo le 111 sottocategorie utilizzabili. La raccolta precedente usa un esempio per coppia canale e sottocategoria. La nuova usa un solo video per canale. Il conteggio dei canali per tema è cumulativo.</p>"
    )
    contents.append(
        table(
            ["Raccolta", "Esempi aggiunti", "Temi assenti", "Meno di 5 canali", "Almeno 11 canali"],
            [[label, *v] for label, v in zip(["Precedente", "Nuova"], coverage["support"])],
        )
    )
    rows = []
    for key, label in [("previous", "Precedente"), ("fresh", "Nuova"), ("both", "Entrambe")]:
        h = summary["cvcoverage/" + key]["hits"]
        plus, minus, lo, hi = coverage["changes"][key]
        assert h == summary["cvtargeted/targeted"]["hits"] + plus - minus
        rows.append(
            [
                label,
                summary["cvcoverage/" + key + "_alone"]["hits"],
                h,
                summary["cvcoverage/" + key + "_centered"]["hits"],
                f"{lo:g} / {hi:g}",
            ]
        )
    contents.append(
        table(
            [
                "Esempi usati",
                "Ausiliario",
                "Completo",
                "Completo dopo centratura",
                "Intervallo del saldo",
            ],
            rows,
        )
    )
    draws = coverage["draws"]
    contents.append(
        f"<p>Ogni colonna conta le concordanze su 1.800 decisioni. La centratura rimuove lo spostamento medio dei punteggi sui dati di addestramento. L’intervallo al 95% confronta il modello completo prima della centratura con le 1.446 concordanze della selezione mirata, ricampionando i canali 10.000 volte. Venti estrazioni da 458 esempi dalla raccolta precedente ottengono da {min(draws)} a {max(draws)} concordanze. La nuova raccolta migliora la varietà dei temi ma non il risultato del modello completo.</p>"
    )
    expand = read(D / "targeted-analysis.json")
    assert expand["baseline"] == summary["cvcandidate/blend"]["hits"]
    contents.append(
        "<h2>Più esempi per le sottocategorie meno rappresentate</h2><p>Abbiamo usato 2.045 video di 173 canali esterni, separati sia dallo sviluppo sia dalla prova finale. Dopo le esclusioni e il limite di un esempio per coppia canale e sottocategoria restano "
        + str(expand["available"])
        + " esempi per "
        + str(expand["used"])
        + " sottocategorie. Ogni gruppo punta ad avere almeno 11 canali di addestramento per sottocategoria. La disponibilità di esempi esterni limita il risultato.</p>"
    )
    contents.append(
        table(
            [
                "Gruppo",
                "Video aggiunti",
                "Temi integrati",
                "Canali aggiunti",
                "Temi sotto 11 prima",
                "Dopo",
            ],
            [[i + 1, *v] for i, v in enumerate(expand["folds"])],
        )
    )
    contents.append(
        "<p>Il confronto usa il modello di partenza con 1.445 concordanze. Le varianti ponderate riducono la correzione in base alla probabilità che la sottocategoria prevista sia già ben rappresentata. Le righe con media casuale combinano le previsioni di 20 estrazioni di pari dimensione. I guadagni e le perdite includono i cambi di selezione. Gli intervalli descrivono il saldo di concordanze su 10.000 ricampionamenti per canale, con previsioni fisse.</p>"
    )
    rows = []
    for k, label in [
        ("targeted", "Mirata"),
        ("random_mean", "Media casuale"),
        ("restricted", "Mirata ponderata"),
        ("restricted_mean", "Media casuale ponderata"),
    ]:
        h = summary["cvtargeted/" + k]["hits"]
        plus, minus, lo, hi = expand["paired"][k]
        assert h == expand["baseline"] + plus - minus
        rows.append([label, h, pct(h / 1800), plus, minus, f"{lo:g} / {hi:g}"])
    contents.append(
        table(
            ["Metodo", "Concordanze", "Precisione", "Guadagni", "Perdite", "Intervallo 95%"], rows
        )
    )
    draws = expand["draws"]
    contents.append(
        f"<p>Le singole estrazioni casuali ottengono da {min(draws)} a {max(draws)} concordanze. La selezione mirata rientra in questo intervallo. Il vantaggio di una risposta rispetto al modello di partenza è incerto.</p>"
    )
    contents.append(
        table(
            [
                "Canali di esempio prima",
                "Concordanze prima",
                "Dopo la selezione mirata",
                "Guadagni",
                "Perdite",
            ],
            [
                [label, *v]
                for label, v in zip(["Da 0 a 4", "Da 5 a 10", "Almeno 11"], expand["groups"])
            ],
        )
    )
    contents.append(
        "<p>Le fasce in questa tabella usano la prima risposta di DeepSeek per suddividere le concordanze dopo la prova. La tabella successiva considera solo i casi stabili del modello di partenza.</p>"
    )
    support = read(D / "support-analysis.json")
    terms = read(D / "terms-analysis.json")
    contents.append(
        "<h2>Quanto contano gli esempi di altri canali?</h2><p>Per ciascun video abbiamo contato i canali di addestramento del campione di sviluppo che presentano la stessa sottocategoria indicata da DeepSeek. Il conteggio esclude lo storico e le altre raccolte. Usiamo la sottocategoria di riferimento solo per questa analisi a posteriori. La tabella riguarda i video selezionati con tre risposte concordi sulla categoria generale utilizzabile. Un canale può comparire in più fasce.</p>"
    )
    contents.append(
        table(
            ["Canali di esempio", "Canali valutati", "Video", "Errori", "Tasso di errore"],
            [
                [label, c, n, e, pct(e / n)]
                for label, (c, n, e) in zip(["Da 0 a 4", "Da 5 a 10", "Almeno 11"], support["rows"])
            ],
        )
    )
    lo, hi = support["ci"]
    contents.append(
        f"<p>La differenza nel tasso di errore tra la prima e l’ultima fascia ha un intervallo descrittivo al 95% da {lo:g} a {hi:g} punti percentuali su 10.000 ricampionamenti per canale. I modelli restano fissi. Le fasce contengono temi diversi, quindi il confronto da solo non misura il beneficio di aggiungere esempi.</p>"
    )
    contents.append(
        "<h3>Espressioni dei titoli</h3><p>Tre modelli usano le rappresentazioni linguistiche dei titoli. Il primo calcola una media pesata, il secondo somma le somiglianze con espressioni di altri canali, il terzo considera la corrispondenza più forte. Ogni prova combinata assegna il 20% del peso al titolo su scala logaritmica. L’ultima colonna usa sempre i 400 video meno sicuri del modello di confronto.</p>"
    )
    rows = []
    for key, label in [
        ("baseline", "Modello di confronto"),
        ("pooled", "Media"),
        ("terms", "Somiglianze"),
        ("peak", "Massimo"),
        ("pooled_blend", "Con media"),
        ("terms_blend", "Con somiglianze"),
        ("peak_blend", "Con massimo"),
    ]:
        h = summary["cvcandidate/blend" if key == "baseline" else "cvterms/" + key]["hits"]
        fixed, replaced, gain, loss, tail = terms[key]
        assert fixed == terms["baseline"][0] + gain - loss
        rows.append([label, h, replaced, fixed, tail])
    contents.append(
        table(["Metodo", "Concordanze", "Sostituzioni", "Stessi 1.800 video", "Ultimi 400"], rows)
    )
    contents.append(
        f"<p>Nei {support['changes']} casi in cui i tre modelli concordano su una categoria diversa e ammessa, seguire il loro voto correggerebbe {support['fixed']} risposte e ne comprometterebbe {support['lost']}.</p>"
    )
    jack = read(D / "jackknife-analysis.json")
    effects = read(D / "residual-analysis.json")
    contents.append(
        f"<h2>Quanto può migliorare la selezione?</h2><p>Il modello di confronto conserva {jack['eligible']} video dopo i filtri. Se conoscessimo le risposte corrette e cambiassimo soltanto quali video accettare, il limite sarebbe di {jack['ceiling']} concordanze su 1.800. La selezione attuale ne perde {jack['ceiling'] - jack['hits']}.</p>"
    )
    contents.append(
        "<p>Quattro modelli addestrati su diverse combinazioni di canali hanno valutato ciascun video. La prima colonna conta quanti confermano la scelta del modello di confronto.</p>"
    )
    contents.append(
        table(
            ["Conferme", "Video", "Concordanze", "Errori", "Errori con riferimento stabile"],
            [[j, *v] for j, v in enumerate(jack["buckets"])],
        )
    )
    contents.append(
        table(
            ["Criterio", "Sostituzioni", "Corrette entrate", "Corrette uscite", "Concordanze"],
            [
                [label, *jack["changes"][k]]
                for k, label in [
                    ("votes", "Conferme"),
                    ("lower", "Punteggio minimo"),
                    ("divergence", "Divergenza fra previsioni"),
                ]
            ],
        )
    )
    contents.append(
        "<h3>Correzioni apprese dai canali di addestramento</h3><p>La prima variante confronta video con contenuti simili. La seconda considera anche la somiglianza fra le probabilità assegnate alle categorie. La terza usa tutte e tre le valutazioni di DeepSeek per i soli canali di addestramento. Ogni confronto usa sempre la prima risposta come riferimento.</p>"
    )
    rows = []
    for k, label in [
        ("context", "Contenuto"),
        ("joint", "Contenuto e probabilità"),
        ("soft", "Tre valutazioni"),
    ]:
        for suffix, mode in [("", "Nuova selezione"), ("_fixed", "Stessi video")]:
            values = effects[k + suffix]
            hits = summary["cvresidual/" + k + suffix]["hits"]
            assert hits == jack["hits"] + sum(values[::2]) - sum(values[1::2])
            rows.append([label, mode, *values, hits])
    contents.append(
        table(
            [
                "Metodo",
                "Selezione",
                "Correzioni",
                "Nuovi errori",
                "Corrette entrate",
                "Corrette uscite",
                "Concordanze",
            ],
            rows,
        )
    )
    bands = []
    for archive, key in [("cvcandidate", "blend"), ("cvresidual", "context")]:
        p = np.load(D / (archive + ".npz"))[key]
        pred = p.argmax(1)
        ix = np.flatnonzero(valid & (pred != 17))
        ix = ix[np.argsort(-p[ix].max(1), kind="stable")[:1800]]
        hits = (pred[ix] == y[ix]).reshape(9, 200).sum(1)
        assert hits.sum() == summary[archive + "/" + key]["hits"]
        bands.append(hits)
    contents.append(
        "<h3>Concordanze ogni 200 decisioni</h3><p>Ogni metodo ordina i video dal più affidabile al meno affidabile. Le fasce possono contenere video diversi.</p>"
    )
    contents.append(
        table(
            ["Posizione", "Modello di confronto", "Correzione per contenuto"],
            [[f"{200 * j + 1}–{200 * j + 200}", a, b] for j, (a, b) in enumerate(zip(*bands))],
        )
    )
    local = read(D / "local3-analysis.json")
    second, third, lower = local["ranks"]
    contents.append(
        f"<h2>Quando il modello confonde due argomenti</h2><p>In {local['errors']} disaccordi su {local['channels']} canali, DeepSeek ha indicato tre volte la stessa categoria utilizzabile. Il modello la collocava al secondo posto in {second} casi, al terzo in {third} e più in basso in {lower}. La tabella mostra le dieci confusioni più frequenti.</p>"
    )
    contents.append(table(["Scelta locale", "Categoria di riferimento", "Casi"], local["pairs"]))
    contents.append(
        "<p>Per ciascuno dei 1.800 video già scelti abbiamo confrontato le prime tre categorie con esempi simili dello storico. Ogni canale storico contribuisce con un solo esempio per confronto. Le ultime due colonne riguardano solo i video per cui le tre valutazioni concordano su una categoria utilizzabile.</p>"
    )
    rows = []
    for k, label in [
        ("ridge", "Regressione locale"),
        ("density", "Somiglianza media"),
        ("joint", "Combinazione"),
    ]:
        h = summary["cvlocal3/" + k]["hits"]
        fixed, harmed, a, b = local["effects"][k]
        assert local["ceilings"][0] + fixed - harmed == h
        rows.append((label, h, fixed, harmed, a, b))
    contents.append(
        table(
            [
                "Metodo",
                "Concordanze",
                "Correzioni",
                "Nuovi errori",
                "Correzioni su casi stabili",
                "Nuovi errori su casi stabili",
            ],
            rows,
        )
    )
    contents.append(
        "<h3>Quanto può aiutare riordinare le alternative?</h3><p>Il massimo teorico presuppone di conoscere in anticipo la risposta di DeepSeek. Manteniamo gli stessi video ed escludiamo la categoria musicale dalle risposte valide. Per arrivare a 1.620 concordanze, scegliere fra due categorie è insufficiente anche con una scelta perfetta.</p>"
    )
    contents.append(
        table(
            ["Categorie considerate", "Massimo teorico", "Percentuale massima"],
            [(j, v, pct(v / 1800)) for j, v in zip([1, 2, 3, 5, 25], local["ceilings"])],
        )
    )
    strata = read(D / "hierarchy-topics.json")
    rows = []
    for key, label in [
        ("baseline", "Modello di confronto"),
        ("sum", "Somma"),
        ("max", "Massimo"),
        ("votes", "Tre valutazioni in addestramento"),
        ("sum_blend", "Combinazione con somma"),
        ("max_blend", "Combinazione con massimo"),
        ("votes_blend", "Combinazione con tre valutazioni"),
    ]:
        v = summary["cvcandidate/blend" if key == "baseline" else "cvhierarchy/" + key]
        assert (
            sum(n for _, n, _ in strata[key]) == 1800
            and sum(h for _, _, h in strata[key]) == v["hits"]
        )
        rows.append(
            (
                label,
                v["hits"],
                pct(v["precision"]),
                v["music"],
                *[f"{h}/{n}" for _, n, h in strata[key]],
            )
        )
    contents.append(
        "<h2>Dalle 113 sottocategorie alla categoria principale</h2><p>Ogni prova sceglie una sola categoria. Le combinazioni assegnano il 75% del peso al modello precedente e il 25% alla variante gerarchica su scala logaritmica. Le ultime tre colonne distinguono i video per numero di temi indicati da YouTube. Ogni metodo sceglie i propri 1.800 video.</p>"
    )
    contents.append(
        table(
            [
                "Metodo",
                "Concordanze",
                "Precisione",
                "Musicali ammessi",
                "Nessun tema",
                "Un tema",
                "Più temi",
            ],
            rows,
        )
    )
    from research.goal90.offline_goal90_robust import refs
    from research.goal90.offline_goal90_stable_ranks import selection

    judgments = refs()
    assert np.array_equal(judgments[:, 0], y)
    basepred, kept = selection(s, np.load(D / "cvcandidate.npz")["blend"])
    errors = kept & (basepred != y)
    stable = (judgments == y[:, None]).all(1)
    alternative = (judgments[:, 1:] == basepred[:, None]).any(1)
    contents.append(
        f"<p>Su {errors.sum()} disaccordi del modello di confronto, DeepSeek ha indicato la stessa categoria tre volte in {(errors & stable).sum()} casi. In {(errors & alternative).sum()} casi almeno una risposta successiva coincide con il modello. Il punteggio usa sempre la prima risposta. La variabilità del riferimento richiede una verifica umana prima di attribuire tutti i disaccordi al modello.</p>"
    )
    outcomes = read(D / "selection-change.json")
    captions = {
        "cvcandidate/third": "Cambio con la terza categoria",
        "cvcandidate/selection": "Nuova stima di affidabilità",
        "cvcandidate/blend": "Selezione combinata",
        "cvcandidate/joint": "Selezione e terza categoria",
        "cvrescue/pair": "Probabilità che bastino due categorie",
        "cvchannel/direct": "Preferenza per il tema del canale",
        "cvchannel/third": "Terza categoria sostenuta dal canale",
    }
    contents.append(
        "<h2>Scelta dei video e terza categoria</h2><p>Il confronto parte dalle 1.444 concordanze del metodo cvhard/neighbors. Dieci modelli interni, ciascuno addestrato escludendo due dei cinque gruppi di canali, stimano quanto siano affidabili le proposte. I canali valutati restano esclusi anche quando si addestra il modello che seleziona i video.</p>"
    )
    contents.append(
        table(
            [
                "Metodo",
                "Video sostituiti",
                "Correzioni",
                "Nuovi errori",
                "Corretti entrati",
                "Corretti usciti",
                "Saldo",
                "Concordanze",
            ],
            [
                (
                    label,
                    v["replaced"],
                    v["fixed"],
                    v["harm"],
                    v["added"],
                    v["removed"],
                    v["net"],
                    v["first_three"][0],
                )
                for k, label in captions.items()
                for v in [outcomes[k]]
            ],
        )
    )
    sel = outcomes["cvcandidate/blend"]
    contents.append(
        f"<p>La selezione combinata conserva le categorie e sostituisce {sel['replaced']} video. Nelle tre letture di DeepSeek ottiene {', '.join(map(str, sel['first_three']))} concordanze, contro 1444, 1447 e 1439 del controllo. Il guadagno sulla prima lettura non si ripete nella terza.</p>"
    )
    contents.append(
        '<p>Le <a style="color:#8debd9" href="https://developers.google.com/youtube/data/reference/rest/v3/channels">schede pubbliche YouTube</a> hanno fornito descrizioni utilizzabili per 342 canali e parole chiave per 265 su 395. I video con informazioni mancanti restano nel campione. Aggiungere i dati dei canali a E5 porta le concordanze da 1.435 a 1.432. Dare direttamente più peso al tema del canale penalizza in particolare i canali con più temi.</p>'
    )
    bands = read(D / "margin-strata.json")
    upper = summary["cvhard/neighbors"]["hits"] + sum(x["runner_up"] for x in bands)
    contents.append(
        f"<h2>Limite della seconda scelta</h2><p>Abbiamo ordinato le 1.800 decisioni di cvhard/neighbors per distanza tra i punteggi delle prime due categorie. Se potessimo sempre scegliere la migliore delle due senza cambiare i video, avremmo al massimo {upper} concordanze. Ne mancherebbero {1620 - upper}. Questo limite usa le etichette a posteriori.</p>"
    )
    contents.append(
        table(
            [
                "Scarto tra prima e seconda",
                "Video",
                "Errori",
                "Riferimento secondo",
                "Errori stabili con tema",
                "Tema assente o escluso",
            ],
            [
                (name, r["n"], r["errors"], r["runner_up"], r["stable"], r["unavailable"])
                for name, r in zip(["Piccolo", "Medio", "Grande"], bands, strict=True)
            ],
        )
    )
    tiny = read(D / "tiny-audit.json")
    captions = dict(
        baseline="Controllo",
        first_order="Prima proposta in posizione A",
        second_order="Prima proposta in posizione B",
        logmean="Media dei rapporti logaritmici",
        agree="Cambio solo con due risposte concordi",
        strict="Cambio solo con due punteggi oltre 80%",
    )
    contents.append(f"""<h2>Prova separata con Qwen3 da 0,6 miliardi di parametri</h2>
    <p>Il Raspberry ha confrontato due categorie su {tiny["n"]} video di {tiny["channels"]} canali. Abbiamo estratto i video in ordine deterministico dai 600 casi con lo scarto più piccolo tra le prime due proposte, escludendo coppie con musica. Il <a style="color:#8debd9" href="https://huggingface.co/unsloth/Qwen3-0.6B-GGUF">modello locale a 4 bit</a> ha ricevuto titolo e canale due volte, invertendo le opzioni A e B. Questi risultati riguardano il campione difficile e non modificano le metriche sui 2.000 video.</p>
    <p>La risposta resta uguale in {tiny["consistent"]} casi e cambia in {tiny["n"] - tiny["consistent"]}. In {tiny["out_of_pair"]} casi nessuna delle due opzioni coincide con il riferimento. Il punteggio applicato alla soglia dell’80% è relativo alle due lettere e non è una probabilità calibrata di classificazione corretta.</p>""")
    contents.append(
        table(
            ["Metodo", "Concordanze su 96", "Cambi", "Errori corretti", "Errori introdotti"],
            [
                (captions[k], v["correct"], v["changes"], v["fixed"], v["lost"])
                for k, v in tiny["methods"].items()
            ],
        )
    )
    contents.append(
        f"<p>Le due letture per titolo hanno richiesto complessivamente {tiny['seconds']} secondi di inferenza, con mediana di {tiny['median']} secondi per titolo e 95° percentile di {tiny['p95']} secondi. Il picco osservato per il processo del modello è stato di {tiny['peak_mib']} MiB di memoria residente. Temperatura massima osservata di {tiny['max_c']} °C.</p>"
    )
    yn = read(D / "yesno-audit.json")
    assert yn["n"] == tiny["n"] and yn["methods"]["baseline"] == tiny["methods"]["baseline"]
    captions = dict(
        baseline="Controllo",
        relative="Punteggio più alto",
        unique="Sì solo alla seconda",
        strict="Seconda sopra 80%, prima sotto 20%",
    )
    contents.append(
        f"<h3>Due domande separate sullo stesso campione</h3><p>Invece di scegliere fra A e B, il modello valuta ciascuna categoria con una domanda sì o no. Accetta entrambe in {yn['both_yes']} casi, le rifiuta entrambe in {yn['neither']} e ne sceglie una sola in {yn['different']}. La prova ha richiesto {yn['seconds']} secondi e un picco osservato di {yn['peak_mib']} MiB. Le regole di confronto sono state fissate prima di calcolare gli esiti. Il campione era già stato utilizzato per la prima prova.</p>"
    )
    contents.append(
        table(
            ["Metodo", "Concordanze su 96", "Cambi", "Errori corretti", "Errori introdotti"],
            [
                (captions[k], v["correct"], v["changes"], v["fixed"], v["lost"])
                for k, v in yn["methods"].items()
            ],
        )
    )
    hard = read(D / "hard-audit.json")
    splits = read(D / "hard-splits.json")
    asks = sum(r[2] for v in splits for r in v)
    choices = [
        "Controllo precedente",
        "Più peso agli esempi difficili",
        "Esempi simili di categorie diverse",
        "Peso ridotto per canali frequenti",
        "Rappresentazione supervisionata",
        "Rappresentazione per somiglianza",
    ]
    contents.append(
        f"<h2>Addestramento sulle categorie confuse più spesso</h2><p>In ogni divisione selezioniamo le coppie per cui il modello storico sbaglia almeno quattro volte sugli altri canali. Il confronto mirato ha interessato {asks} video prima delle esclusioni, a parità di selezione finale. Le tre colonne riportano le concordanze con tre letture di DeepSeek degli stessi titoli. Solo la prima determina il punteggio.</p>"
    )
    contents.append(
        table(
            [
                "Metodo",
                "Prima",
                "Seconda",
                "Terza",
                "Correzioni",
                "Nuovi errori",
                "Divergenze stabili con tema",
            ],
            [
                (label, *v["correct"], v["fixed"], v["lost"], v["stable_remaining"])
                for label, v in zip(choices, hard.values(), strict=True)
            ],
        )
    )
    run = hard["cvhard/neighbors"]
    contents.append(
        f"<p>Il miglior confronto mirato corregge {run['fixed']} errore e ne introduce {run['lost']}. Il vantaggio è limitato a {run['gain_channels']} canale. L’intervallo al 95% comprende zero. Le ultime due righe usano una trasformazione dei vettori da 1.024 a 128 dimensioni, addestrata su 16.324 esempi storici. Accostare esempi dello stesso tema su canali diversi migliora la trasformazione da sola da {summary['cvproject/plain']['hits']} a {summary['cvproject/cross']['hits']} concordanze, ma peggiora il confronto finale.</p>"
    )
    ranks = read(D / "stable-ranks.json")
    duels = read(D / "duel-audit.json")
    bins = ranks["bins"]
    contents.append(
        f"<h2>Quando la categoria corretta è seconda</h2><p>Il controllo E5 e MiniLM diverge dalla categoria indicata tre volte su {sum(bins)} video di {ranks['channels']} canali. Il riferimento era al secondo posto in {bins[0]} casi, al terzo in {bins[1]}, dal quarto al sesto in {bins[2]} e oltre il sesto in {bins[3]}. Le risposte di DeepSeek servono a misurare queste frequenze dopo le previsioni.</p>"
    )
    contents.append(
        table(
            [
                "Categoria di riferimento",
                "Categoria assegnata",
                "Casi",
                "Canali",
                "Riferimento al 2° posto",
            ],
            ranks["pairs"],
        )
    )
    captions = [
        "Controllo E5 e MiniLM",
        "Confronto fra due categorie",
        "Tre contro la prima",
        "Confronti a coppie fra tre",
        "Confronti a coppie fra cinque",
        "Solo esempi unanimi",
        "Voti frazionari",
        "Peso ridotto per i casi instabili",
    ]
    contents.append(
        "<p>Tutte le varianti qui sotto mantengono gli stessi 1.800 video. Il confronto usa esempi di altri canali. Il modello con peso ridotto assegna agli esempi instabili il 35% del peso di quelli unanimi. Solo la prima lettura determina il punteggio ufficiale. Le altre due usano gli stessi video e non sono una verifica indipendente.</p>"
    )
    contents.append(
        table(
            [
                "Metodo",
                "Prima",
                "Seconda",
                "Terza",
                "Correzioni",
                "Nuovi errori",
                "Divergenze stabili con tema",
            ],
            [
                (label, *v["correct"], v["fixed"], v["lost"], v["stable_remaining"])
                for label, v in zip(captions, duels.values(), strict=True)
            ],
        )
    )
    run = duels["cvrobust/discount"]
    lo, hi = run["interval"]
    contents.append(
        f"<p>La variante con peso ridotto cambia {run['changed']} scelte. Corregge {run['fixed']} errori e ne introduce {run['lost']}. Il saldo migliora in {run['gain_channels']} canali e peggiora in {run['loss_channels']}. Con 10.000 ricampionamenti per canale, l’intervallo al 95% della variazione rispetto a E5 e MiniLM va da {str(lo).replace('.', ',')} a {str(hi).replace('.', ',')} punti percentuali. Il campione non dimostra ancora un miglioramento ripetibile.</p>"
    )
    teacher = read(D / "teacher-audit.json")
    assert teacher["correct"][0] == summary["cvbias/inclusive"]["hits"]
    groupnames = {
        "unanimous": "Stesso esito tre volte",
        "primary_majority": "Prima risposta confermata una volta",
        "alternative_majority": "Seconda e terza concordi contro la prima",
        "split": "Tre esiti diversi",
    }
    contents.append(
        f"<h2>Quanto cambia il riferimento</h2><p>Abbiamo ripetuto la classificazione degli stessi 2.000 titoli e canali in tre ordini diversi. Su 1.800 decisioni fisse della variante E5 e MiniLM corretta per categoria, le concordanze sono state {', '.join(map(str, teacher['correct']))}. La prima lettura resta il riferimento. Le risposte senza tema e i formati privi di tema rientrano nello stesso esito. Musica e arti dello spettacolo sono raggruppate.</p>"
    )
    contents.append(
        table(
            [
                "Risposte di DeepSeek",
                "Decisioni",
                "Divergenze con la prima",
                "Scelta locale confermata da entrambe le repliche",
            ],
            [(groupnames[k], r["n"], r["misses"], r["twice"]) for k, r in teacher["parts"].items()],
        )
    )
    contents.append(
        f"<p>Tra le {teacher['parts']['unanimous']['misses']} divergenze con esito stabile, {teacher['stable_assignable']} hanno una categoria utilizzabile. Correggendo tutte le divergenze con risposte variabili, a selezione invariata e senza introdurre nuovi errori, il risultato arriverebbe a {teacher['fixed_ceiling']} su 1.800. La ripetibilità di DeepSeek non garantisce la correttezza della categoria. Manca una verifica umana indipendente.</p>"
    )
    contents.append(
        table(["Divergenze stabili più frequenti", "Numero"], teacher["unanimous_confusions"])
    )
    contents.append(
        "<p>La prova di addestramento usa le repliche dei soli canali di addestramento di ciascuna divisione. Il controllo usa E5 con definizioni. La prima variante riduce il peso dei casi instabili al 40%. La seconda divide il peso fra le risposte secondo la frequenza osservata. Le ultime tre varianti cambiano solo la selezione delle 1.800 decisioni del modello E5 e MiniLM. Usano il rischio stimato sulla base degli altri canali.</p>"
    )
    labels = [
        ("Controllo", "cvlate/aligned_blend"),
        ("Peso ridotto", "cvteacher/stable_blend"),
        ("Frequenza delle risposte", "cvteacher/votes_blend"),
        ("Selezione per rischio di tema non utilizzabile", "cvrisk/invalid"),
        ("Selezione per instabilità", "cvrisk/uncertain"),
        ("Selezione per entrambi i rischi", "cvrisk/joint"),
    ]
    contents.append(
        table(
            ["Variante", "Concordanze", "Precisione", "Musicali ammessi"],
            [
                (label, summary[k]["hits"], pct(summary[k]["precision"]), summary[k]["music"])
                for label, k in labels
            ],
        )
    )
    history = read(D / "history-changes.json")
    contents.append(
        f"<h2>Scelta tra categorie con lo storico</h2><p>Il modello ha usato {history['n']} esempi di {history['groups']} gruppi di canali, identificati per nome normalizzato. Abbiamo escluso cinque video privi di canale e sette senza parole nel titolo. Nessuna corrispondenza tra i titoli o i nomi normalizzati dello storico e quelli dei due campioni. Ogni esempio storico riceve proposte calcolate usando altri canali.</p>"
    )
    hlabels = [
        ("Modello storico", "cvlist/ordinary"),
        ("Meno peso ai canali molto presenti", "cvlist/channels"),
        ("Frequenze stimate dalle previsioni", "cvtransfer/estimated"),
        ("Frequenze apprese dagli altri canali", "cvtransfer/supervised"),
        ("Combinazione a peso fisso", "cvlist/ordinary_blend"),
        ("Combinazione appresa", "cvhmeta/aligned_blend"),
        ("Media con il modello E5", "cvhmeta/mean_blend"),
    ]
    contents.append(
        table(
            [
                "Metodo",
                "Concordanze",
                "Precisione",
                "Errori corretti",
                "Nuovi errori",
                "Saldo per selezione",
                "Variazione totale",
            ],
            [
                (label, summary[k]["hits"], pct(summary[k]["precision"]), *history["change"][k])
                for label, k in hlabels
            ],
        )
    )
    contents.append(
        f"<p>Il confronto parte dalle {summary[history['baseline']]['hits']} concordanze di E5 e MiniLM con correzione per categoria. Le prime due colonne sugli errori riguardano le decisioni in comune. Il saldo per selezione considera solo i video che entrano o escono dalle 1.800 decisioni.</p>"
    )
    ablation = read(D / "alignment-bootstrap.json")
    assert ablation[-1]["test"] == best
    labels = [
        "E5 con definizioni rispetto al controllo abbinato",
        "MiniLM senza definizioni estese rispetto al controllo abbinato",
        "MiniLM aggiunto a E5",
        "MiniLM diretto rispetto alla media geometrica",
        "Selezione combinata rispetto ai confronti mirati",
        "Aggiunta delle informazioni del canale a E5",
        "Metodo migliore rispetto alla media geometrica",
    ]
    contents.append(
        '<h2>Confronto tra titoli e categorie</h2><p>E5 confronta le parole del titolo con le 115 voci del catalogo. <a style="color:#8debd9" href="https://huggingface.co/onnx-community/multilingual-MiniLMv2-L6-mnli-xnli-ONNX">MiniLM</a> valuta sei frasi per titolo, ciascuna con una categoria proposta dai modelli locali. I 12.000 confronti sono stati eseguiti sul Raspberry. La prova diretta usa il punteggio di MiniLM senza addestrare un ulteriore classificatore.</p>'
    )
    with np.load(D / "nli/predictions.npz") as predictions:
        shortlist = predictions["choices"]
        logits = predictions["logits"]
        assert shortlist.shape == (2000, 6) and logits.shape == (2000, 6, 3)
        idx = (logits[:, :, 0] - logits[:, :, 2]).argmax(1)
        nli = shortlist[np.arange(len(y)), idx]
    allowed = valid & (y != 17) & (y != 25)
    possible = [int((allowed & (shortlist[:, :n] == y[:, None]).any(1)).sum()) for n in (5, 6)]
    contents.append(
        f"<p>Tra i {int(allowed.sum())} video con tema utilizzabile e senza veto, le prime cinque proposte includono la categoria corretta in {possible[0]} casi. Con la sesta si arriva a {possible[1]} casi, {possible[1] - possible[0]} in più. MiniLM sceglie la categoria corretta in {int(((nli == y) & allowed).sum())} casi usando la differenza tra i punteggi di conferma e contraddizione. Questa diagnosi non cambia il denominatore della copertura.</p>"
    )
    bias = read(D / "nli/bias.json")
    assert bias["raw"]["correct"] == int(((nli == y) & allowed).sum())
    contents.append(
        f"<p>MiniLM da solo sceglie la categoria corretta in {bias['raw']['correct']} casi. Dopo aver sottratto la preferenza media per ogni categoria e corretto la scala dei punteggi usando altri canali, arriva a {bias['centered']['correct']}. Con il punteggio che considera anche le risposte neutrali arriva a {bias['inclusive']['correct']}. Il modello combinato resta a {summary['cvbias/inclusive']['hits']} concordanze. Gli ingressi musicali passano da {summary['cvlate/aligned_blend']['music']} a {summary['cvbias/inclusive']['music']}.</p>"
    )

    def band(x):
        return f"da {x[0]:.2f} a {x[1]:.2f}".replace(".", ",")

    contents.append(
        table(
            ["Confronto", "Prima", "Dopo", "Saldo", "Intervallo al 95% in punti percentuali"],
            [
                (
                    name,
                    summary[row["control"]]["hits"],
                    summary[row["test"]]["hits"],
                    row["net"],
                    band(row["interval"]),
                )
                for name, row in zip(labels, ablation, strict=True)
            ],
        )
    )
    contents.append(
        "<p>Ogni confronto usa 1.800 decisioni, con 10.000 ricampionamenti per canale. Se l’intervallo comprende zero, il campione non permette di stabilire il segno della variazione con sufficiente affidabilità.</p>"
    )
    bank = read(D / "training-extra/meta.json")
    channels = len({r["channel"] for r in bank.values()})
    contents.append(
        f"<p>La prova con nuovi canali aggiunge {len(bank)} video da {channels} canali separati sia dallo sviluppo sia dalla verifica finale. Il controllo usa lo stesso vocabolario e gli stessi pesi di combinazione, senza le etichette dei video aggiunti.</p>"
    )
    strata = read(D / "channel-strata.json")
    contents.append(
        "<h2>Un canale può parlare di più temi</h2><p>Le righe descrivono le decisioni della media geometrica di controllo. Usiamo le risposte di DeepSeek per interpretare gli errori a posteriori. Il modello non conosce questi gruppi quando classifica un video.</p>"
    )
    titles = {
        "single": "Un solo esito nel campione",
        "confirmed_multi": "Più temi confermati nelle due prove",
        "unstable_multi": "Più temi nella prima prova, senza doppia conferma",
        "uncertain": "Un tema al massimo, insieme a esiti incerti o esclusi",
    }
    contents.append(
        table(
            ["Esiti sul canale", "Canali", "Decisioni", "Errori", "Di cui riferimento cambiato"],
            [
                (label, r["channels"], r["decisions"], r["errors"], r["changed"])
                for k, label in titles.items()
                for r in [strata[k]]
            ],
        )
    )
    swaps = read(D / "changes-nested.json")
    contents.append(
        "<h2>Cosa cambia con il confronto tra categorie</h2><p>Le correzioni e i nuovi errori riguardano video classificati da entrambi i metodi. Il saldo comprende anche i video entrati o usciti dalle 1.800 decisioni.</p>"
    )
    captions = {
        "choose": "Scelta per fiducia",
        "geometric": "Media geometrica",
        "nested": "Confronto per sottocategoria",
    }
    contents.append(
        table(
            ["Metodo", "Corretti", "Nuovi errori", "Corretti entrati", "Corretti usciti", "Saldo"],
            [
                (
                    captions[k.split("/")[1]],
                    r["corrected"],
                    r["introduced"],
                    r["entered_hits"],
                    r["exited_hits"],
                    r["net"],
                )
                for k, r in swaps.items()
            ],
        )
    )
    b = read(D / "channel-bootstrap.json")
    assert b["misses"] == 1800 - summary["cvbank/control_log"]["hits"]
    contents.append(
        f"<h2>Quanto incidono i canali nel modello di controllo</h2><p>Le divergenze coinvolgono {b['channels_with_errors']} dei {b['channels_used']} canali con almeno una decisione. I 40 canali con più errori ne raccolgono {b['top40']}. In {b['changed_reference']} divergenze DeepSeek ha cambiato categoria o stato alla seconda prova. In {b['alternate_support']} casi la seconda risposta coincide con la previsione locale. Il punteggio usa sempre la prima risposta.</p>"
    )

    def interval(k):
        lo, hi = b[k]
        return f"da {lo:.2f} a {hi:.2f}".replace(".", ",")

    contents.append(
        f"<p>Ricampionando 10.000 volte i 395 canali a decisioni fisse, l’intervallo descrittivo al 95% della precisione del controllo va {interval('control')}%. La nuova combinazione cambia il risultato di {interval('effect_blend')} punti percentuali, i dati aggiuntivi di {interval('effect_labels')} punti. Entrambi gli intervalli includono zero. Il calcolo non tiene conto della selezione del metodo sul campione di sviluppo.</p>"
    )
    contents += [
        f"<h2>Le {len(misses)} divergenze del metodo migliore</h2>",
        table(["Gruppo", "Casi"], parts.items()),
        f"<p>Sui medesimi 1.800 video, scegliendo sempre la prima proposta giusta fra le {len(summary)} varianti, raggiungeremmo al massimo {info['oracle_fixed']} concordanze. La soglia è 1.620. La distanza fra questo massimo teorico e la soglia è di {abs(1620 - info['oracle_fixed'])} risposte. Potendo anche cambiare i video selezionati, il limite teorico sale a {int(correct.sum())}. Questi limiti usano le etichette di riferimento e non rappresentano risultati ottenuti dal modello.</p>",
        "<h2>Confusioni più frequenti</h2>",
        table(["Riferimento → previsione", "Casi"], info["pairs"]),
        "<h2>Risultati per categoria</h2>",
        table(
            ["Categoria DeepSeek", "Decisioni", "Errori", "Concordanza"],
            [(name, n, e, pct((n - e) / n) if n else "—") for name, n, e in info["by_family"]],
        ),
        f"<h2>Come leggere i risultati</h2><p>La precisione indica la concordanza con la prima risposta di DeepSeek. Cambiando l’ordine dei gruppi, DeepSeek ha mantenuto la stessa categoria o lo stesso stato in {reference['family']} casi su 2.000. Le risposte incerte e i formati privi di tema contano come errori quando il modello prende una decisione.</p>",
        "<p>Per le nuove varianti la decisione riguarda la categoria generale. La prima prova comprendeva anche 25 scelte di sottocategoria. La quota del 90% viene applicata al lotto ordinato per affidabilità. Resta da verificare la copertura con un flusso di singoli video.</p>",
        "<p>Il Raspberry si è riavviato durante il caricamento separato del modello da 4 miliardi di parametri. La causa non è confermata. La prova non ha prodotto previsioni utilizzate nel confronto.</p></html>",
    ]
    (D / "risultati-90.html").write_text("".join(contents))
    print("peak KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    main()
