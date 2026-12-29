from pathlib import Path
import csv
import json
from collections import Counter

out = Path(__file__).resolve().parents[2] / "build"
data = json.loads((out / "leaf-audit.json").read_text(encoding="utf-8"))
rows = data["rows"]
samples = data["samples"]
groups = [
    (
        [78, 79],
        "Abbigliamento, accessori e tendenze",
        "Gli accessori completano un outfit. Alcuni esempi ricadono anche nella bellezza. Verifica prima di unirli.",
    ),
    (
        [93, 96],
        "Vita familiare e genitorialità",
        "Parenti e vita quotidiana condividono il contesto familiare. Restano separati educazione dei figli e rapporto di coppia. Molte confusioni riguardano la coppia e resterebbero anche dopo la fusione.",
    ),
    (
        [115, 113, 116],
        "Geografia, luoghi e curiosità",
        "Paesi e capitali e Luoghi estremi hanno pochi esempi. Mantieni i nomi come filtri di ricerca. Le prove sono insufficienti per stimare un vantaggio. Mappe e confini resta distinto.",
    ),
]
rules = {
    1: "Usa per confronti fra modelli, funzionalità e uso di chatbot. Se il tema dominante è l’impatto sociale, usa 5.",
    2: "Usa per il processo creativo assistito da IA. Se il fulcro è l’opera o la tecnica artistica, usa 91.",
    3: "Usa per modelli aperti o eseguiti localmente. Un server domestico generico appartiene a 12.",
    5: "Riserva a etica, rischi e conseguenze sociali dell’IA. Una dimostrazione di un chatbot va in 1.",
    7: "Usa per componenti e prestazioni del computer. Un accessorio generico va in 11.",
    9: "Usa per console e periferiche di gioco. Le notizie sui titoli vanno in 18.",
    11: "Riserva ai dispositivi che non appartengono a PC, smartphone o console.",
    12: "Dai priorità a installazione e gestione di software, server domestici e servizi locali. Le reti in sé vanno in 10.",
    13: "Usa quando il video mostra una partita di azione o avventura. Se l’obiettivo è valutare il gioco, usa 18.",
    16: "Riserva a costruzione, simulazione e mondi aperti centrati sulla libertà di gioco.",
    18: "Usa per recensioni, annunci e industria. Il genere di una partita resta il tema principale quando il video mostra come si gioca.",
    24: "Un solo esempio e nessun caso di verifica. Conserva la voce per i giochi strategici da tavolo e raccogli esempi di più autori.",
    26: "Usa per film e recensioni cinematografiche. Riserva 28 alle opere anime e manga.",
    28: "Usa per anime e manga anche quando l’opera è un lungometraggio. Mantieni 26 per il cinema generalista.",
    30: "Usa per asset, mercati e portafogli. Bilancio domestico, debiti e obiettivi di risparmio vanno in 33.",
    31: "Il tema centrale è l’impresa e il suo modello di attività. Per il titolo in Borsa usa 30.",
    33: "Usa per budget, debiti, gestione delle spese e obiettivi personali. Le analisi di strumenti finanziari vanno in 30.",
    36: "Riserva a fenomeni fisici e astronomici. Le dimostrazioni matematiche vanno in 38.",
    38: "Dai priorità al ragionamento matematico quando l’esempio fisico serve solo da illustrazione.",
    41: "Usa per un monologo comico dal vivo. Scene interpretate e parodie vanno in 42.",
    42: "Se ci sono personaggi e una scena recitata, usa questa voce. Una clip molto vista non diventa automaticamente un meme.",
    43: "Usa quando la dinamica fra partner o familiari è il fulcro della battuta. Altrimenti assegna 42.",
    44: "Usa per commento satirico su fatti o personaggi pubblici, anche se il video è virale.",
    45: "Rinomina in «Meme e remix». Richiedi una citazione, un modello riconoscibile o una rielaborazione. La popolarità da sola non basta.",
    51: "Se il video insegna una preparazione con ingredienti o passaggi riproducibili, usa questa voce.",
    52: "Usa per storia, tradizioni, degustazione e cultura alimentare. Le istruzioni per una ricetta vanno in 51.",
    61: "Distingui i contenuti sulle due ruote da quelli sulle automobili. Evita una fusione con 60.",
    65: "Usa per alimentazione, piani nutrizionali e diete. I consigli generici sullo stile di vita vanno in 67.",
    70: "Usa per istituti, percorsi e vita scolastica. Le lezioni di cultura generale vanno in 71.",
    71: "Riserva alla divulgazione senza disciplina più precisa. Evita di usarla come categoria predefinita.",
    75: "Usa per il fenomeno sociale raccontato. Se il tema è come viene raccontato dai media, usa 76.",
    76: "Riserva a giornalismo, qualità delle fonti e funzionamento dei media.",
    81: "Usa per animali da compagnia in contesto domestico. La cura veterinaria specifica resta in 84.",
    82: "Riserva ad animali in natura e comportamento della fauna selvatica. Tieni distinto da 81.",
    84: "Cinque esempi di addestramento. Conserva le cure veterinarie come interesse distinto dagli animali domestici.",
    91: "Conserva la tecnica artistica come criterio. Se il tema è lo strumento generativo, usa 2.",
    94: "Richiedi che il rapporto tra partner sia centrale. La gestione dei figli o della casa non basta.",
    97: "Usa per il gioco o le carte Pokémon. Per prezzi e valutazioni usa 99, per rarità e collezioni 100.",
    99: "Dai priorità al mercato e al prezzo anche se il video nomina un gioco specifico.",
    100: "Usa per rarità, set e collezioni. La stima economica di una carta va in 99.",
    109: "Usa per guide a una destinazione, itinerari e luoghi da visitare.",
    110: "Usa per racconti di viaggio in prima persona. Prenotazioni, costi e logistica vanno in 111.",
    111: "Mantieni i consigli pratici separati dai diari di viaggio. Raccogli esempi su budget, biglietti e documenti.",
    114: "Usa per cartografia e frontiere. Conserva il tema anche se la geografia generale è più frequente.",
    117: "Conserva il filtro permanente su musica e concerti. Nessun punto di interesse deve derivarne.",
    118: "Conserva podcast e intervista come formato. Prima di assegnare un interesse identifica il tema trattato.",
    119: "Conserva teatro e musical. Verifica manualmente il confine con i concerti prima di estendere il filtro.",
    120: "Conserva danza e performance. Evita che la sola presenza di una colonna sonora faccia scattare il filtro musicale.",
}
pairs = {}
for part, s in samples.items():
    for mode, t in s["pairs"].items():
        pairs[part, mode] = {(x, y): n for x, y, n, _ in t}


def count(part, x, y, mode="siblings"):
    return pairs[part, mode].get((str(x), str(y)), 0)


for k, r in rows.items():
    i = int(k)
    r.update(
        id=i,
        action="Mantieni",
        target=r["label"],
        unit=k,
        reason="Mantieni l’interesse separato. Gli scambi osservati non giustificano una fusione automatica.",
    )
    if i in (117, 118):
        r["action"] = "Filtro" if i == 117 else "Formato"
    elif i in rules:
        r["action"] = "Chiarisci"
    if i in rules:
        r["reason"] = rules[i]
    if r["train"] < 20:
        r["action"] = "Più esempi"
        if i not in rules:
            r["reason"] = (
                "Meno di 20 esempi di addestramento. Conserva il tema e cerca video di canali diversi prima di cambiare i confini."
            )
    if i == 45:
        r["target"] = "Meme e remix"
    for members, target, reason in groups:
        if i in members:
            r.update(
                action="Fusione da valutare",
                unit="g" + str(members[0]),
                target=target,
                reason=reason,
            )
    r["test"] = sum(r[s]["n"] for s in ["prior", "fresh"])
    r["incoming"] = sum(n for (x, y), n in pairs["cal", "siblings"].items() if y == k)
    r["conf"] = {}
    for mode in ("siblings", "direct"):
        dest = {y for part in samples for x, y in pairs[part, mode] if x == k}
        r["conf"][mode] = sorted(
            [[y, *[count(part, k, y, mode) for part in samples]] for y in dest],
            key=lambda t: (-t[1], -sum(t[2:]), int(t[0])),
        )
analysis = dict(
    train=data["train"],
    leaves=len(rows),
    actions=Counter(r["action"] for r in rows.values()),
    below20=sum(r["train"] < 20 for r in rows.values()),
    below10=sum(r["train"] < 10 for r in rows.values()),
    no_test=[k for k, r in rows.items() if not r["test"]],
    no_data=[k for k, r in rows.items() if not r["test"] and not r["cal"]["n"]],
    groups=[],
    samples={},
    top=[],
)
for members, target, reason in groups:
    analysis["groups"].append(
        dict(
            ids=members,
            label=target,
            train=sum(rows[str(k)]["train"] for k in members),
            within={
                part: sum(count(part, i, j) for i in members for j in members if i != j)
                for part in samples
            },
        )
    )
for part, s in samples.items():
    analysis["samples"][part] = dict(
        n=s["n"],
        **{m: sum(r[part][m] for r in rows.values()) for m in ("direct", "siblings", "outside")},
    )
for mode in ("siblings", "direct"):
    keyset = {tuple(sorted((int(x), int(y)))) for x, y in pairs["cal", mode]}
    for a, b in sorted(
        keyset,
        key=lambda t: (-count("cal", *t, mode) - count("cal", *t[::-1], mode), t),
    )[:12]:
        analysis["top"].append(
            dict(
                mode=mode,
                a=rows[str(a)]["label"],
                b=rows[str(b)]["label"],
                **{s: [count(s, a, b, mode), count(s, b, a, mode)] for s in samples},
            )
        )
assert len(rows) == 119 and "88" not in rows and len(set(r["unit"] for r in rows.values())) == 115
assert sum(r["train"] for r in rows.values()) == data["train"] > 0
(out / "leaf-review-summary.json").write_text(
    json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf8"
)
with (out / "revisione-119.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(
        [
            "ID",
            "Categoria",
            "Voce",
            "Addestramento",
            "Canali noti",
            "Diagnosi",
            "Concordi nel ramo",
            "Verifica 1000",
            "Concordi nel ramo",
            "Verifica 816",
            "Concordi nel ramo",
            "Proposta",
            "Destinazione",
            "Motivo",
            "Scambi in uscita nel ramo (ID e frequenze su diagnosi / 1000 / 816)",
            "Decisione",
            "Note",
        ]
    )
    for k, r in rows.items():
        w.writerow(
            [
                k,
                r["group"],
                r["label"],
                r["train"],
                r["channels"],
                *[r[s][x] for s in samples for x in ("n", "siblings")],
                r["action"],
                r["target"],
                r["reason"],
                " | ".join(f"#{y} {a}/{b}/{c}" for y, a, b, c in r["conf"]["siblings"]),
                "",
                "",
            ]
        )
print(analysis["actions"], analysis["groups"])
html = r"""<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Baldeddu TV · Revisione delle 119 sottocategorie</title>
<style>
*{box-sizing:border-box}body{max-width:1120px;margin:auto;padding:20px;background:#eff3f8;color:#142841;font:16px/1.5 system-ui}header,section,details{padding:clamp(14px,2.4vw,27px);border-radius:16px;background:white;margin:14px 0}header{background:#102944;color:white}header small{color:#8cead8;letter-spacing:.1em}h1{font-size:clamp(28px,4.6vw,48px);line-height:1.12;letter-spacing:-.04em;margin:15px 0}h2{font-size:22px;margin:6px 0 12px}h3{font-size:17px;margin:8px 0}p{margin:8px 0}small,.hint{color:#485f79;font-size:14px}small{display:block}.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:18px}.grid div{background:#203e5c;padding:12px;border-radius:10px}.grid b{display:block;font-size:26px;color:#90efdb}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{padding:9px;text-align:right;border-bottom:1px solid #dfe6ee;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#eef3fa}select,button,input{font:inherit;max-width:100%;border-radius:9px;padding:9px;background:white;color:#163453;border:1px solid #aebed0}button,summary{cursor:pointer}button{background:#154c94;color:white;border:0}button:hover{background:#133d75}summary{font-weight:bold}article{padding:14px 0;border-top:1px solid #d4dfeb;margin:8px 0}article details{padding:10px;background:#eef3fa;font-size:14px}.chip{background:#dcf4ee;padding:4px 8px;border-radius:6px;color:#0b5b51;font-size:14px}input{flex:1;min-width:132px}.warning{background:#fff0d9;color:#7a4306}#tools{background:#e2ecfc}a{color:#165798}#groups>details>summary{font-size:18px}#groups small{margin:5px 0}article .row{margin:8px 0}button:focus-visible,summary:focus-visible{outline:3px solid #179586} @media(max-width:600px){body{padding:8px}article details{padding:6px}th,td{font-size:13px}}
</style><header><small>BALDEDDU TV · 15 DICEMBRE 2026 · VIDEO ORDINARI</small><h1>Quali interessi conviene distinguere?</h1><p>Prima chiarirei i confini tra generi, formati e temi. Lascerei separate le tre fusioni in esame finché non avremo altri esempi.</p><div class="grid"><div><b>119</b>Voci addestrate</div><div><b>__TRAIN__</b>Video di addestramento</div><div><b>__LT20__</b>Voci sotto 20 esempi</div><div><b>__LT10__</b>Voci sotto 10 esempi</div></div></header>
<section><h2>Da dove partire</h2>
<p><strong>Restringere “Meme e video virali”.</strong> In diagnosi il modello vi assegna 46 degli 80 sketch e 45 dei 68 casi di comicità familiare. Propongo “Meme e remix” e di considerare la viralità una caratteristica separata.</p>
<p><strong>Distinguere gioco e recensione.</strong> In diagnosi, 28 video di azione e avventura finiscono in industria, notizie e recensioni. Nel verso opposto sono 13. Il criterio proposto è l’intento principale del video.</p>
<p><strong>Raccogliere esempi mirati.</strong> Strategia e wargame e Paesi e capitali richiedono altri esempi. Strategia e wargame e Luoghi estremi e record non hanno casi osservabili fuori dall’addestramento nei tre gruppi analizzati.</p>
<details><summary>Come leggere i numeri e i limiti</summary>
<p>Confronto la prima scelta del modello con le etichette DeepSeek congelate, senza soglia. Anche quando il modello normalmente si asterrebbe deve scegliere. I conteggi misurano disaccordi fra classificatori e non errori verificati da una persona.</p>
<p>La diagnosi usa 2.783 casi di calibrazione. I due gruppi di verifica già esaminati restano distinti. Il primo copre 21 categorie, il secondo soltanto 6. Le 119 voci appartengono a 25 categorie. La voce 88, Piattaforme e mercato del gioco, resta nel catalogo ma non ha esempi di addestramento. È fuori dalle 119 decisioni.</p>
<div id="totals" class="scroll"></div><p>“Nel ramo” fornisce al modello la categoria DeepSeek corretta per isolare gli scambi tra sottocategorie. È una simulazione diagnostica. In produzione quel ramo andrebbe prima individuato. “Diretta” lascia scegliere tra tutte le 119 voci. Le soglie 10 e 20 servono a ordinare la revisione, senza garantire affidabilità. I conteggi di canali usano soltanto ID disponibili.</p></details>
</section>
<section><h2>Scambi più frequenti</h2><p>Le coppie sono ordinate per numero di scambi in diagnosi. Ogni cella indica prima A → B, poi B → A. La frequenza dipende anche dalla dimensione delle classi.</p><select id="mode" aria-label="Tipo di confronto"><option value="siblings">Nel ramo corretto</option><option value="direct">Diretta su tutte le voci</option></select><div class="scroll" id="pairs"></div></section>
<section id="merges"><h2>Tre fusioni facoltative</h2>
<p>Riunire tutti e tre i gruppi ridurrebbe 119 voci a 115, comprese l’esclusione musicale e la voce da usare come formato. Resterebbero 113 interessi. Per ora suggerisco di mantenere le distinzioni e raccogliere altri esempi.</p>
<small>Gli scambi interni riclassificati diventerebbero coincidenze per definizione. Non sono un guadagno misurato dopo riaddestramento. Ogni scelta di gruppo vale per tutti gli ID collegati, senza cancellare lo storico.</small></section>
<section id="tools"><h2>Rivedi le 119 voci</h2>
<p>53 voci da mantenere, 37 da precisare, 20 per cui cercare esempi, 7 collegate alle fusioni, un filtro e un formato. Altre 4 voci sotto i 20 esempi compaiono fra le fusioni.</p>
<div class="row"><input type="search" id="q" placeholder="Nome, categoria o ID" aria-label="Cerca"><select id="filter" aria-label="Filtro"><option value="">Tutte le voci</option><option>Sotto 20 esempi</option><option>Sotto 10 esempi</option><option>Senza verifica</option><option>Da decidere</option></select></div>
<p class="row"><button id="bulk">Approva proposte visibili senza fusioni</button><button id="export">Esporta decisioni JSON</button><a href="#merges">Vai alle fusioni</a></p>
<strong id="progress"></strong><p class="hint">Il pulsante collettivo agisce sulle proposte ancora da decidere che corrispondono ai filtri, incluse le sezioni chiuse. Esporta prima di chiudere. Il documento funziona offline e non aggiorna l’account.</p></section><main id="groups"></main>
<script>
const {rows,analysis}=__PAYLOAD__, $=id=>document.getElementById(id),list=Object.values(rows), all=new Map(), units=new Map()
function el(p,t,s='',c=''){let e=document.createElement(t);e.textContent=s;e.className=c;p.append(e);return e}
function table(p,headers,lines){p.replaceChildren();let t=el(p,'table'),tr=el(t,'tr');headers.forEach(h=>el(tr,'th',h));for(let line of lines){let r=el(t,'tr');line.forEach(x=>el(r,'td',x))}}
const sets=['cal','prior','fresh'],head=['Diagnosi','Verifica 1.000','Verifica 816']
table($('totals'),['Campione','Video','Concordi diretta','Ramo errato','Concordi nel ramo'],sets.map((s,i)=>{let r=analysis.samples[s];return [head[i],r.n,r.direct,r.outside,r.siblings]}))
function showPairs(){table($('pairs'),['A','B',...head],analysis.top.filter(x=>x.mode===$('mode').value).map(x=>[x.a,x.b,...sets.map(s=>x[s].join(' / '))]))}
$('mode').onchange=showPairs;showPairs()
function decision(parent,key,merge=false){
let line=el(parent,'div','','row'),s=el(line,'select'),note=el(line,'input')
s.setAttribute('aria-label','Scelta '+key);note.placeholder='Note o nome alternativo';note.setAttribute('aria-label','Nota '+key)
for(let opt of ['',merge?'Approva fusione':'Approva proposta',merge?'Tieni separate':'Mantieni attuale','Modifica'])el(s,'option',opt||'Da decidere').value=opt
units.set(key,{s,note});s.onchange=refresh;note.oninput=()=>{if(!s.value&&note.value.trim())s.value='Modifica';progress()}
}
for(let g of analysis.groups){
let a=el($('merges'),'article');a.id='g'+g.ids[0];el(a,'h3',g.label)
el(a,'p',g.ids.map(k=>'#'+k+' '+rows[k].label+' ('+rows[k].train+')').join(' + '))
el(a,'p',rows[g.ids[0]].reason);el(a,'small','Esempi combinati · '+g.train+'    /    Scambi interni · '+sets.map((s,i)=>head[i]+' '+g.within[s]).join(' · '));decision(a,a.id,true)
}
for(let action in analysis.actions)el($('filter'),'option',action)
for(let g of new Set(list.map(r=>r.group))){
let box=el($('groups'),'details');let h=el(box,'summary',g);el(h,'small')
let btn=el(box,'button','Approva voci visibili senza fusioni');btn.onclick=()=>approve(g)
for(let r of list.filter(x=>x.group===g)){
let a=el(box,'article');all.set(r.id,a)
el(a,'h3','#'+r.id+' · '+r.label)
let line=el(a,'div','','row');el(line,'span',r.action,'chip');el(line,'span',r.train+' esempi','chip'+(r.train<20?' warning':''));el(line,'span',r.channels+' canali su '+r.known+' video identificati','chip')
if(!r.test)el(line,'span','Senza casi nei due test','chip warning')
if(r.label!==r.target)el(a,'strong','Proposta · '+r.target)
el(a,'p',r.reason)
let detail=el(a,'details');el(detail,'summary','Concordanze nel ramo · '+sets.map(s=>r[s].n?r[s].siblings+'/'+r[s].n:'—').join(' · '))
let b=el(detail,'div','','scroll')
table(b,['Campione','Video','Diretta','Ramo errato','Nel ramo'],sets.map((s,i)=>[head[i],r[s].n,r[s].direct,r[s].outside,r[s].siblings]))
el(detail,'p','Altre voci assegnate qui in diagnosi, nel ramo corretto · '+r.incoming)
for(let m of ['siblings','direct']){el(detail,'strong',m==='siblings'?'Scambi in uscita nel ramo':'Scambi in uscita con scelta diretta');let entries=r.conf[m];if(!entries.length)el(detail,'p','Nessuno scambio osservato');else table(el(detail,'div','','scroll'),['Scelta del modello',...head],entries.map(([id,...counts])=>['#'+id+' '+rows[id].label,...counts]))}
if(r.unit.startsWith('g')){let link=el(a,'a','Decidi per il gruppo');link.href='#'+r.unit}else decision(a,r.unit)
}}
function progress(){let n=list.filter(r=>units.get(r.unit).s.value).length;$('progress').textContent=n+' di 119 voci esaminate · '+(119-n)+' da decidere'}
function refresh(){
let f=$('filter').value,q=$('q').value.trim().toLowerCase()
for(let r of list){
let match=!f||f===r.action||(f==='Sotto 20 esempi'&&r.train<20)||(f==='Sotto 10 esempi'&&r.train<10)||(f==='Senza verifica'&&!r.test)||(f==='Da decidere'&&!units.get(r.unit).s.value)
let ok=/^#?\d+$/.test(q)?String(r.id)===q.replace('#',''):[r.label,r.group,r.target].join(' ').toLowerCase().includes(q)
all.get(r.id).hidden=!(match&&ok)}
for(let b of $('groups').children){let n=b.querySelectorAll('article:not([hidden])').length;b.hidden=!n;b.querySelector('summary small').textContent=n+' voci visibili';if(q||f)b.open=!!n}
progress()}
function approve(group){for(let r of list){let u=units.get(r.unit);if(!all.get(r.id).hidden&&(!group||group===r.group)&&!r.unit.startsWith('g')&&!u.s.value&&!u.note.value.trim())u.s.value='Approva proposta'}refresh()}
$('bulk').onclick=()=>approve();$('q').oninput=refresh;$('filter').onchange=refresh;refresh()
$('export').onclick=()=>{let scelte=list.map(r=>{let u=units.get(r.unit);return {id:r.id,voce:r.label,azione:r.action,destinazioneProposta:r.target,gruppo:r.unit,decisione:u.s.value||'Da decidere',note:u.note.value}})
let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({versione:'2026-12-15-revisione-119',profilo:'video',scelte},null,2)],{type:'application/json'}));a.download='decisioni-119-video.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
</script></html>"""
(out / "revisione-119.html").write_text(
    html.replace("__TRAIN__", str(int(data["train"])))
    .replace("__LT20__", str(sum(r["train"] < 20 for r in rows.values())))
    .replace("__LT10__", str(sum(r["train"] < 10 for r in rows.values())))
    .replace(
        "__PAYLOAD__",
        json.dumps(dict(rows=rows, analysis=analysis), ensure_ascii=False).replace("<", "\\u003c"),
    ),
    encoding="utf-8",
)
