import { ShortPreloads } from "./shorts-preload.js";

const LIMIT = 2;
const SETTLE_MS = 220;
const HOVER_MS = 350;
const KEEP_MS = 30000;
const REGULAR = '.card[data-vid]:not(.short):not(.pl):not([data-da-type="short"]):not([data-da-type="live"]):not([data-da-type="upcoming"])';

// The Home feed already supplies the ranking. Preserve its order and avoid
// thumbnails obscured by the sticky header, menus or an off-screen refresh.
export function visibleVideos(doc, width, height) {
  const ids = [];
  for (const card of doc.querySelectorAll(`#page [data-ctx="home"] ${REGULAR}.grid`)) {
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

export function installVideoPreloads({ player, videoInfo, kept, settings, incognito, tv, isHome }) {
  const allowed = () => !document.hidden && !settings.dataSaver && !navigator.connection?.saveData &&
    navigator.onLine !== false && !incognito.on && player.canPrepareDash() &&
    player.mode !== "shorts" && !player.attempt?.finishStartup;
  const queue = player.hoverPreloads = new ShortPreloads(async id => {
    const [info, saved] = await Promise.all([videoInfo(id), kept()]);
    return allowed() && !saved[id] ? info : null;
  });
  let settle, hover, expiry, generation = 0;
  let predicted = [];
  function clear() {
    generation++;
    clearTimeout(settle);
    clearTimeout(hover);
    clearTimeout(expiry);
    predicted = [];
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
  function schedule() {
    clearTimeout(settle);
    if (!isHome() || tv || !allowed() || player.info) return;
    settle = setTimeout(() => {
      if (!isHome() || !allowed() || player.info) return;
      const ids = visibleVideos(document, innerWidth, innerHeight);
      if (ids.join() === predicted.join()) return;
      predicted = ids;
      warm(ids);
    }, SETTLE_MS);
  }
  const observer = new MutationObserver(schedule);
  window.addEventListener("routed", () => {
    observer.disconnect();
    clearTimeout(settle);
    clearTimeout(hover);
    predicted = [];
    if (isHome() && !tv) {
      observer.observe(document.querySelector("#page"), {
        childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"],
      });
      schedule();
    } else if (location.pathname !== "/watch") clear();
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
    const next = [id, ...predicted.filter(other => other !== id)].slice(0, LIMIT);
    warm(next);
  }
  document.addEventListener("pointerover", e => {
    if (e.pointerType !== "mouse" || !allowed()) return;
    const th = e.target.closest(`${REGULAR} .th`);
    if (!th || th.contains(e.relatedTarget)) return;
    const id = th.closest("[data-vid]").dataset.vid;
    if (player.info?.videoId === id || queue.entries.has(id)) return;
    clearTimeout(hover);
    hover = setTimeout(() => { if (th.isConnected && allowed()) prioritize(id); }, HOVER_MS);
  });
  document.addEventListener("pointerout", e => {
    const th = e.target.closest(".card .th");
    if (th && !th.contains(e.relatedTarget)) clearTimeout(hover);
  });
  document.addEventListener("pointerdown", e => {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || !allowed()) return;
    const link = e.target.closest(`${REGULAR} a[href^="/watch?"]`);
    if (!link) return;
    clearTimeout(hover);
    const id = link.closest("[data-vid]").dataset.vid;
    if (player.info?.videoId !== id) prioritize(id);
  }, { capture: true, passive: true });
}
