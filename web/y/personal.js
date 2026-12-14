// UI receives account-specific data from TubeHaus only. Never persist interests in the browser.
import { isRegularVideo } from "./media-kind.js";
const text = (lang) => (it, en) => (lang.startsWith("it") ? it : en);
const by = (el, selector) => el.querySelector(selector);
const on = (el, selector, fn) => {
  by(el, selector).onclick = fn;
};
const pretty = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

export function mountPersonal(parent, initial, { clear, lang, save, notify, escape, confirm, panel }) {
  if (!initial.personal || by(parent, "[data-personal]")) return;
  const tr = text(lang);
  const card = document.createElement("section");
  card.dataset.personal = "";
  let model = initial.personal,
    busy = false,
    offset = 0;
  const block = (key, ic, title, note, html) => panel(key, ic, title, "", `<p class="sx-note">${note}</p>${html}`);
  const btn = (key, label) => `<button type="button" class="pill" data-do="${key}">${label}</button>`;
  const slider = (key, title) => `<label class="sx-row"><span class="sx-tx"><b>${title}</b></span>
    <span class="sx-range" style="gap:8px"><input aria-label="${title}" type="range" min="0" max="100" step="5" data-pref="${key}" style="width:clamp(72px,28vw,220px);height:32px"><output style="min-width:42px"></output></span></label>`;
  const toggle = (key, title) =>
    `<label class="sx-row"><span class="sx-tx"><b>${title}</b></span><input type="checkbox" class="sw" data-pref="${key}"></label>`;
  const css = "display:flex;align-items:center;gap:8px;flex-wrap:wrap";
  card.innerHTML =
    block(
      "language", "globe",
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
        `<p class="sx-note">${tr("Con le statistiche attive, dopo 2 apparizioni senza apertura la priorità scende del 30%. Dopo 3 in 24 ore, 5 in 7 giorni o 8 in 14 giorni, la proposta si ferma rispettivamente per 24 ore, 72 ore o 14 giorni. Disattiva per azzerare i conteggi.", "With statistics enabled, priority drops by 30% after two unopened impressions. Three in 24 hours, five in seven days or eight in 14 days pause the recommendation for 24 hours, 72 hours or 14 days respectively. Turn off to reset counts.")}</p>
    <div style="${css};justify-content:flex-end">${btn("save", tr("Salva preferenze", "Save preferences"))}</div>`,
    ) +
    block(
      "topics", "heart",
      tr("I miei interessi", "My interests"),
      model.taxonomy ? tr(
        "DeepSeek classifica i video. Le visioni aggiornano i punteggi. Metti in pausa una categoria per sospendere tutte le sue sottocategorie.",
        "DeepSeek classifies videos. Viewing updates scores. Pausing a category suspends all its subcategories.",
      ) : tr(
        "Scegli Home o Shorts. Il punteggio va da −10 a +10. «Elimina» rimuove la voce dal profilo selezionato. I termini aggiunti servono solo a ordinare i video disponibili.",
        "Choose a format. Scores show local affinity from −10 to +10. Delete removes a topic from this profile. Manually added words stay on the server.",
      ),
      `<div style="${css}">
     <select class="sx-in" aria-label="${tr("Formato", "Format")}" style="width:auto;max-width:100%" data-kind><option value="long">Home</option><option value="short">Shorts</option></select>
     <input type="search" class="sx-in" data-term maxlength="40" aria-label="${tr("Cerca o aggiungi un interesse", "Find or add a topic")}" placeholder="${tr("Argomento", "Topic")}" style="flex:1;min-width:130px;max-width:100%">
     ${model.taxonomy ? "" : btn("add", tr("Aggiungi", "Add"))}</div>
     <div data-topics></div><div style="${css};justify-content:space-between;margin-top:12px">${btn("back", tr("Indietro", "Back"))}<span data-pages></span>${btn("next", tr("Avanti", "Next"))}</div>`,
    ) +
    '<div role="status" data-pref-message style="font-size:13px"></div>';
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
          setText("[data-panel=language] [data-summary]",
            tr("Italiano", "Italian") + " · Home " + by(card, "[data-pref=long]").value + "% · Shorts " + by(card, "[data-pref=short]").value + "%");
        };
        input.oninput();
      }
    }
  }
  const action = async (payload) => {
    if (busy) return;
    busy = true;
    card.setAttribute("aria-busy", "true");
    clear.disabled = true;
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
      notify(tr("Preferenze aggiornate", "Preferences updated"));
      setText("[data-pref-message]", "");
    } catch (e) {
      notify(e.message);
      setText("[data-pref-message]", e.message);
    } finally {
      busy = false;
      card.removeAttribute("aria-busy");
      clear.disabled = false;
      for (const el of card.querySelectorAll("button,input,select")) el.disabled = false;
      topics();
    }
  };
  function topics() {
    setText("[data-panel=topics] [data-summary]", "Home " + model.choices.long.length + " · Shorts " + model.choices.short.length);
    const level = n => n === 0 ? tr("Da confermare", "Unconfirmed")
      : n < 3 ? tr("Occasionale", "Occasional") : n < 6 ? tr("Emergente", "Emerging") : tr("Consolidato", "Established");
    const filtered = model.choices[kind.value].filter((x) => [x.word, x.category || ""].some(t => t.toLowerCase().includes(term.value.trim().toLowerCase())));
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
     <span class="sx-tx" style="overflow-wrap:anywhere">${x.category ? "<small>" + escape(x.category) + "</small>" : ""}<b>${escape(x.word)}</b><small>${x.paused ? tr("In pausa", "Paused") : pretty(x.score) + (model.taxonomy ? " · " + x.support + " video" : x.edited ? tr(" · modificato", " · edited") : Number.isInteger(x.support) ? " · " + level(x.support) : "")}</small></span>
     <div style="${css};gap:5px">${x.paused ? btn("resume", tr("Riprendi", "Resume")) : btn("less", "−") + btn("more", "+") + btn("pause", tr("Pausa", "Pause"))}${model.taxonomy ? "" : btn("remove", tr("Elimina", "Delete"))}</div></div>`,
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
  if (!model.taxonomy) on(card, "[data-do=add]", () => {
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
  clear.hidden = false;
  clear.onclick = async () => {
    if (await confirm(tr("Azzerare le esposizioni e le metriche dei consigli delle ultime 48 ore?", "Clear impressions and recommendation metrics for the last 48 hours?")))
      action({ action: "clear" });
  };
  renderControls();
  topics();
  parent.append(card);
}

// Attach to the Home grid only. Offscreen render, preloading and a hidden tab do not count.
export function observeHome(grid, videos, { incognito, lib, cleanup }) {
  const index = new Map(videos.filter(v => v.recReason?.track && v.recReason.kind === "long" && isRegularVideo(v)).map(v => [v.id, v]));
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
    r.ignored >= 2 ? tr("Priorità ridotta dopo più esposizioni.", "Lower priority after repeated impressions.") : "",
  ].filter(Boolean);
  const title = tr("Perché mi viene consigliato?", "Why this recommendation?");
  const word = r.taxonomy ? r.term : r.term || v.title?.split(/\s+/).find((w) => /^[\p{L}\p{N}]{3,30}$/u.test(w));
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
