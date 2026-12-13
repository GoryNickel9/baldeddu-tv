import { settings, incognito, esc, toast, fmtTime, icon, local } from "./util.js";
import { $t, LANG } from "./i18n.js";
import { sponsorMode, sponsorChange } from "./sponsor-options.js";
import { sha256Prefix } from "./sha256.js";
import { contributorId, sponsorReport } from "./sponsor-report.js";

const l = (it, en) => LANG === "it" ? it : en;
export const SB_CATS = {
  sponsor: [$t("스폰서"), "#00d400"], selfpromo: [$t("자체 홍보"), "#ffff00"], interaction: [$t("구독·좋아요 요청"), "#cc00ff"],
  intro: [$t("인트로"), "#00ffff"], outro: [$t("엔딩"), "#0202ed"], preview: [$t("미리보기·요약"), "#008fd6"],
  filler: [$t("잡담"), "#7300ff"],
};
export const HIGHLIGHT = "poi_highlight", HIGHLIGHT_COLOR = "#ff1684";
const assets = new URL("./lib/sponsorblock/", import.meta.url).href;
const guidelines = "https://wiki.sponsor.ajay.app/w/Guidelines";
const action = (name, image, title) => `<button data-sb="${name}" title="${esc(title)}" aria-label="${esc(title)}">${icon(image)}</button>`;

export function sponsorOptions() {
  const hidden = settings.sponsorIgnore || [];
  return Object.entries(SB_CATS).map(([k, [title, color]]) => {
    const mode = sponsorMode(settings, k);
    const choices = [["auto", $t("자동으로 건너뛰기")], ["ask", $t("건너뛰기 버튼")], ["off", $t("표시 안 함")]];
    return `<label class="sx-cat"><i style="--c:${color};background:var(--c)"></i><span>${esc(title)}</span>
      <select class="sx-in" data-sbcat="${k}">${choices.map(([v, t]) => `<option value="${v}"${v === mode ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`;
  }).join("") + `<label class="sx-cat"><input type="checkbox" data-highlight ${hidden.includes(HIGHLIGHT) ? "" : "checked"}><i style="--c:#ff1684">${icon("check", "sm")}</i><span>${$t("하이라이트로 건너뛰기 버튼")}</span></label>`;
}

export function applySponsorOption(t) {
  const highlight = t.dataset.highlight != null;
  const k = highlight ? HIGHLIGHT : t.dataset.sbcat;
  if (!highlight && !Object.hasOwn(SB_CATS, k)) return false;
  const mode = highlight ? (t.checked ? "ask" : "off") : t.value;
  Object.assign(settings, sponsorChange(settings, k, mode));
  return true;
}

export function sponsorButtons() {
  const button = (name, image, title, hidden = true) => `<button type="button" class="b-sb-${name}" title="${title}" aria-label="${title}" ${hidden ? "hidden" : 'aria-haspopup="dialog" aria-expanded="false"'}>
    <img alt="" draggable="false" src="${assets}Player${image}IconSponsorBlocker.svg"></button>`;
  return button("delete", "Delete", l("Elimina bozza", "Delete draft")) +
    button("upload", "Upload", l("Modifica e invia segmento", "Edit and submit segment")) +
    button("cancel", "CancelSegment", l("Annulla segmento", "Cancel segment")) +
    button("start", "Start", l("Inizio segmento", "Start segment")) +
    button("stop", "Stop", l("Fine segmento", "End segment")) +
    button("info", "Info", "SponsorBlock", false);
}

// Reading segments shares only a hash prefix. A failed refresh must not erase a working list.
export async function sponsorSegments(id, signal) {
  const cats = [...Object.keys(SB_CATS), HIGHLIGHT].filter(c => sponsorMode(settings, c) !== "off");
  if (!cats.length) return [];
  const params = new URLSearchParams({ categories: JSON.stringify(cats), actionTypes: JSON.stringify(["skip", "poi"]) });
  const r = await fetch(`https://sponsor.ajay.app/api/skipSegments/${sha256Prefix(id)}?${params}`,
    { signal, credentials: "omit", referrerPolicy: "no-referrer", cache: "no-cache" });
  if (r.status === 404) return [];
  if (!r.ok) throw new Error("SponsorBlock HTTP " + r.status);
  const hit = (await r.json()).find(x => x.videoID === id);
  const segments = [];
  for (const s of hit?.segments || []) {
    if (!cats.includes(s.category)) continue;
    const point = s.actionType === "poi" && s.category === HIGHLIGHT;
    if (!point && (!Object.hasOwn(SB_CATS, s.category) || (s.actionType && s.actionType !== "skip"))) continue;
    const start = s.segment?.[0], end = point ? start : s.segment?.[1];
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || (!point && end <= start)) continue;
    segments.push({ start, end, cat: s.category, uuid: s.UUID });
  }
  return segments.sort((a, b) => a.start - b.start);
}

const blank = () => ({ start: "", end: "", category: "sponsor", busy: false });
const position = media => String(Math.floor(media.currentTime * 1000) / 1000);

export class SponsorControls {
  constructor(player) {
    this.p = player;
    this.menu = player.q(".ytp-menu");
    this.info = player.q(".b-sb-info");
    const bind = (key, fn) => player.q(".b-sb-" + key).addEventListener("click", fn);
    bind("info", () => this.page ? player.closeMenu() : this.open());
    bind("start", () => this.mark());
    bind("stop", () => this.mark());
    bind("delete", () => this.clear());
    bind("cancel", () => this.clear());
    bind("upload", () => this.open("edit"));
    // One choice can change both lists. Wait for both settings before refreshing.
    let queued = false;
    addEventListener("settings", e => {
      if (queued || !["sponsor", "sponsorCats", "sponsorIgnore"].includes(e.detail)) return;
      queued = true;
      queueMicrotask(() => {
        queued = false;
        this.buttons();
        this.refresh();
      });
    });
    addEventListener("incognito-change", () => {
      this.clear();
      this.buttons();
    });
    this.reset();
  }

  get channel() { return this.p.info?.authorId; }
  get excluded() { return !!this.channel && local.get("sponsor.excluded." + this.channel, false); }
  get enabled() { return settings.sponsor && !this.excluded && !!this.p.info && !this.p.info.liveNow; }
  get writable() { return this.enabled && !incognito.on; }

  reset() {
    this.request?.abort();
    if (this.page) this.p.closeMenu();
    this.p.sponsorPreview = null;
    this.draft = blank();
    this.all = [];
    this.hidden = new Set();
    this.votes = new Map();
    this.message = "";
    this.buttons();
  }

  buttons() {
    const { start, end, busy } = this.draft;
    const show = this.writable && !busy;
    this.info.hidden = !this.p.info || !!this.p.info.liveNow;
    this.info.classList.toggle("disabled", !this.enabled);
    this.p.q(".b-sb-start").hidden = !show || !!start;
    this.p.q(".b-sb-stop").hidden = !show || !start || !!end;
    this.p.q(".b-sb-cancel").hidden = !show || !start || !!end;
    this.p.q(".b-sb-upload").hidden = !show || !start || !end;
    this.p.q(".b-sb-delete").hidden = !show || !start || !end;
  }

  apply() {
    const p = this.p;
    p.segments = this.enabled ? this.all.filter(s => !this.hidden.has(s.uuid || s) && sponsorMode(settings, s.cat) !== "off") : [];
    p.pendingSkip = null;
    p.q(".ytp-skipbtn").classList.remove("show");
    p.drawSegs();
    p.refreshTip?.();
    if (this.page === "home") this.open();
  }

  async refresh() {
    const p = this.p;
    this.request?.abort();
    if (!p.info) return;
    if (!this.enabled) {
      p.sponsorPreview = null;
      this.all = [];
      this.message = "";
      if (this.page === "edit") p.closeMenu();
      this.apply();
      return;
    }
    const { signal } = this.request = new AbortController();
    this.message = l("Ricerca segmenti…", "Looking for segments…");
    if (this.page === "home") this.open();
    try {
      const result = await sponsorSegments(p.info.videoId, signal);
      if (signal.aborted) return;
      this.all = result;
      this.message = "";
    } catch {
      if (signal.aborted) return;
      this.message = l("Impossibile aggiornare i segmenti.", "Could not refresh segments.");
    }
    this.apply();
  }

  mark() {
    if (!this.writable || this.draft.busy) return;
    const { video } = this.p;
    if (!Number.isFinite(video.duration) || !video.duration) return this.open("edit");
    const d = this.draft;
    if (!d.start) {
      d.start = position(video);
      this.p.closeMenu();
      this.p.flash(l("Inizio segmento", "Segment start") + " · " + fmtTime(video.currentTime));
    } else {
      d.end = position(video);
      this.open("edit");
    }
    this.buttons();
  }

  clear() {
    this.p.sponsorPreview = null;
    this.draft = blank();
    this.buttons();
    if (this.page) this.p.closeMenu();
  }

  close() {
    if (!this.page) return;
    if (this.updateDuration) {
      this.p.video.removeEventListener("durationchange", this.updateDuration);
      this.updateDuration = null;
    }
    this.page = null;
    this.info.setAttribute("aria-expanded", "false");
    this.menu.classList.remove("sb-panel");
    this.menu.removeAttribute("role");
    this.menu.removeAttribute("aria-label");
    this.menu.onkeydown = this.menu.onclick = null;
    this.menu.replaceChildren();
  }

  open(page = "home") {
    const p = this.p, box = this.menu;
    if (!p.info || p.info.liveNow) return;
    if (page === "edit" && (!this.writable || this.draft.busy)) return;
    this.close();
    p.sponsorPreview = null;
    this.page = page;
    p.menuOpen = true;
    p.showCtl(true);
    this.info.setAttribute("aria-expanded", "true");
    box.classList.add("show", "sb-panel");
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "SponsorBlock");
    box.innerHTML = `<div class="sb-head">
      ${page === "home" ? `<img src="${assets}IconSponsorBlocker64px.png" width="30" height="30" alt="">` : action("back", "left", l("Indietro", "Back"))}
      <b>SponsorBlock</b>
      ${page === "home" ? (this.enabled ? action("refresh", "replay", l("Aggiorna segmenti", "Refresh segments")) : "") +
        action("options", "gear", l("Opzioni", "Options")) : ""}
      ${action("close", "close", l("Chiudi", "Close"))}</div><div class="sb-body"></div>`;
    const body = box.lastElementChild;
    box.scrollTop = 0;
    box.onkeydown = e => {
      if (e.key === "Escape") { p.closeMenu(); this.info.focus(); }
      e.stopPropagation();
    };
    box.onclick = e => {
      e.stopPropagation();
      const btn = e.target.closest("[data-sb]");
      if (!btn) return;
      const key = btn.dataset.sb;
      if (key === "close") { p.closeMenu(); this.info.focus(); }
      if (key === "back") this.open();
      if (key === "refresh") this.refresh();
      if (key === "options") this.open("options");
      if (key === "mark") this.mark();
      if (key === "clear") this.clear();
      if (key === "edit") this.open("edit");
      if (key === "channel") {
        local.set("sponsor.excluded." + this.channel, !this.excluded);
        this.buttons();
        this.refresh();
      }
      const row = btn.closest("[data-index]");
      if (!row) return;
      const s = this.all[+row.dataset.index];
      if (key === "seek") { p.skipped.add(s); p.seek(s.start); p.closeMenu(); }
      if (key === "hide") {
        const id = s.uuid || s;
        this.hidden.has(id) ? this.hidden.delete(id) : this.hidden.add(id);
        this.apply();
      }
      if (key === "up" || key === "down") this.vote(s, key, btn);
    };
    if (page === "edit") { this.edit(body); return; }
    if (page === "options") {
      body.innerHTML = `<div class="sx-cats">${sponsorOptions()}</div>`;
      body.onchange = e => applySponsorOption(e.target);
      return;
    }
    const d = this.draft;
    const label = d.start && !d.end ? l("Fine segmento", "End segment") : l("Inizio segmento", "Start segment");
    body.innerHTML = `<label class="sb-toggle">${l("Attiva SponsorBlock", "Enable SponsorBlock")} <input type="checkbox" class="sw" ${settings.sponsor ? "checked" : ""}></label>
      ${this.channel && settings.sponsor && !incognito.on ? `<button data-sb="channel">${icon("account")}${this.excluded ? l("Riattiva per questo canale", "Enable on this channel") : l("Disattiva per questo canale", "Disable on this channel")}</button>` : ""}
      ${this.enabled ? `<div class="sb-results"><strong>${l("Segmenti", "Segments")} · ${this.all.length}</strong>
        <p role="status">${this.message || (!this.all.length ? l("Nessun segmento trovato", "No segments found") : "")}</p>
        ${this.all.map((s, i) => this.row(s, i)).join("")}</div>` : ""}
      ${this.writable && !d.busy ? `<div class="sb-actions">
        ${!d.end ? `<button data-sb="mark">${icon(d.start ? "check" : "add")}${label}</button>` : ""}
        <button data-sb="edit">${icon("upload")}${d.start ? l("Modifica e invia", "Edit and submit") : l("Segnala segmento", "Submit segment")}</button>
        ${d.start ? action("clear", "trash", l("Elimina bozza", "Delete draft")) : ""}</div>` : ""}
      <a href="${guidelines}" target="_blank" rel="noopener noreferrer">${l("Linee guida di SponsorBlock", "SponsorBlock guidelines")}</a>`;
    for (const btn of body.querySelectorAll('[data-sb="up"], [data-sb="down"]')) {
      const segment = this.all[btn.parentElement.dataset.index];
      btn.setAttribute("aria-pressed", String(this.votes.get(segment.uuid) === btn.dataset.sb));
    }
    body.querySelector("input").onchange = e => { settings.sponsor = e.target.checked; };
  }

  row(s, i) {
    const [label, color] = s.cat === HIGHLIGHT ? [$t("하이라이트"), HIGHLIGHT_COLOR] : SB_CATS[s.cat];
    const hidden = this.hidden.has(s.uuid || s);
    return `<div class="sb-row" data-index="${i}"><button data-sb="seek" title="${l("Vai al segmento", "Go to segment")}">
      <i style="background:${color}"></i><span>${esc(label)}<small>${fmtTime(s.start)}${s.end > s.start ? " – " + fmtTime(s.end) : ""}</small></span></button>
      ${!incognito.on && s.uuid ? action("up", "like", l("Voto positivo", "Upvote")) + action("down", "dislike", l("Voto negativo", "Downvote")) : ""}
      ${action("hide", hidden ? "replay" : "close", hidden ? l("Ripristina", "Restore") : l("Nascondi per questo video", "Hide for this video"))}</div>`;
  }

  async vote(s, key, btn) {
    if (!this.writable || !s.uuid) return;
    const type = btn.getAttribute("aria-pressed") === "true" ? 20 : key === "up" ? 1 : 0;
    const prompt = type === 20 ? l("Annullare il voto?", "Undo your vote?") : l("Inviare il voto a SponsorBlock?", "Send vote to SponsorBlock?");
    if (!confirm(prompt + "\n" + l("Verranno inviati l’ID del segmento e il tuo ID casuale locale.", "This shares the segment ID and your local random ID."))) return;
    const votes = this.votes;
    const buttons = btn.parentElement.querySelectorAll('[data-sb="up"], [data-sb="down"]');
    buttons.forEach(b => b.disabled = true);
    try {
      const params = new URLSearchParams({ UUID: s.uuid, userID: contributorId(localStorage), type });
      const result = await fetch("https://sponsor.ajay.app/api/voteOnSponsorTime?" + params,
        { method: "POST", redirect: "error", credentials: "omit", referrerPolicy: "no-referrer" });
      if (!result.ok) throw new Error();
      if (type === 20) votes.delete(s.uuid);
      else votes.set(s.uuid, key);
      buttons.forEach(b => b.setAttribute("aria-pressed", String(type !== 20 && b === btn)));
      toast(l("Voto aggiornato", "Vote updated"));
    } catch { toast(l("Voto non confermato", "Vote unconfirmed")); }
    finally { buttons.forEach(b => b.disabled = false); }
  }

  edit(box) {
    const player = this.p, media = player.video, draft = this.draft, v = player.info;
    const current = () => this.writable && player.info === v && this.draft === draft;
    const close = () => { if (box.isConnected) player.closeMenu(); };
    const boundary = (key, label) => `<div class="da-line"><label>${label} (s)
      <input name="${key}" inputmode="decimal" autocomplete="off"></label>
      <button data-now="${key}">${l("Qui", "Now")}</button></div>`;
    box.innerHTML = `
      <p class="sb-title">${esc(v.title)}</p>
      <select aria-label="${l("Categoria", "Category")}"></select>
      ${boundary("start", l("Inizio", "Start"))}${boundary("end", l("Fine", "End"))}
      <p role="status"></p>
      <a target="_blank" rel="noopener noreferrer" href="${guidelines}">${l("Linee guida di SponsorBlock", "SponsorBlock guidelines")}</a>
      <div class="sb-actions"><button class="sb-review">${l("Anteprima", "Preview")}</button>
      <button class="sb-submit">${l("Invia", "Send")}</button></div>`;
    const select = box.querySelector("select"), status = box.querySelector("[role=status]");
    const review = box.querySelector(".sb-review"), submit = box.querySelector(".sb-submit");
    const report = () => current() && sponsorReport(v.id, media.duration, draft, SB_CATS);
    const update = () => {
      this.buttons();
      const valid = report();
      review.disabled = submit.disabled = draft.busy || !valid;
      if (valid) status.textContent = "";
      else if (!(media.duration > 0) || !Number.isFinite(media.duration)) status.textContent = l("Durata non disponibile", "Duration unavailable");
      else status.textContent = l("Indica inizio e fine in ordine, entro ", "Enter start before end, within ") + media.duration.toFixed(2) + " s";
    };
    for (const [key, [label]] of Object.entries(SB_CATS)) select.add(new Option(label, key));
    select.value = draft.category;
    select.onchange = () => { draft.category = select.value; update(); };
    for (const input of box.querySelectorAll("input")) {
      input.value = draft[input.name];
      input.oninput = () => { draft[input.name] = input.value; update(); };
      box.querySelector(`[data-now="${input.name}"]`).onclick = () => {
        if (!current()) return;
        input.value = position(media);
        input.oninput();
      };
    }
    this.updateDuration = update;
    media.addEventListener("durationchange", update);
    update();
    review.onclick = () => {
      const body = report();
      if (!body || draft.busy) return;
      const [a, b] = body.segments[0].segment;
      close();
      player.sponsorPreview = video => {
        if (!current()) { player.sponsorPreview = null; return; }
        if (video.ended || (!video.seeking && video.currentTime >= b)) {
          player.sponsorPreview = null;
          video.pause();
          if (!document.querySelector("#modal.show") && player.mode !== "mini") this.open("edit");
        }
      };
      player.seek(a);
      player.play();
    };
    submit.onclick = async () => {
      const body = report();
      if (!body || draft.busy) return;
      const summary = select.selectedOptions[0].text + " · " + body.segments[0].segment.join(" – ") + " s";
      if (!confirm(summary + "\n\n" + l("Il segmento sarà pubblico. Inviare a SponsorBlock l’ID del video, la durata, il segmento e il tuo ID casuale locale?",
        "This segment will be public. Send the video ID, duration, segment and your local random ID to SponsorBlock?"))) return;
      if (!report()) return;
      draft.busy = true;
      update();
      box.querySelectorAll("select, input, [data-now]").forEach(el => { el.disabled = true; });
      try {
        const response = await fetch("https://sponsor.ajay.app/api/skipSegments", {
          method: "POST", credentials: "omit", redirect: "error", referrerPolicy: "no-referrer",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...body, userID: contributorId(localStorage) }),
        });
        if (!response.ok) throw Object.assign(new Error(), { status: response.status });
        if (current()) {
          this.draft = blank();
          this.buttons();
          this.refresh();
        }
        close();
        toast(l("Segmento inviato a SponsorBlock", "Segment sent to SponsorBlock"));
      } catch (e) {
        draft.busy = false;
        box.querySelectorAll("select, input, [data-now]").forEach(el => { el.disabled = false; });
        update();
        const error = e.status === 409 ? l("Segmento già presente.", "Segment already exists.")
          : e.status === 429 ? l("Troppi invii. Riprova più tardi.", "Rate limit reached. Try later.")
          : [400, 403].includes(e.status) ? l("SponsorBlock ha rifiutato il segmento. Controlla le linee guida.", "Segment rejected. Check the guidelines.")
          : l("Invio non confermato. Controlla la connessione.", "Submission unconfirmed. Check your connection.");
        if (box.isConnected) status.textContent = error;
        else toast(error);
      }
    };
  }
}
