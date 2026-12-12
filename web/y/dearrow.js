import { settings, thumb, api, local, incognito, PUBLIC, esc } from "./util.js";
import { $t, LANG } from "./i18n.js";
import { sha256Prefix } from "./sha256.js";
import { serverAddress, defaults, presentation, pickBranding } from "./dearrow-policy.js";
import { recordStat } from "./stats-events.js";
export { pickBranding };

const prefixes = new Map(), applied = new WeakMap(), original = new Set();
const SEL = ".card[data-vid], .plp-it[data-vid], [data-da-vid], [data-da-thumb]";
const current = (node, state) => node.isConnected && applied.get(node) === state;
export const label = (it, en) => LANG === "it" ? it : en;
export const dataHost = () => serverAddress(settings.daDataServer) || defaults.daDataServer;
export const preferences = () => settings.daRemember && (!incognito.on || settings.daPrivateVotes);
export const voteKey = id => "da.vote." + dataHost() + "/" + id;
export const channelKey = channel => "da.channel." + channel;

// Never put the original in src while hidden. Browsers can fetch even a hidden
// image before the observer runs. Keep the link and progress overlays reusable.
export function thumbSlot(src, overlay = "", href = "", cls = "") {
  const tag = href ? "a" : "span";
  const link = href ? ` href="${esc(href)}" data-nav` : "";
  const source = settings.hideThumbs ? `hidden data-da-src="${esc(src)}"` : `src="${esc(src)}"`;
  return `<${tag}${link} class="th${cls ? " " + cls : ""}"${settings.hideThumbs ? " hidden" : ""}><img loading="lazy" ${source} alt="">${overlay}</${tag}>`;
}

function hideSlot(node, img, hidden) {
  const slot = img.parentElement;
  if (!slot || slot.hidden === hidden) return;
  slot.hidden = hidden;
  const badge = node.querySelector(".watched-badge");
  if (badge) (hidden ? node.querySelector(".tx") : slot)?.append(badge);
}

function resetImage(node, img, src) {
  if (settings.hideThumbs) {
    hideSlot(node, img, true);
    if (src != null) img.dataset.daSrc = src;
    img.hidden = true;
    img.removeAttribute("src");
  } else {
    const url = img.dataset?.daSrc ?? src;
    if (url != null && img.getAttribute("src") !== url) img.src = url;
    if (img.dataset) delete img.dataset.daSrc;
    img.hidden = false;
    hideSlot(node, img, false);
  }
}

function queue(limit) {
  let active = 0;
  const waiting = [];
  const run = async task => {
    if (active >= limit) await new Promise(resolve => waiting.push(resolve));
    else active++;
    try { return await task(); } catch { return null; }
    finally {
      if (waiting.length) waiting.shift()();
      else active--;
    }
  };
  run.busy = () => active >= limit;
  return run;
}
const limited = queue(4), previews = queue(6), extractions = queue(2);
async function fetchPrefix(url) {
  const c = new AbortController();
  const timeout = setTimeout(() => c.abort(), 7500);
  try {
    const r = await fetch(url, { referrerPolicy: "no-referrer", credentials: "omit", signal: c.signal });
    if (r.status === 404) return {};
    if (!r.ok) return null;
    const data = await r.json();
    return data && typeof data === "object" && !Array.isArray(data) ? data : null;
  } finally { clearTimeout(timeout); }
}

const address = id => dataHost() + "/api/branding/" + sha256Prefix(id);
export async function suggestions(id) {
  const url = address(id);
  let entry = prefixes.get(url);
  if (!entry || entry.expires <= Date.now()) {
    const pending = limited(() => fetchPrefix(url)).then(async data => {
      if (data) return data;
      await new Promise(resolve => setTimeout(resolve, 750));
      return limited(() => fetchPrefix(url));
    });
    if (prefixes.size >= 400) prefixes.delete(prefixes.keys().next().value);
    entry = { pending, expires: Date.now() + 900000 };
    prefixes.set(url, entry);
  }
  const all = await entry.pending;
  if (!all && prefixes.get(url) === entry) prefixes.delete(url);
  return all?.[id];
}

export async function branding(id) { return pickBranding(await suggestions(id)); }

function restore(node) {
  const s = applied.get(node);
  if (!s) return;
  applied.delete(node);
  const { t, text, tooltip, img, src } = s;
  if (t) {
    t.textContent = text;
    if (tooltip == null) t.removeAttribute("title");
    else t.title = tooltip;
  }
  if (img) {
    if (s.referrer !== undefined) img.referrerPolicy = s.referrer;
    img.onerror = s.onerror;
    resetImage(node, img, src);
    img.classList?.remove("da-avatar", "da-blank");
  }
  s.button?.remove();
  s.frame?.remove();
  node.classList.remove?.("da-pending", "da-title-pending", "da-frame-pending", "da-active");
  node.style?.removeProperty("--da-lines");
  node.style?.removeProperty("--da-sat");
}
const idOf = node => node.dataset.vid || node.dataset.daVid || node.dataset.daThumb;
export function refreshDeArrow(id, invalidate = false) {
  if (invalidate && id) prefixes.delete(address(id));
  document.querySelectorAll(SEL).forEach(node => {
    if (!id || idOf(node) === id) { restore(node); want(node); }
  });
}
export function showingOriginal(id) { return original.has(id) !== settings.daOriginal; }
export function toggleOriginal(id) {
  if (original.has(id)) original.delete(id); else original.add(id);
  refreshDeArrow(id);
}

const previewPath = "/api/p/yt/dapreview?";
const frameQuery = (id, sec) => "v=" + id + "&t=" + (+sec.toFixed(3));
export function remoteThumb(id, sec, s = settings, watch = location.pathname === "/watch") {
  if (s.daService === "off" || (s.daService === "lists" && watch)) return null;
  const host = serverAddress(s.daThumbServer) || defaults.daThumbServer;
  if (host !== defaults.daThumbServer) return host + "/api/v1/getThumbnail?videoID=" + id + "&time=" + (+sec.toFixed(3));
  return (PUBLIC ? "/api/p/yt/dathumb?" : previewPath + "remote=1&") + frameQuery(id, sec);
}

// Decode off the page and discard stale results. Server frames must be at
// least 720p. Avatars and the three fixed YouTube frames have their own sizes.
async function serverFrame(node, state, url, kind = "frame") {
  if (!current(node, state)) return;
  // A cache miss followed by a local extraction is one replacement attempt.
  if (state.countedAttempt === undefined)
    state.countedAttempt = recordStat({ kind: "features", attempts: 1 });
  const frame = new Image();
  frame.className = "da-frame";
  frame.alt = "";
  if (url.startsWith("https:")) frame.referrerPolicy = "no-referrer";
  frame.src = url;
  await frame.decode();
  if (!current(node, state) || !frame.naturalWidth || !frame.naturalHeight) return;
  if (kind === "frame" && (frame.naturalWidth < 1280 || frame.naturalHeight < 720)) return;
  if (kind !== "avatar" && frame.naturalWidth <= 120) return; // unavailable YouTube frame
  if (kind === "avatar") frame.classList.add("da-avatar");
  // A detached JPEG can finish loading before the document's imgfx listener sees it.
  frame.classList.add("ld");
  state.frame = frame;
  state.img.after(frame);
  hideSlot(node, state.img, false);
  node.classList.remove?.("da-frame-pending");
  if (state.countedAttempt) recordStat({ kind: "features", images: 1 });
  return true;
}

function showImage(node, state, v, result) {
  const { img, src } = state;
  if (!img || !settings.dearrowThumbs) return;
  const set = (url, fallback, kind = "remote") => {
    if (settings.hideThumbs) {
      previews(() => serverFrame(node, state, url, kind)).then(ok => { if (!ok) fallback?.(); });
      return;
    }
    if (url.startsWith("https:")) img.referrerPolicy = "no-referrer";
    img.onerror = () => {
      if (!current(node, state)) return;
      img.onerror = state.onerror;
      img.classList?.remove("da-avatar");
      img.src = src;
      fallback?.();
    };
    img.src = url;
  };
  if (result.kind === "original") {
    if (!settings.hideThumbs && !settings.daNoAB && /^(hq|mq|sd|maxres)(?:default|\d+)_custom_\d+$/.test(node.dataset.daAb))
      set(thumb(v.id, node.dataset.daAb));
    return;
  }
  if (result.kind === "avatar") { img.classList.add("da-avatar"); set(v.avatar, null, "avatar"); return; }
  if (result.kind === "blank") { img.classList.add("da-blank"); return; }
  const pos = { start: 1, middle: 2, end: 3 }[result.kind];
  if (pos) { set(thumb(v.id, "hq" + pos)); return; }
  if (result.time == null) return;
  const query = frameQuery(v.id, result.time);
  const render = () => {
    if (!PUBLIC && current(node, state)) extractions(() => serverFrame(node, state, "/api/p/yt/daframe?" + query));
  };
  const url = remoteThumb(v.id, result.time, settings, globalThis.location?.pathname === "/watch");
  // Cached frames can pass slow extractions. A local-only lookup never opts in to the remote service.
  if (url?.startsWith(previewPath) || (!url && !PUBLIC && extractions.busy())) {
    previews(() => serverFrame(node, state, url || previewPath + query)).then(ok => { if (!ok) render(); });
  } else if (url) set(url, render);
  else render();
}

function compare(node, state, id) {
  if (!document.createElement || node.matches(".plp-it, [data-da-thumb]")) return;
  const button = document.createElement("button");
  button.className = "da-compare";
  button.textContent = showingOriginal(id) ? "DeArrow" : label("Originale", "Original");
  button.onclick = e => { e.preventDefault(); e.stopPropagation(); toggleOriginal(id); };
  state.button = button;
  if (node.dataset.daVid) node.after(button);
  else node.append(button);
}

async function want(node) {
  const id = idOf(node), ds = node.dataset;
  if (!settings.dearrow || ds.daOver || !/^[\w-]{11}$/.test(id || "") || applied.has(node)) return;
  const rule = ds.daChannel && local.get(channelKey(ds.daChannel), "");
  if (rule === "off" || (!settings.daTitles && !settings.dearrowThumbs)) return;
  const s = { ...settings, daTitles: settings.daTitles && rule !== "thumbs" && !ds.daThumb, dearrowThumbs: settings.dearrowThumbs && rule !== "titles" };
  if (!s.daTitles && !s.dearrowThumbs) return;
  const t = node.matches("[data-da-vid]") ? node : node.querySelector(".t");
  const img = node.querySelector(":scope > .th img");
  const state = { t, text: t?.textContent || "", tooltip: t?.getAttribute("title"), img, src: img?.getAttribute("src"), onerror: img?.onerror, referrer: img?.referrerPolicy, len: +ds.daLength };
  applied.set(node, state);
  if (showingOriginal(id)) { compare(node, state, id); return; }
  const v = { id, title: state.text, len: state.len, avatar: ds.daAvatar, live: ds.daType === "live", upcoming: ds.daType === "upcoming", short: ds.daType === "short" || node.classList.contains("short") };
  if (s.daHide && (s.daTitles || (img && s.dearrowThumbs))) {
    if (s.daTitles) node.classList.add?.("da-title-pending");
    if (s.dearrowThumbs) node.classList.add?.("da-frame-pending");
    node.classList.add?.("da-pending");
    setTimeout(() => { if (current(node, state)) node.classList.remove("da-pending"); }, 1600);
  }
  try {
    const data = (img && s.dearrowThumbs || s.daTitles && (s.daCrowd || s.daCasual)) ? await suggestions(id) : null;
    if (!current(node, state)) return;
    const vote = preferences() ? local.get(voteKey(id), {}) : {};
    let result = presentation(v, data, s, vote);
    if (s.dearrowThumbs) showImage(node, state, v, result);
    if (s.daTitles && s.daUntranslated && !result.custom) {
      const meta = await limited(() => api("/api/p/yt/dameta?kind=title&v=" + id, { quiet: true, ttl: 900000 }));
      if (!current(node, state)) return;
      if (meta?.title) result = presentation({ ...v, uploaded: meta.title }, data, s, vote);
    }
    node.classList.add?.("da-active");
    node.style?.setProperty("--da-lines", Math.min(6, Math.max(1, s.daLines)));
    node.style?.setProperty("--da-sat", (s.dearrowThumbs ? s.daSaturation : 100) + "%");
    if (t && result.text !== v.title && result.text !== t.textContent) {
      t.textContent = result.text;
      t.title = $t("원래 제목: {0}", v.title);
      recordStat({ kind: "features", titles: 1 });
    }
    if (s.daAlways || original.has(id) || s.daOriginal || result.text !== v.title || (img && (result.kind !== "original" || s.daSaturation !== 100))) compare(node, state, id);
  } catch { if (current(node, state)) restore(node); }
  finally {
    if (applied.get(node) === state) {
      node.classList.remove?.("da-pending");
      if (!node.isConnected) restore(node);
    }
  }
}

export function initDeArrow() {
  const appearance = () => document.documentElement.classList?.toggle("da-always", settings.daAlways || settings.daOriginal);
  appearance();
  const observer = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver(entries => {
    for (const e of entries) if (e.isIntersecting) { observer.unobserve(e.target); want(e.target); }
  }, { rootMargin: "250px" });
  const enqueue = node => {
    if (!applied.has(node)) {
      const img = node.querySelector(":scope > .th img");
      if (img && !!img.hidden !== !!settings.hideThumbs) resetImage(node, img, img.getAttribute("src"));
    }
    if (observer && !node.dataset.daVid) observer.observe(node);
    else want(node);
  };
  const scan = root => {
    if (root.matches?.(SEL)) enqueue(root);
    root.querySelectorAll?.(SEL).forEach(enqueue);
  };
  addEventListener("settings", ({ detail }) => {
    if (!/^(dearrow|hideThumbs|da[A-Z])/.test(detail)) return;
    appearance();
    if (detail === "daOriginal") original.clear();
    document.querySelectorAll(SEL).forEach(node => {
      restore(node);
      delete node.dataset.daOver;
      enqueue(node);
    });
  });
  new MutationObserver(ms => {
    for (const m of ms) {
      for (const n of m.removedNodes) if (n.nodeType === 1 && !n.isConnected) {
        const forget = node => { observer?.unobserve(node); restore(node); };
        if (n.matches?.(SEL)) forget(n);
        n.querySelectorAll?.(SEL).forEach(forget);
      }
      for (const n of m.addedNodes) if (n.nodeType === 1) scan(n);
    }
  }).observe(document.body, { childList: true, subtree: true });
  for (const event of ["pointerover", "pointerout"]) document.addEventListener?.(event, e => {
    if (event === "pointerover" && (!settings.dearrow || !settings.daHover || e.pointerType !== "mouse")) return;
    const node = e.target.closest?.(SEL);
    if (!node || node.contains(e.relatedTarget) || showingOriginal(idOf(node))) return;
    if (event === "pointerover") { restore(node); node.dataset.daOver = "1"; }
    else if (node.dataset.daOver) { delete node.dataset.daOver; want(node); }
  });
  addEventListener("keydown", e => {
    if (e.ctrlKey && e.shiftKey && e.altKey && e.code === "KeyE" && !e.repeat) {
      e.preventDefault();
      settings.dearrow = !settings.dearrow;
    }
  });
  scan(document.body);
}
