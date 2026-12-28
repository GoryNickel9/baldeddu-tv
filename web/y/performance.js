// Mounted only after the server authorizes a fresh report. No persistent browser storage.
import { diagnosticLabel } from "./playback-metrics.js";
const blue = "var(--blue)", teal = "var(--teal)";
function trend(samples, keys, ceiling) {
  const scale = ceiling || Math.max(1, ...samples.flatMap(s => keys.map(k => s[k] || 0)));
  return `<svg aria-hidden="true" viewBox="0 0 300 40" preserveAspectRatio="none">
    ${keys.map((k, i) => {
      let path = "", last;
      for (const s of samples) {
        if (s[k] == null) { last = null; continue; }
        const move = last == null || last - s.age > 10;
        path += `${move ? "M" : "L"}${300 - s.age},${(38 - s[k] / scale * 36).toFixed(1)} `;
        last = s.age;
      }
      return `<path d="${path}" stroke="${i ? teal : blue}" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/>`;
    }).join("")}</svg>`;
}

export async function diagnostics(box, call, locked, lang, password) {
  const t = (it, en) => lang === "it" ? it : en;
  const number = (n, digits = 0) => n == null ? "—" : n.toLocaleString(lang, { maximumFractionDigits: digits });
  const duration = n => n == null ? "—" : n < 1000 ? number(n) + " ms" : number(n / 1000, 2) + " s";
  const bytes = n => {
    if (n == null) return "—";
    const i = Math.min(4, Math.floor(Math.log2(Math.max(1, n)) / 10));
    return number(n / 1024 ** i, 1) + " " + ["B", "KiB", "MiB", "GiB", "TiB"][i];
  };
  const title = t("Prestazioni", "Performance");
  const methods = [
    ["direct", t("Diretto", "Direct"), blue], ["hls", "HLS", teal], ["sabr", "SABR", "#aa86ee"],
    ["local", t("Locale", "Local"), "#dc8b37"], ["unknown", t("Altro", "Other"), "var(--fg2)"],
  ];
  const $ = id => box.querySelector("#" + id);
  const clients = { all: t("Tutti i client", "All clients"), web: "Browser", android: "App Android" };
  function startupReport(group) {
    const cache = group.dashCache;
    const failures = group.recentFailures || [];
    const buckets = [
      ["miss", t("Copia assente", "Cache miss")],
      ["fresh", t("Fino a 15 min", "Up to 15 min")],
      ["aging", t("Oltre 15 min", "Over 15 min")],
    ].filter(([key]) => cache?.[key]?.starts || cache?.[key]?.failures);
    const rows = failures.map(detail => {
      const method = methods.find(([key]) => key === detail.method)?.[1] || "—";
      const format = detail.format === "shorts" ? "Shorts" : detail.format === "live" ? "Live" : "Video";
      const label = diagnosticLabel(detail, lang).replaceAll("&", "&amp;").replaceAll("<", "&lt;");
      const received = new Date(reportTime - detail.ageSeconds * 1000).toLocaleTimeString(lang);
      return `<tr><th scope="row">${received}</th><td>${format} · ${method}</td><td>${duration(detail.ms)}</td><td>${label}</td></tr>`;
    });
    return (rows.length ? `<div class="perf-compare"><table>
      <caption>${t("Ultimi errori di avvio nel browser", "Recent browser startup errors")}</caption>
      <thead><tr><th>${t("Ricezione", "Received")}</th><th>${t("Sorgente", "Source")}</th><th>${t("Attesa", "Elapsed")}</th>
      <th>${t("Fase e codici", "Phase and codes")}</th></tr></thead><tbody>${rows.join("")}</tbody>
      </table></div>` : "") + (buckets.length ? `<div class="perf-compare"><table>
      <caption>${t("Età dei dati usati per il manifest DASH", "Data age at DASH manifest generation")}</caption>
      <thead><tr><th>Cache</th><th>${t("Avvii", "Starts")}</th><th>${t("Falliti", "Failed")}</th>
      <th>${t("Quota di errori", "Failure rate")}</th></tr></thead>
      <tbody>${buckets.map(([key, label]) => {
        const { starts, failures } = cache[key];
        return `<tr><th scope="row">${label}</th><td>${number(starts)}</td><td>${number(failures)}</td>
          <td>${number(100 * failures / (starts + failures), 1)}%</td></tr>`;
      }).join("")}</tbody></table></div>
      <small>${t("Solo manifest ricevuti con dati sulla cache. Gli errori precedenti sono esclusi.",
        "Only manifests received with cache information. Earlier failures are excluded.")}</small>` : "");
  }
  let report, reportTime, timer, busy = false, period = 60, format = "all", client = "all", sabrOnly = false, generation = 0;
  function mount() {
    box.parentElement.classList.add("diagnostics");
    document.title = title + " · Baldeddu TV";
    box.innerHTML = `<a class="perf-link" href="/y/server.html">← ${t("Impostazioni del server", "Server settings")}</a>
      <div class="perf-row"><h1>${title}</h1>
        <div class="perf-row"><select id="client" aria-label="Client">
          ${Object.entries(clients).map(([id, name]) => `<option value="${id}">${name}</option>`).join("")}
        </select><select id="format" aria-label="${t("Formato", "Format")}">
          <option value="all">${t("Tutti", "All")}</option><option value="video">Video</option>
          <option value="shorts">Shorts</option><option value="live">${t("Dirette", "Live")}</option>
        </select><select id="method" aria-label="${t("Metodo di riproduzione", "Playback method")}">
          <option value="all">${t("Tutti i metodi", "All methods")}</option>
          <option value="sabr">${t("Solo SABR", "SABR only")}</option>
        </select><select id="period" aria-label="${t("Intervallo", "Time range")}">
          <option value="15">15 min</option><option value="60">60 min</option>
        </select><button id="refresh">${t("Aggiorna", "Refresh")}</button></div>
      </div>
      <small id="updated"></small><div id="results"></div>`;
    $("client").value = client;
    $("client").onchange = e => { client = e.target.value; render(); };
    $("method").value = sabrOnly ? "sabr" : "all";
    $("method").onchange = e => { sabrOnly = e.target.value === "sabr"; render(); };
    $("format").value = format;
    $("format").onchange = e => { format = e.target.value; render(); };
    $("period").value = period;
    $("period").onchange = e => { period = Number(e.target.value); refresh(); };
    $("refresh").onclick = refresh;
  }

  function render() {
    const { samples } = report;
    if (!report.clients) client = $("client").value = "all";
    $("client").disabled = !report.clients;
    if (!report.sabrPlayback) { sabrOnly = false; $("method").value = "all"; }
    $("method").disabled = !report.sabrPlayback;
    const data = sabrOnly ? report.sabrPlayback : report;
    const groups = client === "all" ? data.groups : data.clients[client], g = groups[format];
    const { used, discarded } = groups.shorts, resolved = used + discarded;
    const figure = (label, value) => `<div><small>${label}</small><strong>${value}</strong></div>`;
    const bins = [t("< 0,5 s", "< 0.5 s"), t("0,5–1 s", "0.5–1 s"), "1–2 s", "2–4 s", "≥ 4 s"];
    const active = methods.filter(([key]) => g.methods[key]);
    const s = samples[samples.length - 1] || {};
    const resource = (label, keys, value, max) => `<div class="perf-resource"><b>${label}</b>
      ${trend(samples, keys, max)}<span>${value}</span></div>`;
    const rate = n => n == null ? "—" : bytes(n) + "/s";
    const compare = report.clients && client === "all" ? `<div class="perf-compare">
      <table><caption>${t("Confronto per client", "Client comparison")}</caption>
      <thead><tr><th>Client</th><th>${t("Avvii", "Starts")}</th>${sabrOnly ? "" : "<th>SABR</th>"}
      <th>${t("Falliti", "Failed")}</th><th>Timeout</th>
      <th>${t("Avvio medio", "Mean start")}</th><th>P95</th><th>${t("Interruzioni", "Stalls")}</th><th>Buffering</th></tr></thead>
      <tbody>${(format === "all" ? ["video", "shorts", "live"] : [format]).map(k =>
        ["web", "android"].map(c => {
          const row = data.clients[c][k];
          const label = k === "video" ? "Video" : k === "shorts" ? "Shorts" : t("Dirette", "Live");
          return `<tr><th scope="row">${clients[c]} · ${label}</th><td>${number(row.starts)}</td>
            ${sabrOnly ? "" : `<td>${number(row.methods.sabr)}</td>`}
            ${c === "web" && row.failures != null ? `<td>${number(row.failures)}</td><td>${number(row.timeouts)}</td>` : "<td>—</td><td>—</td>"}
            <td>${duration(row.meanMs)}</td><td>${duration(row.p95Ms)}</td>
            <td>${number(row.stalls)}</td><td>${duration(row.stallMs)}</td></tr>`;
        }).join("")).join("")}</tbody></table></div>
      <small>${sabrOnly ? t("Solo eventi identificati come SABR.", "Only events identified as SABR.") :
        t("SABR indica quanti avvii hanno usato questo metodo. I tempi includono tutti i metodi.",
        "SABR counts starts using that method. Timings include all methods.")}</small>` : "";
    $("results").innerHTML = `<h2>${report.clients ? clients[client] : "Browser"} · ${number(g.starts)} ${g.starts === 1 ? t("avvio", "start") : t("avvii", "starts")}</h2>
      <small>${t("Solo account con statistiche attive. I dati possono arrivare con qualche secondo di ritardo.",
        "Only accounts with statistics enabled. Events may arrive with a short delay.")}</small>
      ${report.capped ? `<p>${t("Limite raggiunto. Mostro gli ultimi 8.192 eventi.", "Limit reached. Showing the latest 8,192 events.")}</p>` : ""}
      <div class="perf-figures">
        ${figure(t("Avvio medio", "Mean start"), duration(g.meanMs))}
        ${figure(t("Avvio al 95° percentile", "95th percentile start"), duration(g.p95Ms))}
        ${figure(t("Interruzioni", "Stalls"), number(g.stalls))}
        ${figure(t("Tempo in buffering", "Total stall time"), duration(g.stallMs))}
      </div>
      ${client !== "android" && g.failures != null ? `<p>${t("Avvii falliti nel browser", "Failed browser starts")}
        <strong>${number(g.failures)}</strong> · ${t("di cui per timeout", "including timeouts")} <strong>${number(g.timeouts)}</strong></p>` : ""}
      ${client !== "android" ? startupReport(g) : ""}
      ${client !== "android" && Object.keys(g.timings || {}).length ? `
        <h2>${t("Avvio nel browser", "Browser startup")}</h2>
        <table><thead><tr><th>${t("Misura", "Measurement")}</th><th>${t("Media", "Average")}</th><th>${t("Campioni", "Samples")}</th></tr></thead>
        <tbody>${[
          ["metadata", t("Metadati", "Metadata")], ["manifest", "Manifest DASH"],
          ["segment", t("Primo segmento video", "First video segment")],
          ["playFrame", t("Da play al primo fotogramma", "Play to first frame")],
          ["firstFrame", t("Dalla selezione al primo fotogramma", "Selection to first frame")],
        ].map(([key, label]) => {
          const phase = g.timings[key];
          return `<tr><td>${label}</td><td>${duration(phase?.meanMs)}</td><td>${number(phase?.samples)}</td></tr>`;
        }).join("")}</tbody></table>
        <small>${t("I tempi possono sovrapporsi. Le richieste già completate durante il precaricamento sono escluse.",
          "Times can overlap. Requests completed during preload are excluded.")}</small>` : ""}
      ${compare}
      ${g.starts ? `<div class="perf-charts">
        <div><h3>${t("Tempo di avvio", "Startup time")}</h3>
        ${g.bins.map((n, i) => `<div class="perf-bin"><span>${bins[i]}</span><div class="perf-track">
          <i style="width:${100 * n / g.starts}%"></i></div><span>${number(n)}</span></div>`).join("")}</div>
        <div><h3>${t("Metodo di riproduzione", "Playback method")}</h3>
          <div class="perf-track">${active.map(([k,, color]) =>
            `<i style="width:${100 * g.methods[k] / g.starts}%;background:${color}"></i>`).join("")}</div>
          <div class="perf-legend">${active.map(([k, label, color]) =>
            `<span><i style="background:${color}"></i>${label} ${number(g.methods[k])}</span>`).join("")}</div>
          <small>${t("Almeno il 95% degli avvii ha richiesto al massimo", "At least 95% of starts took at most")} ${duration(g.p95Ms)}.</small>
        </div></div>` : `<p>${t("Nessun avvio registrato per questi filtri.", "No starts recorded for these filters.")}</p>`}
      <small>${t("Le interruzioni contano le attese concluse dopo l’avvio. Pause e spostamenti nel video sono esclusi.",
        "Stalls count completed waits after playback starts. Pauses and seeks are excluded.")}</small>
      ${!sabrOnly && (format === "shorts" || format === "all") ? `<h2>${t("Precaricamenti Shorts", "Shorts preloads")}</h2>
        ${report.clients && client !== "web" ? `<small>${t("Su Android il precaricamento riguarda i dati dello stream. Nel browser comprende i primi segmenti.",
          "Android prefetches stream metadata. The browser also preloads initial segments.")}</small>` : ""}
        ${resolved ? `<div class="perf-row"><strong>${number(100 * used / resolved, 1)}% ${t("utilizzati", "used")}</strong>
          <small>${number(used)} ${t(used === 1 ? "usato" : "usati", "used")} · ${number(discarded)} ${t(discarded === 1 ? "scartato" : "scartati", "discarded")}</small></div>
          <div class="perf-track"><i style="background:${teal};width:${100 * used / resolved}%"></i></div>` :
          `<small>${t("Nessun precaricamento usato o scartato.", "No preloads used or discarded.")}</small>`}` : ""}
      ${report.sabr ? `<h2>SABR · ${t("dall’avvio del servizio", "since helper startup")}</h2>
        <small>${t("Contatori globali del server. I filtri di riproduzione non si applicano qui.",
          "Server totals across all clients and formats, independent of playback filters.")}</small>
        <div class="perf-figures">
          ${figure(t("Preparazioni", "Warm-ups"), number(report.sabr.warmed))}
          ${figure(t("Pagine complete", "Full pages"), number(report.sabr.standard))}
          ${figure(t("Richieste rapide", "Fast requests"), number(report.sabr.fast))}
          ${figure(t("Ritorni alla pagina", "Fallbacks"), number(report.sabr.fallback))}
        </div><small>${t("Errori di preparazione", "Warm-up failures")} · ${number(report.sabr.warmErrors)}</small>` : ""}
      <h2>${t("Risorse del server", "Server resources")} · 5 min</h2>
      <small>${t("CPU e RAM dell’host, rete del container o dell’host e disco dei dati. Campioni ogni 5 secondi.",
        "Host CPU and RAM, server network and data volume. Sampled every 5 seconds.")}</small>
      ${resource("CPU", ["cpu"], s.cpu == null ? "—" : number(s.cpu, 1) + "%", 100)}
      ${resource("RAM", ["ram"], bytes(s.ram) + " / " + bytes(s.ramTotal), s.ramTotal)}
      ${resource(t("Rete", "Network"), ["rx", "tx"], `<b style="color:${blue}">↓</b> ${rate(s.rx)} · <b style="color:${teal}">↑</b> ${rate(s.tx)}`)}
      ${resource(t("Spazio libero", "Free disk"), ["free"], bytes(s.free) + " / " + bytes(s.disk), s.disk)}
      <p class="hint">${t("I dati si azzerano al riavvio del server. Tempo attivo", "Data resets on server restart. Uptime")} · ${number(Math.floor(report.uptime / 60))} min</p>`;
  }

  function clear() {
    generation++;
    clearTimeout(timer);
    busy = false;
    report = null;
    box.replaceChildren();
    box.parentElement.classList.remove("diagnostics");
  }
  function visibility() {
    if (document.hidden) clear();
    else if (!report) refresh();
  }
  async function refresh() {
    if (busy) return;
    clearTimeout(timer);
    busy = true;
    const request = generation;
    if (report) $("period").disabled = $("refresh").disabled = true;
    try {
      const data = await call("/api/p/server/performance?minutes=" + period);
      if (request !== generation) return;
      if (!report) mount();
      report = data;
      reportTime = Date.now();
      render();
      $("updated").textContent = t("Aggiornato alle ", "Updated at ") + new Date().toLocaleTimeString(lang)
        + (password ? "" : t(" · ogni 5 s", " · every 5 s"));
    } catch (e) {
      if (request !== generation) return;
      clear();
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("pageshow", visibility);
      if (e.status === 401) e.need = "sign-in";
      return locked(e);
    } finally {
      if (request === generation) {
        busy = false;
        $("period").disabled = $("refresh").disabled = false;
        if (!password && !document.hidden) timer = setTimeout(refresh, 5000);
      }
    }
  }
  document.addEventListener("visibilitychange", visibility);
  window.addEventListener("pagehide", clear);
  window.addEventListener("pageshow", visibility);
  await refresh();
}
