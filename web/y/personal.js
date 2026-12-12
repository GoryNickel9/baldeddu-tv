// UI receives account-specific data from TubeHaus only. Never persist interests in the browser.
const text = (lang) => (it, en) => (lang.startsWith("it") ? it : en);
const by = (el, selector) => el.querySelector(selector);
const on = (el, selector, fn) => {
  by(el, selector).onclick = fn;
};
const pretty = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));
const ratio = (x, y) => (y ? Math.round(((x || 0) * 100) / y) + "%" : "—");

export function mountPersonal(parent, initial, { stats, lang, save, notify, escape, confirm }) {
  if (!initial.personal || by(parent, "[data-personal]")) return;
  const tr = text(lang);
  const card = document.createElement("section");
  card.dataset.personal = "";
  let model = initial.personal,
    busy = false,
    offset = 0;
  const block = (key, title, note, html) => `<details data-panel="${key}">
    <summary style="cursor:pointer;padding:16px 0;font-weight:650;font-size:15px">${title}</summary>
    <div style="padding:0 0 16px"><p class="sx-note" style="margin:0 0 10px">${note}</p>${html}</div></details>`;
  const btn = (key, label) => `<button type="button" class="pill" data-do="${key}">${label}</button>`;
  const slider = (key, title) => `<label class="sx-row"><span class="sx-tx"><b>${title}</b></span>
    <span class="sx-range" style="gap:8px"><input aria-label="${title}" type="range" min="0" max="100" step="5" data-pref="${key}" style="width:clamp(72px,28vw,220px);height:32px"><output style="min-width:42px"></output></span></label>`;
  const toggle = (key, title) =>
    `<label class="sx-row"><span class="sx-tx"><b>${title}</b></span><input type="checkbox" class="sw" data-pref="${key}"></label>`;
  const css = "display:flex;align-items:center;gap:8px;flex-wrap:wrap";
  card.innerHTML =
    block(
      "language",
      tr("Lingua e suggerimenti", "Language and recommendations"),
      tr(
        "Preferenza per l’italiano. Lo 0% lascia la lingua neutra. Usiamo l’audio se noto, altrimenti una stima dal testo o dal canale. La quota effettiva dipende dai candidati.",
        "Italian preference. At 0% language is neutral. We use available audio metadata, otherwise we estimate from text or channel. The actual share depends on available videos.",
      ),
      slider("long", tr("Italiano nella Home", "Italian on Home")) +
        slider("short", tr("Italiano negli Shorts", "Italian in Shorts")) +
        toggle("dub", tr("Favorisci anche il doppiaggio italiano", "Include Italian dubs")) +
        toggle("unknown", tr("Includi lingua sconosciuta", "Include unknown languages")) +
        toggle("ignore", tr("Riduci i video mostrati e ignorati", "Reduce ignored videos")) +
        `<p class="sx-note">${tr("Dopo 3 e 5 esposizioni il video perde priorità. Dopo 8 resta nascosto per 14 giorni. Disattivando questa opzione si azzerano le esposizioni dei singoli video.", "Priority drops after 3 and 5 impressions. After 8, the video is hidden for 14 days. Turning this off clears per-video impressions.")}</p>
    <div style="${css};justify-content:flex-end">${btn("save", tr("Salva preferenze", "Save preferences"))}</div>`,
    ) +
    block(
      "topics",
      tr("I miei interessi", "My interests"),
      tr(
        "Scegli Home o Shorts. Il punteggio va da −10 a +10. «Elimina» rimuove la voce dal profilo selezionato. I termini aggiunti servono solo a ordinare i video disponibili.",
        "Choose a format. Scores show local affinity from −10 to +10. Delete removes a topic from this profile. Manually added words stay on the server.",
      ),
      `<div style="${css}">
     <select class="sx-in" aria-label="${tr("Formato", "Format")}" style="width:auto;max-width:100%" data-kind><option value="long">Home</option><option value="short">Shorts</option></select>
     <input type="search" class="sx-in" data-term maxlength="40" aria-label="${tr("Cerca o aggiungi un interesse", "Find or add a topic")}" placeholder="${tr("Argomento", "Topic")}" style="flex:1;min-width:130px;max-width:100%">
     ${btn("add", tr("Aggiungi", "Add"))}</div>
     <div data-topics></div><div style="${css};justify-content:space-between;margin-top:12px">${btn("back", tr("Indietro", "Back"))}<span data-pages></span>${btn("next", tr("Avanti", "Next"))}</div>`,
    ) +
    '<div role="status" data-pref-message style="font-size:13px"></div>';
  const activity = document.createElement("section");
  activity.innerHTML =
    block(
      "activity",
      tr("Statistiche locali · 48 ore", "Local statistics · 48 hours"),
      tr(
        "Ore mobili, compresa quella corrente. Una scheda conta dopo 1,5 secondi visibile almeno al 60% o quando la apri. La navigazione in incognito è esclusa.",
        "Rolling hourly totals including this hour. Cards count after 1.5 seconds at least 60% visible, or when opened. Incognito browsing is excluded.",
      ),
      `<div data-metrics></div><div style="${css};justify-content:flex-end">${btn("clear", tr("Azzera statistiche ed esposizioni", "Clear statistics and impressions"))}</div>`,
    );
  by(activity, "details").open = true;
  const kind = by(card, "[data-kind]"),
    term = by(card, "[data-term]");
  const controls = [...card.querySelectorAll("[data-pref]")];
  const setText = (selector, value) => {
    by(card, selector).textContent = value;
  };
  function renderControls() {
    for (const input of controls) {
      const v = model.settings[input.dataset.pref];
      if (input.type === "checkbox") input.checked = v;
      else {
        input.value = v;
        input.oninput = () => {
          input.nextElementSibling.textContent = input.value + "%";
          input.setAttribute("aria-valuetext", input.value + "%");
        };
        input.oninput();
      }
    }
  }
  function metrics() {
    const s = model.stats;
    const rows = [
      [tr("Video mostrati in Home", "Home impressions"), s.shown || 0],
      [tr("Aperti dalla Home", "Opened from Home"), ratio(s.opened, s.shown)],
      [tr("Già proposti", "Repeated suggestions"), ratio(s.repeat, s.shown)],
      [tr("Probabile italiano in Home", "Likely Italian on Home"), ratio(s.italian, s.shown)],
      [tr("Canali distinti in Home", "Distinct Home channels"), s.channels],
      [tr("Video lunghi · quota media vista", "Long videos · mean watched"), ratio(s.longPercent, (s.longViews || 0) * 100)],
      [tr("Video lunghi visti almeno all’80%", "Long videos watched at least 80%"), ratio(s.longComplete, s.longViews)],
      [tr("Shorts visti almeno all’80%", "Shorts watched at least 80%"), ratio(s.shortComplete, s.shortViews)],
      [tr("Shorts saltati", "Shorts skipped"), ratio(s.swipes, s.shortViews)],
      [tr("Shorts visti almeno due volte di seguito", "Shorts looped at least twice"), s.loops || 0],
    ];
    by(activity, "[data-metrics]").innerHTML = rows
      .map(
        ([k, v]) =>
          `<div class="sx-row" style="padding:7px 0;min-height:38px"><span>${k}</span><b>${escape(String(v))}</b></div>`,
      )
      .join("");
  }
  const action = async (payload) => {
    if (busy) return;
    busy = true;
    for (const section of [card, activity]) section.setAttribute("aria-busy", "true");
    by(activity, "[data-do=clear]").disabled = true;
    for (const el of card.querySelectorAll("button,input,select")) el.disabled = true;
    try {
      const result = await save({ personal: payload });
      if (!result?.personal) throw Error(tr("Funzione non disponibile", "Unavailable"));
      model = result.personal;
      if (payload.action === "settings") renderControls();
      if (payload.action === "add") {
        term.value = "";
        offset = 0;
      }
      metrics();
      notify(tr("Preferenze aggiornate", "Preferences updated"));
      setText("[data-pref-message]", "");
    } catch (e) {
      notify(e.message);
      setText("[data-pref-message]", e.message);
    } finally {
      busy = false;
      for (const section of [card, activity]) section.removeAttribute("aria-busy");
      by(activity, "[data-do=clear]").disabled = false;
      for (const el of card.querySelectorAll("button,input,select")) el.disabled = false;
      topics();
    }
  };
  function topics() {
    const filtered = model.choices[kind.value].filter((x) => x.word.includes(term.value.trim().toLowerCase()));
    const size = 6;
    if (offset >= filtered.length) offset = Math.max(0, offset - size);
    const list = filtered.slice(offset, offset + size);
    by(card, "[data-topics]").innerHTML =
      list
        .map(
          (
            x,
            i,
          ) => `<div data-idx="${i}" style="${css};justify-content:space-between;padding:12px 0;border-bottom:1px solid var(--line)">
     <span class="sx-tx" style="overflow-wrap:anywhere"><b>${escape(x.word)}</b><small>${x.paused ? tr("In pausa", "Paused") : pretty(x.score) + (x.edited ? tr(" · modificato", " · edited") : "")}</small></span>
     <div style="${css};gap:5px">${x.paused ? btn("resume", tr("Riprendi", "Resume")) : btn("less", "−") + btn("more", "+") + btn("pause", tr("Pausa", "Pause"))}${btn("remove", tr("Elimina", "Delete"))}</div></div>`,
        )
        .join("") || `<p class="sx-note">${tr("Nessuna corrispondenza", "No match")}</p>`;
    for (const button of card.querySelectorAll("[data-idx] button")) {
      const word = list[Number(button.closest("[data-idx]").dataset.idx)].word;
      const op = button.dataset.do;
      const label =
        op === "more" ? tr("Aumenta", "Increase") : op === "less" ? tr("Riduci", "Decrease") : button.textContent;
      button.setAttribute("aria-label", label + " " + word);
      button.onclick = async () => {
        if (
          op === "remove" &&
          !(await confirm(
            tr("Rimuovere questo interesse dal profilo selezionato?", "Remove this topic from the selected profile?"),
          ))
        )
          return;
        action({ action: op, word, kind: kind.value });
      };
    }
    by(card, "[data-do=back]").disabled = offset === 0;
    by(card, "[data-do=next]").disabled = offset + size >= filtered.length;
    setText(
      "[data-pages]",
      filtered.length ? offset + 1 + "–" + Math.min(offset + size, filtered.length) + " / " + filtered.length : "0",
    );
  }
  kind.onchange = term.oninput = () => {
    offset = 0;
    topics();
  };
  on(card, "[data-do=back]", () => {
    offset = Math.max(0, offset - 6);
    topics();
  });
  on(card, "[data-do=next]", () => {
    offset += 6;
    topics();
  });
  on(card, "[data-do=add]", () => {
    const word = term.value.trim();
    if (word.length < 2) return notify(tr("Inserisci almeno due caratteri", "Enter at least two characters"));
    action({ action: "add", word, kind: kind.value });
  });
  on(card, "[data-do=save]", () =>
    action({
      action: "settings",
      settings: Object.fromEntries(
        controls.map((el) => [el.dataset.pref, el.type === "checkbox" ? el.checked : Number(el.value)]),
      ),
    }),
  );
  on(activity, "[data-do=clear]", async () => {
    if (await confirm(tr("Azzerare le statistiche e le esposizioni?", "Clear statistics and impressions?")))
      action({ action: "clear" });
  });
  renderControls();
  topics();
  metrics();
  parent.append(card);
  stats.append(activity);
}

// Attach to the Home grid only. Offscreen render, preloading and a hidden tab do not count.
export function observeHome(grid, videos, { incognito, lib, cleanup }) {
  const index = new Map(videos.filter((v) => v.recReason?.track && v.recReason.kind === "long").map((v) => [v.id, v]));
  if (!index.size || incognito.on || !("IntersectionObserver" in window)) return;
  const timers = new Map(),
    visible = new Set(),
    delivered = new Set(),
    batch = new Map();
  const start = Math.floor(Date.now() / 1000);
  let pending;
  function flush() {
    clearTimeout(pending);
    if (!batch.size) return;
    const rows = [...batch.values()];
    batch.clear();
    if (incognito.on) return;
    const body = { personal: { action: "observe", at: start, rows } };
    if (
      document.hidden &&
      navigator.sendBeacon?.("/api/p/yt/rec", new Blob([JSON.stringify(body)], { type: "application/json" }))
    )
      return;
    lib("rec", { method: "POST", body, quiet: true }).catch(() => {});
  }
  function push(card, event) {
    const id = card.dataset.vid,
      v = index.get(id);
    if (!v || incognito.on || (event === "shown" && (delivered.has(id) || document.hidden || !card.isConnected))) return;
    delivered.add(id);
    batch.set(id, {
      event,
      id,
      channel: v.authorId || "",
      ita: ["text", "channel", "dub", "original"].includes(v.recReason.lang),
    });
    clearTimeout(pending);
    if (batch.size >= 40 || event === "opened") flush();
    else pending = setTimeout(flush, 650);
  }
  function stop(card) {
    clearTimeout(timers.get(card));
    timers.delete(card);
  }
  function arm(card) {
    stop(card);
    if (!document.hidden && !incognito.on && !delivered.has(card.dataset.vid))
      timers.set(
        card,
        setTimeout(() => push(card, "shown"), 1500),
      );
  }
  const io = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        const card = entry.target;
        if (entry.isIntersecting && entry.intersectionRatio >= 0.6) {
          visible.add(card);
          arm(card);
        } else {
          visible.delete(card);
          stop(card);
        }
      }
    },
    { threshold: [0, 0.6] },
  );
  const watch = (el) => {
    if (el.matches?.(".card[data-vid]") && index.has(el.dataset.vid)) io.observe(el);
  };
  grid.querySelectorAll(".card[data-vid]").forEach(watch);
  const changes = new MutationObserver((records) => records.forEach((r) => r.addedNodes.forEach(watch)));
  changes.observe(grid, { childList: true });
  function visibility() {
    for (const card of visible) document.hidden ? stop(card) : arm(card);
    if (document.hidden) flush();
  }
  function opened(e) {
    const link = e.target.closest('a[href*="/watch?"]'),
      card = link?.closest(".card[data-vid]");
    if (card && (e.button === 0 || e.button === 1)) {
      stop(card);
      push(card, "opened");
    }
  }
  document.addEventListener("visibilitychange", visibility);
  grid.addEventListener("click", opened, true);
  grid.addEventListener("auxclick", opened, true);
  window.addEventListener("pagehide", flush);
  cleanup.push(() => {
    changes.disconnect();
    io.disconnect();
    timers.forEach(clearTimeout);
    flush();
    document.removeEventListener("visibilitychange", visibility);
    grid.removeEventListener("click", opened, true);
    grid.removeEventListener("auxclick", opened, true);
    window.removeEventListener("pagehide", flush);
  });
}

export function whyVideo(v, { lang, escape, dialog, save, notify, incognito }) {
  const tr = text(lang),
    r = v.recReason;
  if (!r) return;
  const lane = {
    subscriptions: tr("Sei iscritto a questo canale.", "You subscribe to this channel."),
    related: tr("È collegato a un video recente.", "Related to a recent video."),
    interests: tr("Dalle fonti selezionate in base ai tuoi interessi.", "From sources picked for your interests."),
    discovery: tr("Proposto per scoprire altri canali.", "Suggested to discover other channels."),
    explore: tr("Una scelta casuale per variare.", "A random pick for variety."),
  };
  const hints = {
    original: tr("I metadati indicano audio in italiano.", "Audio metadata indicates Italian."),
    dub: tr("È indicato un doppiaggio italiano.", "An Italian dub is listed."),
    text: tr("Il testo sembra italiano. La lingua audio non è confermata.", "Text appears Italian. Audio unconfirmed."),
    channel: tr("Questo canale pubblica spesso in italiano.", "This channel often posts in Italian."),
    unknown: tr("La lingua non è nota.", "Language unknown."),
  };
  const lines = [
    lane[v.mixSource],
    r.channel ? tr("Hai già mostrato interesse per il canale.", "You have shown interest in this channel.") : "",
    r.terms.length ? tr("Argomenti affini · ", "Similar topics · ") + r.terms.join(", ") : "",
    hints[r.lang],
    r.ignored >= 3 ? tr("Priorità ridotta dopo più esposizioni.", "Lower priority after repeated impressions.") : "",
  ].filter(Boolean);
  const title = tr("Perché mi viene consigliato?", "Why this recommendation?");
  const word = r.term || v.title?.split(/\s+/).find((w) => /^[\p{L}\p{N}]{3,30}$/u.test(w));
  const controls =
    word && !incognito.on
      ? `<p style="margin-top:16px">${tr("Modifica l’interesse per", "Adjust interest in")} <b>${escape(word)}</b></p>
    <div style="display:flex;flex-wrap:wrap;gap:8px;margin:12px 0"><button class="pill" data-adjust="more">${tr("Mostra più contenuti simili", "Show more like this")}</button><button class="pill" data-adjust="less">${tr("Mostrane meno", "Show fewer")}</button></div>`
      : "";
  const { box, close } = dialog(
    `<div class="dh"><b>${title}</b><button data-close aria-label="${tr("Chiudi", "Close")}">×</button></div>
    <div style="padding:0 20px 20px;line-height:1.55;overflow-wrap:anywhere">${lines.map((s) => "<p style='margin:10px 0'>" + escape(s) + "</p>").join("")}${controls}</div>`,
    { cls: "narrow" },
  );
  for (const btn of box.querySelectorAll("[data-adjust]"))
    btn.onclick = async () => {
      if (incognito.on) return;
      const buttons = box.querySelectorAll("[data-adjust]");
      buttons.forEach((el) => {
        el.disabled = true;
      });
      try {
        await save({ personal: { action: btn.dataset.adjust, word, kind: r.kind } });
        close();
        notify(tr("Preferenza aggiornata", "Preference saved"));
      } catch (e) {
        buttons.forEach((el) => {
          el.disabled = false;
        });
        notify(e.message);
      }
    };
}

export function trackHints(player, id) {
  if (player.info?.videoId !== id) return [];
  try {
    return player
      .audioOpts()
      .filter((a) => !a.desc && a.lang)
      .sort((a, b) => Number(b.orig) - Number(a.orig))
      .slice(0, 12)
      .map((a) => ({ lang: a.lang, orig: a.orig }));
  } catch {
    return [];
  }
}

export function mountProfiles(box, data, { lang, save, notify, confirm, refresh }) {
  for (const section of box.querySelectorAll("[data-profiles],[data-personal],[data-home-mix]")) section.remove();
  const active = !!data.personal;
  const ready = data.learn && data.home;
  if (!ready && !active) return;
  const tr = text(lang);
  const section = document.createElement("section");
  section.dataset.profiles = "";
  section.innerHTML = `
    <label class="sx-row"><span class="sx-tx">
      <b>${tr("Profili separati per video e Shorts", "Separate profiles for videos and Shorts")}</b>
      <small>${tr("Salva interessi e statistiche di visione nella tua libreria sul server.", "Save interests and viewing statistics in your library on this server.")}</small>
    </span><input type="checkbox" class="sw" data-split></label>
    ${
      active
        ? ""
        : `<label class="sx-row"><span class="sx-tx">
      <b>${tr("Usa anche la cronologia già salvata", "Also use existing watch history")}</b>
      <small>${tr("Seleziona prima di attivare i profili. Analizza fino a 20.000 voci recenti una sola volta.", "Choose before enabling profiles. Read up to 20,000 recent entries once.")}</small>
    </span><input type="checkbox" class="sw" data-seed></label>`
    }`;
  box.append(section);
  const toggle = by(section, "[data-split]");
  const history = by(section, "[data-seed]");
  toggle.checked = active;
  toggle.onchange = async () => {
    toggle.disabled = true;
    if (history) history.disabled = true;
    try {
      if (
        active &&
        !(await confirm(
          tr(
            "Eliminare le preferenze separate e ripristinare il profilo condiviso?",
            "Delete separate preferences and restore the shared profile?",
          ),
        ))
      )
        return;
      const updated = await save({ separateProfiles: !active, useHistory: !!history?.checked });
      refresh(updated);
    } catch (e) {
      notify(e.message);
    } finally {
      toggle.checked = active;
      toggle.disabled = false;
      if (history) history.disabled = false;
    }
  };
}
