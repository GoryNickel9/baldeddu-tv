"""Generate a standalone review from aggregate, ordinary-video counts only."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "build"
data = json.loads((OUT / "taxonomy-source-20261215.json").read_text(encoding="utf-8"))
rows = data["rows"]
assert [r["id"] for r in rows] == list(range(1, 121))
assert [r["id"] for r in rows if r["exclude"]] == [117]
# First leaf of each existing category identifies the branch in this snapshot.
groups = [
    ("Tecnologia e IA", [1, 7]),
    ("Giochi e collezionismo", [13, 21, 85, 97]),
    ("Cinema, arte e spettacolo", [26, 41, 89, 105, 117]),
    ("Economia, lavoro e società", [30, 73, 101]),
    ("Scienze, istruzione e natura", [36, 68, 81]),
    ("Sport e mobilità", [46, 60]),
    ("Viaggi e geografia", [109]),
    ("Casa, cucina e stile", [51, 55, 78]),
    ("Salute e famiglia", [64, 93]),
]
# Editorial candidates only. Never feed these guesses into scoring.
hints = {
    1: "Scienza e tecnologia",
    7: "Scienza e tecnologia",
    13: "Videogiochi",
    21: "Intrattenimento",
    85: "Nessuna univoca",
    97: "Intrattenimento",
    26: "Film e animazione",
    41: "Umorismo",
    89: "Guide e stile",
    105: "Intrattenimento",
    117: "Intrattenimento",
    30: "Nessuna univoca",
    73: "Notizie e politica",
    101: "Nessuna univoca",
    36: "Istruzione",
    68: "Istruzione",
    81: "Animali",
    46: "Sport",
    60: "Auto e motori",
    109: "Viaggi ed eventi",
    51: "Guide e stile",
    55: "Guide e stile",
    78: "Guide e stile",
    64: "Nessuna univoca",
    93: "Persone e blog",
}
mapping = {rows[k - 1]["group"]: (macro, k) for macro, keys in groups for k in keys}
assert len(mapping) == 25
cross = defaultdict(Counter)
for r in rows:
    macro, k = mapping[r["group"]]
    name = r["group"]
    for title, n in r["sample"].items():
        cross[title][name] += n
    action = "Mantieni"
    hint = hints[k]
    if k == 36:
        name = "Scienze e storia"
        action = "Rinomina categoria"
    if k == 117:
        name = "Arti dello spettacolo"
        action = "Rinomina categoria"
    if r["id"] == 117:
        macro, name, action, hint = (
            "Esclusione permanente",
            "Filtro musicale",
            "Mantieni esclusione",
            "Musica",
        )
    if r["id"] == 118:
        macro, name, action, hint = (
            "Formato",
            "Audio e conversazioni",
            "Sposta fuori dagli interessi",
            "Nessuna univoca",
        )
    r.update(macro=macro, branch=name, action=action, hint=hint)
n = sum(r["count"] for r in rows)
assert n > 0 and all(type(r["count"]) is int and r["count"] >= 0 for r in rows)
if "assigned" in data:
    assert n == data["assigned"]
assert sum(sum(c.values()) for c in cross.values()) == 100
summary = dict(
    date="2026-12-15",
    catalog_categories=len(mapping),
    catalog_leaves=len(rows),
    assigned=n,
    unassigned=data["empty"],
    sample=100,
    channels=data["channels"],
    observed_parents=len(set(r["group"] for r in rows if r["sample"])),
    observed_leaves=sum(bool(r["sample"]) for r in rows),
    youtube_categories=len(cross),
    mixed=sum(sum(c.values()) for c in cross.values() if len(c) > 1),
    cross=cross,
    groups=[
        dict(
            name=g,
            categories=list(dict.fromkeys(r["branch"] for r in rows if r["macro"] == g)),
            leaves=sum(r["macro"] == g for r in rows),
        )
        for g, _ in groups
    ],
    format_id=118,
    blocked_id=117,
    topics=True,
)
assert sum(g["leaves"] for g in summary["groups"]) == 118
api = json.loads((OUT / "topics-aggregates.json").read_text(encoding="utf-8"))
test = json.loads((OUT / "youtube-comparison.json").read_text(encoding="utf-8"))
assert test["youtube"]["api_available"]
summary["api"] = api
summary["coverage"] = test["youtube"]
summary["results"] = {}
for row in rows:
    for source in ["video", "channel"]:
        row[source] = " · ".join(
            f"{topic} ({counts[str(row['id'])]})"
            for topic, counts in api[source + "_ids"].items()
            if str(row["id"]) in counts
        )
with (OUT / "youtube-comparison.csv").open("w", encoding="utf-8-sig", newline="") as file:
    writer = csv.writer(file, delimiter=";")
    writer.writerow(
        [
            "Variante",
            "Soglia",
            "Candidati",
            "Accettati",
            "Concordi DeepSeek",
            "Discordi",
            "Nuovi",
            "Persi",
            "Cambiati",
            "Limite inf. Wilson 95%",
            "Limite sup. Wilson 95%",
        ]
    )
    for name, v in test["variants"].items():
        if not name.startswith(("base", "semantic", "learned", "smoothed", "twofold")):
            continue
        summary["results"][name] = []
        for key in ["standard", "conservative"]:
            item = v[key]
            m = item["additional_usable"]
            summary["results"][name].append([m["correct"], m["local"]])
            writer.writerow(
                [
                    name,
                    str(item["threshold"]).replace(".", ","),
                    m["n"],
                    m["local"],
                    m["correct"],
                    m["local"] - m["correct"],
                    item["gained"]["local"],
                    item["lost"]["local"],
                    item["changed"],
                    *[str(x).replace(".", ",") for x in m["wilson95"] or ["", ""]],
                ]
            )
(OUT / "taxonomy-summary-20261215.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
)
with (OUT / "tassonomia-video.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(
        [
            "ID",
            "Categoria attuale",
            "Sottocategoria",
            "Video nel catalogo",
            "YouTube osservato nel campione",
            "Argomenti video",
            "Argomenti canale",
            "YouTube ipotizzato",
            "Area proposta",
            "Categoria proposta",
            "Azione proposta",
            "Decisione",
            "Note",
        ]
    )
    for r in rows:
        w.writerow(
            [
                r["id"],
                r["group"],
                r["name"],
                r["count"],
                " | ".join(f"{t} ({v})" for t, v in r["sample"].items()),
                r["video"],
                r["channel"],
                r["hint"],
                r["macro"],
                r["branch"],
                r["action"],
                "",
                "",
            ]
        )
html = r"""<!doctype html><html lang="it"><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Baldeddu TV · Tassonomia video</title>
<style>
*{box-sizing:border-box}body{background:#f4f6fb;color:#182135;margin:auto;max-width:1120px;padding:24px;font:16px/1.5 system-ui}header{background:#11223a;color:white;border-radius:20px;padding:clamp(18px,4vw,48px)}h1{font-size:clamp(29px,5vw,47px);line-height:1.1;margin:.5em 0;letter-spacing:-.04em}header p{max-width:760px;color:#dce7ff}small{color:#51617b}header small{color:#99efd6;letter-spacing:.1em}section,details{background:white;border:1px solid #dfe5ef;border-radius:14px;padding:17px;margin:12px 0}summary{cursor:pointer;font-weight:700}h2{font-size:22px;margin:22px 0 8px}h3{margin:8px 0}p{margin:8px 0 13px}.line{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.wide{flex:1;min-width:170px}.tag{color:#075b50;background:#e4f6f0;padding:4px 9px;border-radius:8px;font-size:14px}button,input,select{font:inherit;border:1px solid #b5c3d6;border-radius:9px;padding:9px;background:white;max-width:100%;color:#182135}button{cursor:pointer;background:#15429e;color:white;border:none}button:hover{background:#153575}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:9px;border-bottom:1px solid #e6ebf4;vertical-align:top}th{color:#50627a}td:first-child{min-width:130px}a{color:#194ea2}.item{padding:14px 0;border-top:1px solid #dfe5ef}.item small{display:block;margin-bottom:4px}.box{overflow:auto}.tools{background:#e8eefb}.note{font-size:14px}details details{background:#f9fbfe}summary small{font-weight:400}button:focus-visible,summary:focus-visible{outline:3px solid #209f80}@media(max-width:600px){body{padding:10px}section,details{padding:11px}details details{padding:9px}.line>*{max-width:100%}}@media print{.tools,select,input,button{display:none}.item,tr{break-inside:avoid}}
</style>
<header><small>BALDEDDU TV · 15 DICEMBRE 2026 · BOZZA</small><h1>Come organizzare gli interessi video</h1>
<p>Propongo 9 aree per navigare tra 25 categorie e 118 sottocategorie. I podcast diventano un formato. Musica e concerti restano esclusi. Le nuove aree servono solo a orientarsi e non aggiungono peso alle raccomandazioni.</p>
<div class="line"><span class="tag">Solo video ordinari</span><span class="tag">Nessuna modifica attiva</span></div></header>
<h2>Quando fidarsi di YouTube</h2>
<section><b>La categoria YouTube può confermare una previsione. Da sola è troppo generica per sostituire il catalogo.</b>
<p>Su 100 video difficili di 82 canali, 28 sono “People &amp; Blogs”. Dieci parlano di tecnologia e dieci di economia. Usare un unico interesse per questi video confonderebbe due preferenze diverse.</p>
<div class="box"><table><thead><tr><th>Categoria YouTube</th><th>Video</th><th>Classificazione DeepSeek degli stessi video</th></tr></thead><tbody id="cross"></tbody></table></div>
<p class="note">Il campione del 14 dicembre copre 7 categorie DeepSeek su 25 e 9 sottocategorie su 120. Le assegnazioni di DeepSeek sono il riferimento del confronto e possono contenere errori. Nessun dato dimostra che “Education” significhi in generale economia.</p>
<small>La richiesta per l’Italia ha restituito 31 voci, di cui 14 assegnabili. Il campione comprende 10 categorie generali. Ogni video può avere più argomenti.</small></section>
<h2>Quanto aiutano gli argomenti ufficiali?</h2>
<section><p>Abbiamo ricevuto argomenti per 92 video e 81 canali su 82. Questi canali coprono 99 video. Per ogni metà del campione, la corrispondenza tra argomenti e categorie è stata ricavata dall’altro gruppo di canali. Il modello accetta solo conferme della sua prima scelta.</p>
<div class="box"><table><thead><tr><th>Segnale di conferma</th><th>Standard · 0,64</th><th>Prudente · 0,83</th></tr></thead><tbody id="results"></tbody></table></div>
<p class="note">Concordi con DeepSeek / accettati su 100 video difficili. Con i due segnali combinati, 26 delle 34 decisioni standard riguardano sport o economia. Il risultato copre 4 categorie su 25. Serve una verifica su altri video prima di cambiare l’algoritmo.</p>
<p>“Technology” compare su 11 video, tutti classificati in Tecnologia e hardware. “Lifestyle (sociology)” ne comprende 43 distribuiti fra cinque categorie. Propongo di tenere i termini generici fuori dagli interessi e di usare quelli specifici solo come conferma.</p>
<div id="official"></div>
<small>I conteggi degli argomenti dei canali sono riferiti ai video del campione. Una scheda può contribuire a più righe. Le categorie ipotizzate restano proposte editoriali, separate dai dati osservati.</small></section>
<h2>Decisioni proposte</h2>
<section><p><b>1. Mantieni la distinzione tra IA e hardware.</b> Un video sui modelli locali non deve aumentare automaticamente l’interesse per gli smartphone. Nessun accorpamento degli interessi esistenti.</p>
<p><b>2. Rinomina due categorie.</b> “Scienze e storia” comprende anche storia e archeologia. “Arti dello spettacolo” conserva teatro, musical, danza e performance. Un concerto resta escluso anche se YouTube lo classifica come intrattenimento.</p>
<p><b>3. Separa il formato dal tema.</b> Un podcast sulle tasse appartiene a Economia e finanza → Fisco e tasse. Rivaluta podcast e interviste prima della migrazione. Finché il tema resta incerto, non assegnare un interesse.</p>
<p><b>4. Conserva gli identificativi.</b> Mantieni storico e preferenze dei temi invariati. Lascia separati i video musicali già identificati. Nessun trasferimento automatico di punteggi dai podcast ai nuovi temi.</p>
<small>I conteggi del catalogo misurano le assegnazioni dei temi. Il campione dei 100 video è separato dai conteggi di catalogo e non va sommato a essi.</small></section>
<h2>Rivedi la gerarchia</h2>
<section class="tools"><p>Apri un’area per esaminare le categorie. Puoi approvare la proposta, conservare la struttura attuale o scrivere una modifica. I pulsanti di gruppo approvano solo le voci ancora da decidere, anche quando usi la ricerca.</p>
<div class="line"><input class="wide" type="search" placeholder="Cerca un interesse o un ID" aria-label="Cerca" id="search"><button id="all">Approva tutte le voci in sospeso</button><button id="save">Esporta scelte JSON</button></div><p><strong id="counter"></strong></p><small>Le scelte restano in memoria finché la pagina è aperta. Esporta prima di chiudere. Il file non invia dati e non applica modifiche. “YouTube ipotizzato” è un suggerimento da verificare.</small></section>
<main id="tree"></main>
<script>
const data=__DATA__, rows=data.rows, summary=data.summary, controls=new Map(), $=id=>document.getElementById(id);
function el(p,t,s='',cls=''){let e=document.createElement(t);e.textContent=s;e.className=cls;p.append(e);return e}
for(const [k,name] of Object.entries({base:"Senza conferma",twofold_category:"Categoria generale",twofold_video:"Argomenti del video",twofold_channel_topic:"Argomenti del canale",twofold_topics:"Video e canale"})){
let tr=el($("results"),"tr");el(tr,"td",name);for(let pair of summary.results[k])el(tr,"td",pair.join(" / "))}
for(const [key,name] of Object.entries({video:"Argomenti dei video",channel:"Argomenti dei canali",italy:"Categorie italiane"})){
let d=el($("official"),"details");el(d,"summary",name+" · "+Object.keys(summary.api[key]).length);
let t=el(el(d,"div","","box"),"table");let h=el(t,"tr");for(const v of (key==="italy"?["ID","Categoria","Assegnabile"]:["Argomento","Video","Categorie DeepSeek"]))el(h,"th",v);
for(const [k,v] of Object.entries(summary.api[key]).sort((a,b)=>key==="italy"?Number(a[0])-Number(b[0]):total(b[1])-total(a[1]))){
let r=el(t,"tr");el(r,"td",k);el(r,"td",key==="italy"?v.title:total(v));el(r,"td",key==="italy"?(v.assignable?"Sì":"No"):Object.entries(v).map(([a,b])=>a+" ("+b+")").join(" · "))}}
for (const [k,v] of Object.entries(summary.cross).sort((a,b)=>total(b[1])-total(a[1]))){
let tr=el($('cross'),'tr');el(tr,'td',k);el(tr,'td',total(v));el(tr,'td',Object.entries(v).sort((a,b)=>b[1]-a[1]).map(([a,b])=>a+' ('+b+')').join(' · '))}
function total(v){return Object.values(v).reduce((a,b)=>a+b,0)}
function update(){let n=[...controls.values()].filter(c=>c.s.value).length;$('counter').textContent=n+' di 120 voci esaminate · '+(120-n)+' da decidere'}
function approve(sub){for(const r of sub){let c=controls.get(r.id);if(!c.s.value&&!c.note.value.trim())c.s.value='Approva'}update()}
function group(p,key,sub,depth){
let d=el(p,'details');let header=el(d,'summary',key+'  ');el(header,'small',' · '+sub.length+' voci');
el(d,'button','Approva voci in sospeso').onclick=()=>approve(sub);
if(!depth){for(let name of new Set(sub.map(r=>r.branch)))group(d,name,sub.filter(r=>r.branch===name),1);return}
for(let r of sub){
let row=el(d,'div','','item');el(row,'strong','#'+r.id+' · '+r.name);el(row,'small',r.action+' · '+r.count+' video in catalogo · Prima in '+r.group);
let evidence=Object.entries(r.sample).map(([a,n])=>a+' ('+n+')').join(', ');
el(row,'small','YouTube osservato · '+(evidence||'Nessun caso nel campione'));if(r.video)el(row,'small','Argomenti video · '+r.video);if(r.channel)el(row,'small','Argomenti canale · '+r.channel);
el(row,'small','YouTube ipotizzato · '+r.hint);
let line=el(row,'div','','line'),s=el(line,'select'),note=el(line,'input','','wide');note.placeholder='Note o destinazione alternativa';note.setAttribute('aria-label','Note '+r.name);s.setAttribute('aria-label','Scelta '+r.name);
for(let opt of ['','Approva','Mantieni attuale','Modifica'])el(s,'option',opt||'Da decidere').value=opt;
controls.set(r.id,{s,note,row});s.onchange=update;note.oninput=()=>{if(note.value.trim()&&!s.value)s.value='Modifica';update()}
}}
for(let name of [...summary.groups.map(g=>g.name),'Formato','Esclusione permanente'])group($('tree'),name,rows.filter(r=>r.macro===name),0);
$('search').oninput=e=>{let q=e.target.value.trim().toLowerCase();for(let r of rows)controls.get(r.id).row.hidden=!(r.id+' '+r.name+' '+r.macro+' '+r.branch+' '+r.group).toLowerCase().includes(q);
for(let d of [...document.querySelectorAll('details')].reverse()){d.hidden=!d.querySelector('.item:not([hidden])');d.open=!!q&&!d.hidden}};
$('all').onclick=()=>approve(rows);update();
$('save').onclick=()=>{let choices=rows.map(r=>{let c=controls.get(r.id);return {id:r.id,voce:r.name,area:r.macro,categoria:r.branch,scelta:c.s.value||'Da decidere',note:c.note.value}});
let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({versione:summary.date,profilo:'video',scelte:choices},null,2)],{type:'application/json'}));a.download='scelte-tassonomia-video.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
</script></html>"""
(OUT / "tassonomia-video.html").write_text(
    html.replace(
        "__DATA__",
        json.dumps(dict(rows=rows, summary=summary), ensure_ascii=False).replace("<", "\\u003c"),
    ),
    encoding="utf-8",
)
print(summary["mixed"], summary["observed_parents"], summary["observed_leaves"])
