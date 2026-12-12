// Account statistics are independent of recommendation learning. Keep recent
// IDs in this tab only, bounded across Home refreshes. Never include them in an event.
const recent = new Set();
const sources = new Set(["subscriptions", "related", "interests", "discovery", "explore"]);
const cardSelector = ".card[data-vid]";

export function observeHomeStats(root, videos, report, cleanup, fallbackSource = "") {
  const shown = new Set(), opened = new Set(), timers = new Map(), visible = new Set();
  const cancel = card => {
    clearTimeout(timers.get(card));
    timers.delete(card);
  };
  function count(card, clicked) {
    cancel(card);
    const id = card.dataset.vid;
    if (!id || document.hidden || !card.isConnected || opened.has(id) || card.closest?.(".shorts-shelf")) return;
    const event = { kind: "home" };
    if (!shown.has(id)) {
      const video = videos.get(id);
      event.shown = 1;
      if (recent.has(id) || video?.recReason?.ignored > 0) event.repeat = 1;
      const source = video?.mixSource || fallbackSource;
      if (sources.has(source)) event.source = source;
    }
    if (clicked) event.opened = 1;
    if (!event.shown && !clicked) return;
    if (!report(event)) return; // collection disabled or private browsing
    if (clicked) opened.add(id);
    shown.add(id);
    recent.delete(id);
    recent.add(id);
    if (recent.size > 1000) recent.delete(recent.values().next().value);
  }
  function arm(card) {
    if (!document.hidden && !timers.has(card) && !shown.has(card.dataset.vid))
      timers.set(card, setTimeout(() => count(card, false), 1500));
  }
  function leave(card) {
    visible.delete(card);
    cancel(card);
  }
  const io = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver(entries => {
    for (const {target, isIntersecting, intersectionRatio} of entries) {
      if (!isIntersecting || intersectionRatio < 0.6) leave(target);
      else { visible.add(target); arm(target); }
    }
  }, { threshold: 0.6 });
  const visit = (node, fn) => {
    if (node.matches?.(cardSelector)) fn(node);
    node.querySelectorAll?.(cardSelector).forEach(fn);
  };
  const changes = io && new MutationObserver(records => {
    for (const row of records) {
      for (const n of row.removedNodes) visit(n, card => { leave(card); io.unobserve(card); });
      for (const n of row.addedNodes) visit(n, card => io.observe(card));
    }
  });
  if (io) {
    visit(root, card => io.observe(card));
    changes.observe(root, {childList: true, subtree: true});
  }
  function resetTimers() {
    for (const card of visible) { cancel(card); arm(card); }
  }
  function open(event) {
    if (event.button !== 0 && event.button !== 1) return;
    const card = event.target.closest('a[href^="/watch?"], a[href^="/shorts/"]')?.closest(cardSelector);
    if (card) count(card, true);
  }
  root.addEventListener("click", open, true);
  root.addEventListener("auxclick", open, true);
  document.addEventListener("visibilitychange", resetTimers);
  window.addEventListener("incognito-change", resetTimers);
  cleanup.push(() => {
    changes?.disconnect();
    io?.disconnect();
    timers.forEach(clearTimeout);
    root.removeEventListener("click", open, true);
    root.removeEventListener("auxclick", open, true);
    document.removeEventListener("visibilitychange", resetTimers);
    window.removeEventListener("incognito-change", resetTimers);
  });
}
