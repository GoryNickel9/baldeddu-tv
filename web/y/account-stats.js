import { recommendationSummary } from "./recommendation-report.js";
import { ACCOUNT, api, esc, icon, incognito, modeReady } from "./util.js";
import { LANG, LOCALE } from "./i18n.js";
import { flushStats, setStatsConsent, statsDevice } from "./stats-events.js";

const l = (it, en) => LANG === "it" ? it : en;
const tabs = [l("Panoramica", "Overview"), l("Abitudini", "Habits"), l("Canali", "Channels"),
  l("Algoritmo", "Recommendations"), l("Funzionalità", "Features")];
const periods = { today: l("Oggi", "Today"), "7d": l("7 giorni", "7 days"), "30d": l("30 giorni", "30 days"),
  "12m": l("12 mesi", "12 months"), all: l("Sempre", "All time") };
const endpoint = "/api/p/yt/stats";
const number = n => Number(n || 0).toLocaleString(LOCALE);
const percent = (part, total) => total ? number(Math.round(1000 * (part || 0) / total) / 10) + "%" : "—";

function duration(seconds) {
  const s = Math.round(seconds || 0), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  if (h) return number(h) + " h " + m + " min";
  return (m ? m + " min " : "") + (s % 60) + " s";
}

function note(text) { return '<p class="stat-note">' + esc(text) + '</p>'; }
function row(label, value, hint = "") {
  return '<div class="stat-row"><span>' + esc(label) + (hint ? '<small>' + esc(hint) + '</small>' : "")
    + '</span><b>' + esc(value) + '</b></div>';
}
function bars(values, labels) {
  const max = Math.max(1, ...values);
  return values.map((value, i) => '<div class="stat-bar"><span>' + esc(labels[i])
    + '</span><meter min="0" max="' + max + '" value="' + Number(value) + '"></meter><b>'
    + (value === null ? "—" : duration(value)) + '</b></div>').join("");
}

function recommendations(records) {
  if (!Array.isArray(records)) return "";
  const { rows, shown, opened, repeats, unknown, seconds } = recommendationSummary(records);
  const title = '<h4>' + l("Consigli in Home · misurazione uniforme", "Home recommendations · unified measurement") + '</h4>';
  if (!shown) return title + note(l("Nessuna apparizione valida per questa selezione.", "No qualifying impressions for this selection."));
  const labels = {
    all:l("Tutti","All"), recent:l("Caricati di recente","Recently uploaded"), new:l("Nuovi per te","New to you"),
    group:l("Gruppi","Groups"), discover:l("Scopri","Discover"), shorts:"Shorts", web:"Web", android:"Android",
    desktop:"Desktop", live:"Live", video:"Video", subscriptions:l("Iscrizioni","Subscriptions"),
    interests:l("Interessi","Interests"), related:l("Correlati","Related"), discovery:l("Canali affini","Similar channels"),
    explore:l("Esplorazione","Exploration"), trending:l("Tendenze","Trending"), continue:l("Riprendi","Resume"),
    unknown:l("Sconosciuta","Unknown")
  };
  const labelsFor = (...keys) => keys.map(k => esc(Object.hasOwn(labels,k) ? labels[k] : k)).join(" · ");
  const headings = [l("Scheda e fonte","Tab and source"), l("Apparizioni","Impressions"), l("Ripetizioni","Repeats"),
    l("Aperture","Opens"), l("Visione","Watch time"), l("Posizione media","Mean position")];
  return title + note(l("Almeno metà scheda visibile per un secondo. La prima apparizione per account, video e scheda apre una finestra di 20 minuti.",
    "At least half the card visible for one second. The first impression per account, video and tab starts a 20-minute window."))
    + row(l("Apparizioni valide","Qualifying impressions"),number(shown))
    + row(l("Ripetizioni entro 48 ore","Repeats within 48 hours"),percent(repeats,shown),number(repeats))
    + row(l("Aperture","Opens"),percent(opened,shown),number(opened))
    + row(l("Tempo di visione attribuito","Attributed watch time"),duration(seconds))
    + row(l("Fonte sconosciuta","Unknown source"),percent(unknown,shown),number(unknown))
    + '<details><summary>' + l("Dettaglio per scheda, piattaforma e fonte","Breakdown by tab, platform and source") + '</summary>'
    + '<div class="stat-scroll" tabindex="0"><table><thead><tr>' + headings.map(h => '<th scope="col">'+h+'</th>').join("")
    + '</tr></thead><tbody>' + rows.map(r => '<tr><th scope="row">' + labelsFor(r.surface,r.source)
      + '<small>' + labelsFor(r.platform,r.format,r.algorithm) + '</small></th>'
      + [number(r.shown),number(r.repeat),number(r.opened),duration(r.seconds),number(Math.round(10*r.positionSum/r.shown)/10)]
        .map(v => '<td>'+v+'</td>').join("") + '</tr>').join("") + '</tbody></table></div></details>';
}

export function accountStatsReport(data, tab) {
  const t = data.totals, p = data.previous, recent = data.recent;
  const days = Math.max(1, data.days);
  const before = (key, fmt = number) => p && l("Periodo precedente · ", "Previous period · ") + fmt(p[key]);
  switch (tab) {
    case 0:
      return row(l("Tempo di visione e ascolto", "Watch and listening time"), duration(t.seconds), before("seconds", duration))
        + row(l("Media giornaliera", "Daily average"), duration(t.seconds / days))
        + row(l("Riproduzioni", "Plays"), number(t.views), before("views"))
        + row("Video", duration(t.video)) + row("Shorts", duration(t.shorts));
    case 1: {
      const blocks = Array.from({ length: 6 }, (_, i) =>
        data.hours.slice(4 * i, 4 * i + 4).reduce((a, b) => a + b, 0) / days);
      const counts = data.weekdayCounts;
      const weekdays = counts ? data.weekdays.map((seconds, i) => counts[i] ? seconds / counts[i] : null) : data.weekdays;
      const weekdayTitle = counts ? l("Media per giorno della settimana", "Average by day of the week")
        : l("Totale per giorno della settimana", "Total by day of the week");
      return row(l("Sessioni", "Sessions"), number(t.sessions), l("Una nuova sessione inizia dopo 30 minuti di pausa.", "After 30 minutes idle a new session starts."))
        + row(l("Durata media", "Average length"), t.sessions ? duration(t.seconds / t.sessions) : "—")
        + row(l("Riproduzioni completate", "Completed plays"), number(t.finished), l("Raggiunto almeno l’80%.", "Reached at least 80%."))
        + row(l("Shorts saltati prima del 20%", "Shorts skipped before 20%"), number(t.skipped))
        + '<h4>' + l("Media giornaliera per fascia oraria", "Daily average by time of day") + '</h4>'
        + bars(blocks, ["00–04", "04–08", "08–12", "12–16", "16–20", "20–24"])
        + '<h4>' + weekdayTitle + '</h4>' + bars(weekdays, l("Lun Mar Mer Gio Ven Sab Dom", "Mon Tue Wed Thu Fri Sat Sun").split(" "));
    }
    case 2:
      return row(l("Canali guardati", "Channels watched"), number(t.channels))
        + row(l("Nuovi canali", "New channels"), number(t.newChannels), l("Prima registrazione nel periodo.", "First recorded during this period."))
        + row(l("Canali a cui sei iscritto", "Current subscriptions"), duration(t.subscribedSeconds))
        + row(l("Altri canali", "Other channels"), duration(t.otherSeconds))
        + '<h4>' + l("Più guardati · solo video", "Most watched · videos only") + '</h4>'
        + (data.channels.length ? "" : note(l("Nessuna visione video distinta per canale nel periodo.", "No video-only channel data for this period.")))
        + data.channels.map(c => row(c.name, duration(c.seconds), number(c.views) + l(" riproduzioni", " plays")
          + (c.subscribed ? l(" · Iscritto", " · Subscribed") : ""))).join("");
    case 3:
      return recommendations(data.recommendations)
        + (data.recommendations ? '<h4>' + l("Totali incluse le versioni precedenti","Totals including earlier versions") + '</h4>' : "")
        + row(l("Consigli aperti in Home", "Home open rate"), percent(t.opened, t.shown),
        number(t.opened) + l(" su ", " of ") + number(t.shown))
        + row(l("Consigli senza apertura", "Unopened recommendations"), number(t.ignored), l("Stima basata sulla differenza tra apparizioni e aperture.", "Estimated as impressions minus opens."))
        + row(l("Ripetizioni", "Repeats"), number(t.repeat))
        + '<h4>' + l("Origine dei consigli", "Recommendation sources") + '</h4>'
        + row(l("Iscrizioni", "Subscriptions"), number(t.subscriptions)) + row(l("Correlati", "Related"), number(t.related))
        + row(l("Interessi", "Interests"), number(t.interests)) + row(l("Scoperta", "Discovery"), number(t.discovery))
        + row(l("Esplorazione", "Exploration"), number(t.explore))
        + note(l("La fonte compare solo quando è nota.", "Only known sources are included."))
        + (recent ? '<details><summary>' + l("Personalizzazione · ultime 48 ore", "Personalization · last 48 hours") + '</summary>'
          + row(l("Canali diversi", "Distinct channels"), number(recent.channels))
          + row(l("Consigli mostrati", "Impressions"), number(recent.shown))
          + row(l("Probabile italiano in Home", "Likely Italian on Home"), percent(recent.italian, recent.shown))
          + row(l("Aperture", "Opens"), percent(recent.opened, recent.shown))
          + row(l("Ripetizioni", "Repeats"), percent(recent.repeat, recent.shown))
          + row(l("Video avviati", "Videos started"), number(recent.longViews))
          + row(l("Quota media vista", "Mean watched"), percent(recent.longPercent, 100 * recent.longViews))
          + row(l("Video completati", "Videos completed"), percent(recent.longComplete, recent.longViews))
          + row(l("Shorts avviati", "Shorts started"), number(recent.shortViews))
          + row(l("Shorts completati", "Shorts completed"), percent(recent.shortComplete, recent.shortViews))
          + row(l("Shorts saltati", "Shorts skipped"), percent(recent.swipes, recent.shortViews)) + row(l("Ripetizioni Shorts", "Shorts loops"), number(recent.loops))
          + '</details>' : "");
    case 4:
      return row(l("Tempo saltato con SponsorBlock", "Time skipped with SponsorBlock"), duration(t.sponsor))
        + row(l("Titoli sostituiti da DeArrow", "DeArrow titles replaced"), number(t.titles))
        + row(l("Miniature DeArrow mostrate", "DeArrow thumbnails shown"), number(t.images))
        + row(l("Miniature caricate con successo", "Thumbnail success rate"), percent(t.images, t.attempts),
          number(t.images) + l(" su ", " of ") + number(t.attempts));
  }
}

export function mountAccountStats(root, cleanup) {
  if (!root) return;
  const card = root.closest("[data-sx]"), control = root.closest(".sx").querySelector("[data-stats-control]");
  const controller = new AbortController(), { signal } = controller;
  let request = 0, tab = 0, period = "7d", device = "", data;
  function showDevices(result) {
    const select = root.querySelector("[data-stat-device]");
    const options = [new Option(l("Tutti i dispositivi", "All devices"), "")];
    const current = statsDevice(ACCOUNT, result.enabled);
    const selected = result.devices?.find(item => item.id === device);
    const here = result.devices?.find(item => item.id === current);
    if (current) options.push(new Option((here ? here.name + " · " : "") + l("Questo dispositivo", "This device"), current));
    for (const item of result.devices || []) {
      if (item.id !== current && /^[a-f0-9]{32}$/.test(item.id))
        options.push(new Option(item.name, item.id));
    }
    select.replaceChildren(...options);
    select.value = device;
    select.disabled = options.length === 1;
    select.onchange = () => { device = select.value; void load(); };
    const area = root.querySelector("[data-stat-edit]");
    area.replaceChildren();
    if (!selected || !device) return;
    const rename = document.createElement("button");
    rename.type = "button";
    rename.className = "pill ghost";
    rename.textContent = l("Rinomina dispositivo", "Rename device");
    area.append(rename);
    rename.onclick = () => {
      const form = document.createElement("form");
      form.innerHTML = '<label><b>' + l("Nome nelle statistiche", "Name in statistics")
        + '</b><input class="sx-in" maxlength="48" autocomplete="off"></label>'
        + '<button class="pill" type="submit">' + l("Salva", "Save") + '</button>'
        + '<button class="pill ghost" type="button">' + l("Annulla", "Cancel") + '</button>'
        + '<small>' + l("Lascia vuoto per ripristinare il nome automatico.", "Leave blank to restore the automatic name.") + '</small>';
      const input = form.querySelector("input");
      input.value = selected.name;
      form.querySelector('[type=button]').onclick = () => { area.replaceChildren(rename); rename.focus(); };
      form.onsubmit = async e => {
        e.preventDefault();
        if (signal.aborted || incognito.on || data !== result || device !== selected.id || result.account !== ACCOUNT) return;
        const id = request;
        for (const el of form.elements) el.disabled = true;
        try {
          const saved = await api(endpoint, { method: "POST", quiet: true, signal,
            body: {account: ACCOUNT, device: selected.id, alias: input.value.trim()} });
          if (saved.account !== ACCOUNT || !saved.ok) throw new Error();
          if (!signal.aborted && id === request && !incognito.on) await load();
        } catch {
          if (signal.aborted || id !== request) return;
          for (const el of form.elements) el.disabled = false;
          form.querySelector("small").textContent = l("Nome non salvato. Riprova.", "Could not save name. Try again.");
          input.focus();
        }
      };
      area.replaceChildren(form);
      input.select();
    };
  }
  function show() {
    const body = root.querySelector("[data-stat-report]");
    if (!body || !data) return;
    body.innerHTML = (data.enabled ? "" : note(l("Raccolta sospesa. Puoi riattivarla in I tuoi dati → Privacy.", "Collection paused. Resume it in Your data → Privacy.")))
      + (data.since ? "" : note(l("Nessuna attività registrata per questa selezione.", "No recorded activity for this selection.")))
      + accountStatsReport(data, tab);
  }
  function failed(node) {
    node.innerHTML = note(l("Statistiche non disponibili.", "Statistics unavailable."))
      + '<button class="pill ghost">' + l("Riprova", "Retry") + '</button>';
    node.querySelector("button").onclick = load;
  }
  function privacy(enabled) {
    control.innerHTML = '<label class="sx-row"><span class="sx-tx"><b>' + l("Raccogli statistiche dell’account", "Collect account statistics")
      + '</b><small>' + l("Vale su tutti i dispositivi. Se sospendi la raccolta, puoi ancora consultare lo storico.",
        "Applies to all devices. Past statistics remain available when paused.") + '</small></span><input type="checkbox" class="sw" data-stats-toggle></label>';
    const input = control.querySelector("input");
    input.checked = enabled;
    input.onchange = async () => {
      input.disabled = true;
      ++request;
      if (!input.checked) setStatsConsent(ACCOUNT, false);
      try {
        const response = await api(endpoint, { method: "POST", quiet: true, body: { account: ACCOUNT, enabled: input.checked } });
        if (response.account !== ACCOUNT || response.enabled !== input.checked) throw new Error();
        setStatsConsent(ACCOUNT, response.enabled, response);
        if (!signal.aborted && !incognito.on) {
          input.disabled = false;
          if (!card.hidden) void load();
        }
      } catch {
        if (!signal.aborted && !incognito.on) failed(control);
      }
    };
  }
  async function load() {
    const id = ++request;
    await modeReady;
    if (signal.aborted || id !== request) return;
    data = null;
    root.querySelector("[data-stat-edit]")?.replaceChildren();
    if (!ACCOUNT || incognito.on) {
      device = "";
      control.replaceChildren();
      root.innerHTML = note(incognito.on ? l("Statistiche sospese in incognito.", "Statistics paused in incognito mode.")
        : l("Accedi per consultare le statistiche dell’account.", "Sign in to view account statistics."));
      return;
    }
    const reportVisible = !card.hidden;
    if (reportVisible && !root.querySelector("[data-stat-report]")) {
      root.innerHTML = '<div class="sx-subnav">' + tabs.map((text, i) =>
        '<button aria-pressed="' + (i === tab) + '">' + text + '</button>').join("") + '</div>'
        + '<label class="sx-row"><b>' + l("Periodo", "Period") + '</b><span class="sx-sel"><select data-stat-period>'
        + Object.entries(periods).map(([key, text]) => '<option value="' + key + '">' + text + '</option>').join("")
        + '</select>' + icon("down", "sm") + '</span></label>'
        + '<label class="sx-row"><b>' + l("Dispositivo", "Device") + '</b><span class="sx-sel">'
        + '<select data-stat-device disabled></select>' + icon("down", "sm") + '</span></label>'
        + '<div data-stat-edit></div>'
        + '<div data-stat-report aria-live="polite"></div>';
      const buttons = root.querySelectorAll(".sx-subnav button");
      buttons.forEach((button, i) => button.onclick = () => {
        tab = i;
        buttons.forEach((b, j) => b.setAttribute("aria-pressed", String(j === tab)));
        show();
      });
      const select = root.querySelector("select");
      select.value = period;
      select.onchange = () => { period = select.value; void load(); };
    }
    const target = reportVisible ? root.querySelector("[data-stat-report]") : control;
    if (reportVisible) target.innerHTML = note(l("Caricamento…", "Loading…"));
    try {
      if (reportVisible) await flushStats();
      if (signal.aborted || id !== request) return;
      const scope = device ? "&device=" + encodeURIComponent(device) : "";
      const result = await api(endpoint + (reportVisible ? "?period=" + period + scope : "?control=1"), { quiet: true, signal });
      if (signal.aborted || id !== request) return;
      if (result?.account !== ACCOUNT || typeof result.enabled !== "boolean" || (reportVisible && result.period !== period)) throw new Error();
      setStatsConsent(ACCOUNT, result.enabled, result);
      privacy(result.enabled);
      if (reportVisible) {
        if ((result.device || "") !== device) throw new Error();
        data = result;
        showDevices(result);
        show();
      }
    } catch {
      if (!signal.aborted && id === request) failed(target);
    }
  }
  const observer = new MutationObserver(() => { if (!card.hidden) void load(); });
  observer.observe(card, { attributes: true, attributeFilter: ["hidden"] });
  addEventListener("incognito-change", load, { signal });
  cleanup.push(() => { controller.abort(); observer.disconnect(); });
  void load();
}
