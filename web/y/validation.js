const $ = id => document.getElementById(id);
const primary = $("primary"), secondary = $("secondary"), unknown = $("unknown");
const session = 20;
let current, busy = false;

function controls() {
  primary.disabled = busy || unknown.checked;
  secondary.disabled = primary.disabled || !primary.value;
  unknown.disabled = busy;
  $("save").disabled = busy || (!unknown.checked && !primary.value);
  for (const option of secondary.options) option.disabled = !!option.value && option.value === primary.value;
  if (primary.value === secondary.value) secondary.value = "";
}

function showResults(data) {
  const box = $("results");
  const add = (parent, tag, value) => {
    const element = document.createElement(tag);
    element.textContent = value;
    parent.append(element);
    return element;
  };
  add(box, "h2", "Validazione completata");
  add(box, "p", "Video classificati dal primo modello sul gruppo iniziale · " + data.accepted + " su " + data.population);
  add(box, "p", "Confronto sulla categoria principale dei video accettati dal primo modello. " +
    data.insufficient + " con informazioni insufficienti. Per ogni versione sono esclusi anche i video senza previsione.");
  for (const result of data.results) {
    const section = add(box, "article", "");
    const rows = Object.entries(result.counts);
    const sum = index => rows.reduce((n, [, pair]) => n + pair[index], 0);
    const total = sum(1), hits = sum(0);
    const percent = total ? (hits / total).toLocaleString("it", {style:"percent", maximumFractionDigits:2}) : "Nessun confronto";
    add(section, "h2", result.model + " · " + percent);
    add(section, "p", hits + " corrispondenze su " + total + " · " + (total-hits) + " errori");
    const [same, common] = result.shared;
    add(section, "p", "Sui video classificati da entrambe le versioni · " + same + " corrispondenze su " + common);
    const table = add(section, "table", "");
    add(table, "caption", "Errori per categoria assegnata da te");
    for (const [name, [correct, n]] of rows.sort((a,b) => a[0].localeCompare(b[0], "it"))) {
      const row = table.insertRow();
      row.insertCell().textContent = name;
      row.insertCell().textContent = (n-correct) + " su " + n;
    }
  }
}

function render(data, saved) {
  current = data;
  const {done, total, video} = data;
  $("bar").max = total;
  $("bar").value = done;
  $("progress").textContent = done + " di " + total + " valutati";
  $("task").hidden = $("pause").hidden = true;
  if (!video) return showResults(data);
  if (saved && done % session === 0) {
    $("pause").hidden = false;
    return;
  }
  $("progress").textContent += " · Sessione " + (Math.floor(done/session)+1) + " di " + Math.ceil(total/session) +
    " · Video " + (done%session+1) + " di " + session;
  $("title").textContent = video.title;
  $("channel").textContent = video.channel + " · " + Math.floor(video.seconds/60) + " min";
  $("watch").href = "https://www.youtube.com/watch?v=" + encodeURIComponent(video.id);
  $("thumbnail").src = "/vi/" + encodeURIComponent(video.id) + "/hqdefault.jpg";
  $("more").open = false;
  $("more").hidden = !video.description;
  $("description").textContent = video.description;
  for (const select of [primary,secondary]) {
    select.replaceChildren(new Option(select === primary ? "Scegli una categoria" : "Nessuna", ""));
    for (const name of data.categories) select.add(new Option(name,name));
  }
  unknown.checked = false;
  $("task").hidden = false;
  controls();
  window.scrollTo(0,0);
}

async function request(body) {
  if (busy) return;
  busy = true;
  controls();
  $("status").textContent = body ? "Salvataggio…" : "Caricamento…";
  try {
    const response = await fetch("/api/p/server/validation", {
      cache:"no-store", method:body ? "POST" : "GET",
      headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    busy = false;
    $("status").textContent = "";
    render(data, !!body);
  } catch (error) {
    $("status").textContent = error.message || "Richiesta non riuscita.";
    $("retry").hidden = false;
    $("task").hidden = true;
  }
}

primary.onchange = unknown.onchange = controls;
$("answer").onsubmit = event => {
  event.preventDefault();
  request({revision:current.revision, id:current.video.id, ...(unknown.checked ?
    {insufficient:true} : {main:primary.value, secondary:secondary.value || null})});
};
$("resume").onclick = () => render(current, false);
$("retry").onclick = () => location.reload();
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
request();
