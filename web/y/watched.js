// Pure watched-state and position-cache helpers shared by the web UI and browser-local library.
export const WATCHED_RATIO = 0.93;

// Match Android's resumeSecond. A watched badge and the Home cutoff have separate rules.
export function resumeSecond(position, fallbackLength = 0) {
  const [seconds, savedLength] = Array.isArray(position) ? position : [];
  const duration = Number(savedLength || fallbackLength || 0);
  return Number.isSafeInteger(seconds) && seconds >= 10 && Number.isFinite(duration) &&
    (duration === 0 || seconds <= duration - 15) ? seconds : 0;
}

export const MAX_RELATED_VIDEOS = 50;

// Count distinct videos after visibility filtering, across all pages of one watch view.
export function takeRelated(videos, currentId, shown) {
  const page = [];
  for (const video of videos) {
    if (shown.size >= MAX_RELATED_VIDEOS) break;
    if (!video.id || video.id === currentId || shown.has(video.id)) continue;
    shown.add(video.id);
    page.push(video);
  }
  return page;
}

export function isWatchedPos(p) {
  if (!Array.isArray(p) || p.length < 2) return false;
  const t = +p[0] || 0;
  const len = +p[1] || 0;
  return len > 0 && t / len >= WATCHED_RATIO;
}

export function progressFraction(p) {
  if (!Array.isArray(p) || p.length < 2) return 0;
  const t = +p[0] || 0;
  const len = +p[1] || 0;
  if (len <= 0) return 0;
  const f = t / len;
  return f >= WATCHED_RATIO ? 1 : Math.max(0, Math.min(1, f));
}

export function isVideoWatched(pos, inHist = false) {
  if (Array.isArray(pos) && pos.length >= 2 && (+pos[1] || 0) > 0) return isWatchedPos(pos);
  return !!inHist;
}

// History is independent of the current seek point. Partial plays can still resume
// in Continue. The 93% badge and Shorts keep their own semantics.
export function excludedFromRecommendations(pos, inHist, short = false) {
  if (short) return isVideoWatched(pos, inHist);
  return inHist || (Array.isArray(pos) && +pos[1] > 0 && +pos[0] / +pos[1] >= 0.9);
}

export function unseenHomeItems(items, history, getPos, shorts = false) {
  return items.filter((v) => v.pl || !excludedFromRecommendations(getPos(v.id), history.has(v.id), shorts || v.short));
}

export function nextRelated(videos, currentId, session, watched) {
  return videos.find((v) => v.id !== currentId && !v.live && !v.upcoming && !session.has(v.id) && !watched(v.id));
}

export function resolveWatchedLength(meta, oldHist, oldPos) {
  const metaLen = meta && +meta.len > 0 ? Math.floor(+meta.len) : 0;
  const histLen = oldHist && +oldHist.len > 0 ? Math.floor(+oldHist.len) : 0;
  const oldPosLen = Array.isArray(oldPos) && oldPos.length >= 2 && +oldPos[1] > 1 ? Math.floor(+oldPos[1]) : 0;
  const len = metaLen || histLen || oldPosLen || 0;
  return { len, posLen: len > 0 ? len : 1 };
}

export function mergeHistoryMeta(oldHist, meta, vid, now) {
  const h = { ...(oldHist || {}) };
  for (const [k, v] of Object.entries(meta || {})) {
    if (k === "title" || k === "author" || k === "authorId") {
      if (v || !h[k]) h[k] = v;
    } else if (k === "len" || k === "published" || k === "views") {
      if ((+v || 0) > 0 || !h[k]) h[k] = v;
    } else if (k === "live") {
      if (v) h.live = true;
    } else {
      h[k] = v;
    }
  }
  h.id = vid;
  h.at = now;
  return h;
}

export function createPosStore() {
  const cache = new Map();
  const itemGen = new Map();
  let clearGen = 0;

  const genOf = (id) => itemGen.get(id) || 0;
  const bump = (id) => { itemGen.set(id, genOf(id) + 1); };

  return {
    has: (id) => cache.has(id),
    get: (id) => cache.get(id),
    token: (id) => ({ clearGen, itemGen: genOf(id) }),
    applyFetched(id, pos, tok) {
      if (!tok || tok.clearGen !== clearGen || genOf(id) !== tok.itemGen) return false;
      cache.set(id, pos || null);
      return true;
    },
    set(id, pos) {
      bump(id);
      cache.set(id, pos || null);
    },
    drop(id) {
      if (id) {
        bump(id);
        cache.set(id, null);
      } else {
        clearGen += 1;
        cache.clear();
      }
    },
    clear(id) {
      if (id) {
        bump(id);
        cache.set(id, null);
      } else {
        clearGen += 1;
        cache.clear();
      }
    },
  };
}
