import { ShortPreloads } from "./shorts-preload.js";

const LIMIT = 2;
const SETTLE_MS = 220;
// Let an explicit choice win before spending bandwidth on two playlist rows.
const PLAYLIST_SETTLE_MS = 500;
const HOVER_MS = 200;
const KEEP_MS = 30000;
const REGULAR = '.card[data-vid]:not(.short):not(.pl):not([data-da-type="short"]):not([data-da-type="live"]):not([data-da-type="upcoming"])';

// DeArrow may hide the thumbnail entirely. The title and the watch
// panel's playlist link are equally valid targets, unlike the channel link.
const VIDEO_LINK = `${REGULAR} a[href^="/watch?"], .plp-it[data-vid][href^="/watch?"]`;

// Home and playlist pages already supply the order. Avoid
// thumbnails obscured by the sticky header, menus or an off-screen refresh.
export function visibleVideos(doc, width, height, playlist = false) {
  const ids = [];
  const selector = playlist ? `#page .plrow ${REGULAR}.row` : `#page [data-ctx="home"] ${REGULAR}.grid`;
  for (const card of doc.querySelectorAll(selector)) {
    // DeArrow can hide the original thumbnail while keeping the title visible.
    const th = card.querySelector(".th:not([hidden])") || card.querySelector("a.t");
    if (!th) continue;
    const id = card.dataset.vid;
    if (ids.includes(id)) continue;
    const box = th.getBoundingClientRect();
    const x = box.left + box.width / 2, y = box.top + box.height / 2;
    if (!box.width || !box.height || x < 0 || y < 0 || x >= width || y >= height) continue;
    if (!th.contains(doc.elementFromPoint(x, y))) continue;
    ids.push(id);
    if (ids.length === LIMIT) break;
  }
  return ids;
}

export function installVideoPreloads({ player, videoInfo, kept, settings, incognito, tv, isHome, isPlaylist = () => false }) {
  const allowed = () => !document.hidden && !settings.dataSaver && !navigator.connection?.saveData &&
    navigator.onLine !== false && !incognito.on && player.canPrepareDash() &&
    player.mode !== "shorts" && !player.attempt?.finishStartup;
  const queue = player.hoverPreloads = new ShortPreloads(async id => {
    const [info, saved] = await Promise.all([videoInfo(id), kept()]);
    return allowed() && !saved[id] ? info : null;
  });
  let settle, hover, expiry, generation = 0;
  let predicted = [], pointed = null;
  function clear() {
    generation++;
    clearTimeout(settle);
    clearTimeout(hover);
    clearTimeout(expiry);
    predicted = [];
    pointed = null;
    queue.clear();
  }
  async function warm(ids) {
    const request = ++generation;
    queue.retain(ids);
    if (!ids.length || !allowed()) return;
    // Share inflight requests with both the hover preview and the watch route.
    if (!player.sp) for (const id of ids) videoInfo(id).catch(() => {});
    try { await player.init(); } catch { return; }
    if (request !== generation || !allowed()) return;
    queue.warm(player.sp, ids, player.capHeight(), LIMIT, settings.audioLang);
    clearTimeout(expiry);
    expiry = setTimeout(clear, KEEP_MS);
  }
  const canPredict = () => (isHome() || isPlaylist()) && !tv && allowed() && !player.info;
  function schedule() {
    clearTimeout(settle);
    if (!canPredict()) return;
    settle = setTimeout(() => {
      if (!canPredict() || pointed?.isConnected) return;
      const ids = visibleVideos(document, innerWidth, innerHeight, isPlaylist());
      if (ids.join() === predicted.join()) return;
      predicted = ids;
      warm(ids);
    }, isPlaylist() ? PLAYLIST_SETTLE_MS : SETTLE_MS);
  }
  const observer = new MutationObserver(schedule);
  // A slow page can finish rendering after the pointer is already on a
  // playable link. Release the previous page before new links are inserted.
  window.addEventListener("routing", () => {
    observer.disconnect();
    clearTimeout(settle);
    clearTimeout(hover);
    pointed = null;
    predicted = [];
    if (location.pathname !== "/watch") clear();
  });
  window.addEventListener("routed", () => {
    if ((isHome() || isPlaylist()) && !tv) {
      observer.observe(document.querySelector("#page"), {
        childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"],
      });
      schedule();
    }
  });
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule);
  document.addEventListener("visibilitychange", () => document.hidden ? clear() : schedule());
  window.addEventListener("incognito-change", clear);
  window.addEventListener("offline", clear);
  window.addEventListener("settings", e => {
    if (["dataSaver", "quality", "audioLang"].includes(e.detail)) {
      clear();
      schedule();
    }
  });
  navigator.connection?.addEventListener?.("change", () => {
    if (navigator.connection.saveData) clear();
  });
  function prioritize(id) {
    clearTimeout(settle);
    if (queue.entries.get(id)?.state === "ready") return;
    warm([id, ...predicted.filter(other => other !== id)].slice(0, LIMIT));
  }
  document.addEventListener("pointerover", e => {
    if (e.pointerType !== "mouse" || !allowed()) return;
    const link = e.target.closest(VIDEO_LINK);
    if (!link || link.contains(e.relatedTarget)) return;
    const id = link.closest("[data-vid]").dataset.vid;
    if (player.info?.videoId === id) return;
    clearTimeout(hover);
    hover = setTimeout(() => {
      if (!link.isConnected || !allowed()) return;
      pointed = link;
      prioritize(id);
    }, HOVER_MS);
  });
  document.addEventListener("pointerout", e => {
    const link = e.target.closest(VIDEO_LINK);
    if (!link || link.contains(e.relatedTarget)) return;
    clearTimeout(hover);
    pointed = null;
  });
  document.addEventListener("pointerdown", e => {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || !allowed()) return;
    const link = e.target.closest(VIDEO_LINK);
    if (!link) return;
    clearTimeout(hover);
    const id = link.closest("[data-vid]").dataset.vid;
    if (player.info?.videoId !== id) prioritize(id);
  }, { capture: true, passive: true });
}
