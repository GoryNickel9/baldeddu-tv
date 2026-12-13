import { sha256Hex } from "./sha256.js";
import { linkHomePlayback, randomId, recordStat, statsEnabled } from "./stats-events.js";

const sources = new Set(["subscriptions", "related", "interests", "discovery", "explore", "trending", "shorts"]);
const origin = new Map([
  ["sub", "subscriptions"], ["old", "subscriptions"], ["rel", "related"], ["reel", "related"],
  ["near", "discovery"], ["kw", "interests"], ["chan", "interests"], ["trend", "trending"], ["pop", "trending"], ["new", "explore"],
]);
const cardSelector = ".card[data-vid], .h2-ci[data-id]";
const eligibleRatio = 0.5;
const dwell = 1000;
const openWindow = 20 * 60000;
const foreground = () => !document.hidden && document.hasFocus();

export function homeSource(video, fallback = "unknown") {
  return sources.has(video?.mixSource) ? video.mixSource :
    origin.get(video?.src) || origin.get(video?.why) || fallback;
}

// Each rendered placement gets a token. The server alone deduplicates across devices.
// Neither group names nor raw video IDs enter the statistics queue.
export function observeHomeStats(root, videos, account, cleanup, surface) {
  if (!account || typeof IntersectionObserver === "undefined") return;
  const timers = new Map(), visible = new Set();
  let shown = new WeakMap(), disposed = false;
  const cancel = card => {
    clearTimeout(timers.get(card));
    timers.delete(card);
  };
  function placement(card) {
    if (card.dataset.id) return {source: "continue", format: "video", surface};
    const video = videos.get(card.dataset.vid);
    if (card.closest(".shorts-shelf")) return {
      source: homeSource(videos.get("short:" + card.dataset.vid), "shorts"), format: "shorts", surface: "shorts",
    };
    const source = surface === "recent" || surface === "group" ? "subscriptions" :
      surface === "discover" ? "trending" : homeSource(video);
    return {source, surface, format: video?.live ? "live" : "video"};
  }
  function count(card) {
    const timer = timers.get(card);
    // Drain queued exits before committing a timer at the threshold.
    observe(io.takeRecords());
    if (!timer || timers.get(card) !== timer) return;
    cancel(card);
    const id = card.dataset.vid || card.dataset.id;
    if (!id || disposed || !visible.has(card) || !foreground() ||
        !card.isConnected || !statsEnabled() || shown.has(card)) return;
    const context = placement(card);
    let position = 0;
    for (const other of root.querySelectorAll(cardSelector)) {
      if (!other.hidden && !!other.dataset.id === !!card.dataset.id &&
          !!other.closest(".shorts-shelf") === (context.surface === "shorts")) position++;
      if (other === card) break;
    }
    if (position < 1 || position > 100000) return;
    const impression = randomId();
    if (recordStat({kind: "home", shown: 1, impression, item: sha256Hex(account + ":" + id),
      ...context, position, algorithm: "v1", platform: "web"})) shown.set(card, {impression, id, at: performance.now()});
  }
  function arm(card) {
    if (!disposed && foreground() && statsEnabled() && !timers.has(card) && !shown.has(card))
      timers.set(card, setTimeout(() => count(card), dwell));
  }
  function leave(card) {
    shown.delete(card);
    visible.delete(card);
    cancel(card);
  }
  function observe(entries) {
    for (const {target, isIntersecting, intersectionRatio} of entries) {
      if (!isIntersecting || intersectionRatio < eligibleRatio) leave(target);
      else { visible.add(target); arm(target); }
    }
  }
  const io = new IntersectionObserver(observe, { threshold: eligibleRatio });
  const visit = (node, fn) => {
    if (node.matches?.(cardSelector)) fn(node);
    node.querySelectorAll?.(cardSelector).forEach(fn);
  };
  const changes = new MutationObserver(records => {
    for (const row of records) {
      for (const n of row.removedNodes) visit(n, card => { leave(card); io.unobserve(card); });
      for (const n of row.addedNodes) visit(n, card => io.observe(card));
    }
  });
  visit(root, card => io.observe(card));
  changes.observe(root, {childList: true, subtree: true});
  function resetTimers() {
    shown = new WeakMap();
    for (const card of visible) { cancel(card); arm(card); }
  }
  function open(event) {
    if (!foreground() || (event.button !== 0 && event.button !== 1)) return;
    const card = event.target.closest('a[href^="/watch?"], a[href^="/shorts/"]')?.closest(cardSelector);
    observe(io.takeRecords());
    const entry = shown.get(card);
    if (!entry || entry.opened || !card.isConnected || performance.now() - entry.at >= openWindow) return;
    if (!recordStat({kind: "home", opened: 1, impression: entry.impression})) return;
    entry.opened = true;
    if (!event.button && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey)
      linkHomePlayback(entry.id, entry.impression);
  }
  root.addEventListener("click", open, true);
  root.addEventListener("auxclick", open, true);
  document.addEventListener("visibilitychange", resetTimers);
  document.addEventListener("stats-consent", resetTimers);
  window.addEventListener("incognito-change", resetTimers);
  window.addEventListener("blur", resetTimers);
  window.addEventListener("focus", resetTimers);
  cleanup.push(() => {
    disposed = true;
    changes.disconnect();
    io.disconnect();
    timers.forEach(clearTimeout);
    visible.clear();
    root.removeEventListener("click", open, true);
    root.removeEventListener("auxclick", open, true);
    document.removeEventListener("visibilitychange", resetTimers);
    document.removeEventListener("stats-consent", resetTimers);
    window.removeEventListener("incognito-change", resetTimers);
    window.removeEventListener("blur", resetTimers);
    window.removeEventListener("focus", resetTimers);
  });
}
