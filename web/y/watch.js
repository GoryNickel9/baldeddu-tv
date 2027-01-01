import { recordStat } from "./stats-events.js";
import { relayed } from "./avatars.js";
import { trackHints } from "./personal.js";
import { isShortVideo, isRegularVideo, mediaFlags, isVideoItem } from "./media-kind.js";
import { thumbSlot } from "./dearrow.js";
// Watch page, Shorts, mini player
import { $, $$, el, esc, icon, api, lib, settings, toast, fmtTime, fmtViews, fmtCount, ago, epoch, exactTime, thumb, normVideo, metaOf, pickThumb, fmtSubs, safeHtml, linkify, parseT, copy, PUBLIC, siteName, incognito, kept } from "./util.js";
import { videoInfo, videoInfoFast, prefetch, player, state, card, norm, remember, known, fillProgress, infinite, avatar, subBtn, navigate, videoMenu, shareDialog, saveDialog, downloadDialog, keysDialog, setList, inList, queue, setPosCache, hasPos, ensurePos, posToken, applyPosFetched, getPos, isWatched, setWatched, onWatchedChange, pageCleanup, popup, syncWatchedMenuItem, mi } from "./core.js";
import { WATCHED_RATIO, nextRelated, MAX_RELATED_VIDEOS, takeRelated, resumeSecond } from "./watched.js";
import { loadPlaylist, plFill, plTotal, unseenFilter } from "./pages.js";
import { capText, TV_DEVICE } from "./player.js";
import { ShortPreloads, ShortLookahead, MAX_SHORTS_AHEAD } from "./shorts-preload.js";
import { $t, LANG, LOCALE, REGION } from "./i18n.js";
import { recOn, recTick, recDoneOnHide } from "./homerec.js";
import { videoAspect } from "./video-aspect.js";
import { playingIndex, updateSavedList, savedListKey } from "./playlist-edit.js";
import { fillDurations, playlistTime, videoSeconds } from "./playlist-duration.js";
import { savedLists } from "./core.js";

let stopWatchingList;

// A failed full response must not beat a usable fast response (or vice versa).
async function firstVideoInfo(full, id) {
  try {
    return await Promise.any([full, videoInfoFast(id)]);
  } catch (error) {
    throw error.errors?.[0] || error;
  }
}

const W = {
  id: null, info: null, full: null, v: null,        // now playing
  vote: "",                             // its like / dislike: "likes" | "dislikes" | ""
  pl: null, plIndex: 0, plWait: false,  // playlist context (plWait, plLink, plSeq, plEnded: placeInList)
  plLink: 0, plSeq: 0, plEnded: null,
  related: [],
  relSeq: 0,
  sentMeta: false,
  lastSentSecond: null,
  lastSave: 0,
  unwatchedAt: null,
  watchedLocked: false, shortReady: false,
  watchedSession: new Set(),
  sigId: null, sigT: 0, sigAt: 0, sigSent: false, sigOn: false,   // this viewing, for the account's recommendations
};
export const watchState = W;

function applyActiveWatchedGuard(id, on) {
  if (W.id && id && W.id !== id && W.related.some((v) => v.id === id)) {
    if (on) W.related = W.related.filter(v => v.id !== id);
    player.next = nextItem()?.v || null;
    player.setIcons();
    if (player.mode === "mini") syncMiniBtns();
  }
  if (!W.id || (id && W.id !== id)) return;
  W.sentMeta = false;
  W.watchedLocked = on;
  W.unwatchedAt = on ? null : Math.floor(player.video.currentTime || 0);
  if (on) W.watchedSession.add(W.id);
  else W.watchedSession.delete(W.id);
}
onWatchedChange(applyActiveWatchedGuard);

// ---------------------------------------------------------------- saving progress (resume + history)
function saveProgress(force) {
  const v = player.video;
  if (!W.id || !W.v || player.live || player.info?.videoId !== W.id || W.v.id !== W.id || incognito.on) return;
  const short = player.mode === "shorts";
  // A pause during a source change still belongs to the previous slide.
  if (short && (!W.shortReady || isWatched(W.id))) return;
  const now = Date.now();
  if (!force && now - W.lastSave < 9000) return;
  const len = Math.floor(v.duration || W.v.len || 0);
  // Looping Shorts have no ended event. Do not let the next lap undo completion.
  const complete = short && len > 0 && v.duration > 0 && v.currentTime / v.duration >= WATCHED_RATIO;
  const t = complete ? len : Math.floor(v.currentTime);
  if (W.watchedLocked) return;
  if (W.unwatchedAt != null) {
    if (force === "beacon" || Math.abs(t - W.unwatchedAt) < 3) return;
    W.unwatchedAt = null;
  }
  W.lastSave = now;
  if (t < 3 && !W.sentMeta && !complete) return;
  // A paused tab closing later must not rewind the device that has taken over.
  if (W.sentMeta && W.lastSentSecond === t) return;
  W.lastSentSecond = t;
  if (complete) W.watchedLocked = true;
  setPosCache(W.id, t, len);
  // Every progress write can recreate a missing history entry, even if an
  // earlier keepalive request was dropped while switching pages.
  const body = { id: W.id, t, len, meta: metaOf(W.v) };
  W.sentMeta = true;
  const data = JSON.stringify(body);
  if (PUBLIC) return lib("pos", { method: "POST", body }).catch(() => { });   // public instance: saved in this browser
  if (force === "beacon" && navigator.sendBeacon?.("/api/p/yt/pos", new Blob([data], { type: "application/json" }))) return;
  const retry = () => { if (W.id === body.id && W.lastSentSecond === t) W.sentMeta = false; };
  fetch("/api/p/yt/pos", { method: "POST", headers: { "Content-Type": "application/json" }, body: data, credentials: "same-origin", keepalive: true })
    .then(r => { if (!r.ok) retry(); }, retry);
}
addEventListener("pagehide", () => saveProgress("beacon"));
document.addEventListener("visibilitychange", () => { if (document.hidden) saveProgress("beacon"); });
player.on.progress = (force) => saveProgress(force);

// ---------------------------------------------------------------- what a regular video tells the recommendations (#267)
// one signal per viewing, sent only when the account switched on "Personal recommendations" on this server.
// Nothing is taken from the saved positions; Shorts send their own (shorts())
let sigLast = 0;
player.video.addEventListener("timeupdate", () => {
  const t = player.video.currentTime, dt = t - sigLast;
  sigLast = t;
  if (player.mode === "shorts" || player.live || !W.sigId || player.info?.videoId !== W.sigId) return;
  recTick(W, recOn(state.lib.rec), dt, Date.now());
});
function flushRecSig(beacon) {
  const rec = state.lib.rec, id = W.id, info = W.info || {};
  if (PUBLIC || incognito.on || !recOn(rec) || !W.sigOn || W.sigSent || !id || W.sigId !== id || !/^[\w-]{11}$/.test(id)) return;
  if (info.liveNow || info.isUpcoming || !isRegularVideo(W.v) || !isRegularVideo(info)) return;
  const liked = inList("likes", id), disliked = inList("dislikes", id);
  if (W.sigT < 1 && !liked && !disliked) return;
  W.sigSent = true;
  const body = {
    ...(rec?.separateProfiles ? { audioTracks: trackHints(player, id) } : {}),
    kind: "long", ev: `${id}:${W.sigAt}`, at: Math.floor(W.sigAt / 1000), id, authorId: info.authorId || "", author: info.author || "", title: info.title || "",
    keywords: (Array.isArray(info.keywords) ? info.keywords : []).slice(0, 15), genre: info.genre || "", watched: Math.round(W.sigT),
    len: info.lengthSeconds || 0, liked, disliked,
    ensureHistory: !W.watchedLocked && W.unwatchedAt == null && W.sigT >= 3,
  };
  if (beacon && navigator.sendBeacon) navigator.sendBeacon("/api/p/yt/rec/sig", new Blob([JSON.stringify(body)], { type: "application/json" }));
  else lib("rec/sig", { method: "POST", quiet: true, body }).catch(() => { });
}
addEventListener("pagehide", () => flushRecSig(true));
// a tab in the background may still be playing, and a paused one may be watched on later: only an ended video is
// done here. Otherwise pagehide, the end, the next video or closing the player send it (a discarded tab sends nothing)
document.addEventListener("visibilitychange", () => { if (document.hidden && recDoneOnHide(player.video)) flushRecSig(true); });

// ---------------------------------------------------------------- next / previous
function nextItem() {
  if (W.plWait) return null;    // not yet found in its list (placeInList): which one comes next isn't known yet
  let at = playingIndex(W);
  if (W.pl?.id === "QUEUE") {   // "Play next" or "Add to queue" may have changed the queue while this video played
    W.pl.videos = queue.get().map(normVideo);
    const i = W.pl.videos.findIndex((x) => x.id === W.id);
    if (i >= 0) W.plIndex = at = i;
    else at = -1;               // this video isn't in the queue (any more): all of it is still to come
  }
  if (W.pl && W.pl.videos.length) {
    const shuffle = sessionStorage.getItem("yt.shuffle") === W.pl.id;
    const pn = W.pl.id === "QUEUE" ? sessionStorage.getItem("yt.queueNext") : null, p = pn ? W.pl.videos.findIndex((x) => x.id === pn) : -1;
    let i;
    if (shuffle && p >= 0 && p !== at) i = p;   // "Play next" plays next, shuffled or not
    else if (shuffle) { const left = W.pl.videos.map((_, k) => k).filter((k) => k !== at && !W.watchedSession.has(W.pl.videos[k].id)); i = left.length ? left[Math.floor(Math.random() * left.length)] : -1; }
    else i = at < 0 && savedListKey(W.pl) ? W.plIndex : at + 1;
    // repeat: back to the first one at the list's real end, not while a long playlist has pages more (player.on.ended waits)
    if (i >= W.pl.videos.length && sessionStorage.getItem("yt.plloop") === W.pl.id && !W.pl.next) i = 0;
    if (i >= 0 && i < W.pl.videos.length) return { v: W.pl.videos[i], href: `/watch?v=${W.pl.videos[i].id}&list=${encodeURIComponent(W.pl.id)}&index=${i + 1}` };
    return null;
  }
  if (savedListKey(W.pl)) return null; // the last item was removed
  const q = queue.get();
  if (q.length) {
    const i = q.findIndex((x) => x.id === W.id);
    if (i + 1 < q.length) return { v: normVideo(q[i + 1]), href: `/watch?v=${q[i + 1].id}&list=QUEUE&index=${i + 2}` };
  }
  if (settings.calm || settings.hideRelated) return null;   // calm mode: nothing queues itself up after a video
  const v = nextRelated(W.related, W.id, W.watchedSession, isWatched);
  return v ? { v, href: `/watch?v=${v.id}` } : null;
}
function prevItem() {
  if (W.pl && W.plIndex > 0 && !W.plWait) { const i = W.plIndex - 1; return `/watch?v=${W.pl.videos[i].id}&list=${encodeURIComponent(W.pl.id)}&index=${i + 1}`; }
  return null;
}
player.on.next = () => { const n = nextItem(); if (n) goWatch(n.href); };
player.on.prev = () => {
  if (player.video.currentTime > 3) return player.seek(0);
  const p = prevItem();
  if (p) goWatch(p);
};
player.on.ended = () => {
  W.watchedSession.add(W.id);
  saveProgress(true);
  flushRecSig();
  // its place in the list not found yet, or the next one's page still coming: on to it when it's there (placeInList)
  if (W.plWait || (W.pl?.more && W.pl.next && !nextItem())) {
    W.plEnded = W.id;
    if (!W.plWait) W.pl.more().catch(() => { });   // the next page again, in case it failed before ("plmore" goes on)
    return;
  }
  const n = nextItem();
  if (!n) return;
  const inList = !!W.pl || (queue.get().length && queue.get().some((x) => x.id === W.id));
  if (inList) return goWatch(n.href);               // in a playlist: just the next item
  if (!settings.autoplay) return;
  player.showEnd(n.v, 8, () => { const next = nextItem(); if (next) goWatch(next.href); });
};
player.on.reload = async (id, t) => {
  if (!id || W.id !== id) return;
  const requestedAt = performance.now();
  const previous = player.attempt;
  try {
    const info = await videoInfo(id, true);
    if (W.id === id && previous === player.attempt) await player.load(info, { start: t, requestedAt, metadataMs: performance.now() - requestedAt });
  } catch (e) {
    if (W.id !== id || previous !== player.attempt) return;
    const detail = player.metadataFailure(player.mode === "shorts" ? "shorts" : "video", requestedAt, e);
    player.showErr(e.message, $t("다시 시도"), () => player.on.reload(id, t), detail);
  }
};
player.on.keys = () => keysDialog();
player.on.chapters = () => openPanel("chapters");
player.on.theater = () => {
  if (state.route !== "watch") return;
  settings.theater = !settings.theater;
  layoutWatch();
};
player.on.mini = () => {
  if (state.route === "watch") {
    if (!settings.miniplayer) settings.miniplayer = true;
    if (history.state?.k && history.state.k !== "first") history.back(); else navigate("/");
  }
  else if (player.mode === "mini") expandMini();
};

// ---------------------------------------------------------------- like / dislike
// the buttons under the video and the ones in the player's bar (fullscreen, #329) both come here
const libVote = (id) => (inList("likes", id) ? "likes" : inList("dislikes", id) ? "dislikes" : "");
function showVote() {
  $(".w-info .like")?.classList.toggle("on", W.vote === "likes");
  $(".w-info .dislike")?.classList.toggle("on", W.vote === "dislikes");
  player.setVote(W.vote);
}
let voteN = 0;
function vote(v, list) {
  const on = W.vote !== list, other = list === "likes" ? "dislikes" : "likes", n = ++voteN;
  if (on && W.vote === other) setList(other, v, false, true);
  W.vote = on ? list : "";
  showVote();
  // not saved (the toast says why): back to what the library has, unless another video or a newer click came since
  setList(list, v, on, list === "dislikes").then((ok) => {
    if (!ok && n === voteN && W.id === v.id) { W.vote = libVote(v.id); showVote(); }
  });
}
// the bar's buttons show W.vote, so they vote for W.v (the player may still be loading it)
player.on.vote = (list) => { if (W.v && player.mode !== "shorts") vote(W.v, list); };
function goWatch(href) {
  if (state.route === "watch") navigate(href, { replace: false });
  else if (player.mode === "mini") { navigate(href); }
  else navigate(href);
}

// ---------------------------------------------------------------- mini player
const mini = () => $("#mini");
export function dockMini() {
  if (!player.info || !W.id || !settings.miniplayer) { stopPlayer(); return; }
  const m = mini();
  player.mode = "mini";
  player.root.classList.add("mini");
  player.root.classList.remove("theater");
  m.querySelector(".mp-video").append(player.root);
  m.querySelector(".mp-t").textContent = W.info?.title || "";
  m.querySelector(".mp-a").textContent = W.pl ? plLine(W.pl) : W.info?.author || "";
  m.classList.add("show");
  player.setIcons();
  syncMiniBtns();
}
function syncMiniBtns() {
  const m = mini();
  m.querySelector(".mp-play").innerHTML = icon(player.video.paused ? "play" : "pause");
  m.querySelector(".mp-next").style.display = nextItem() ? "" : "none";
}
player.video.addEventListener("play", syncMiniBtns);
player.video.addEventListener("pause", syncMiniBtns);
export function expandMini() {
  if (!W.id) return;
  const t = Math.floor(player.video.currentTime);
  const plq = W.pl ? `&list=${encodeURIComponent(W.pl.id)}&index=${(W.plWait ? W.plLink : W.plIndex) + 1}` : "";
  navigate(`/watch?v=${W.id}${plq}`);
}
export function stopPlayer() {
  stopWatchingList?.();
  saveProgress(true);
  flushRecSig();
  player.stop();
  player.mode = "default";
  player.root.classList.remove("mini", "shorts");
  player.root.remove();
  mini().classList.remove("show");
  W.id = W.info = W.full = W.v = null;
  if ("mediaSession" in navigator) navigator.mediaSession.metadata = null;
}
export function initMini() {
  const m = mini();
  m.querySelector(".mp-play").onclick = () => player.toggle();
  m.querySelector(".mp-next").onclick = () => player.on.next();
  m.querySelector(".mp-close").onclick = () => stopPlayer();
  m.querySelector(".mp-exp").onclick = () => expandMini();
  m.querySelector(".mp-info").onclick = () => expandMini();
  m.querySelector(".mp-video").addEventListener("click", (e) => {
    if (e.target.closest(".ytp-bottom,.ytp-unmute,.ytp-skipbtn")) return;
    e.stopPropagation();
    expandMini();
  }, true);
}

// ---------------------------------------------------------------- watch page
function layoutWatch() {
  const page = $(".watch");
  if (!page) return;
  // TVs: always large, even though they report a small width in CSS pixels
  const th = settings.theater && (innerWidth >= 1000 || document.documentElement.classList.contains("tv"));
  page.classList.toggle("theater", th);
  player.mode = th ? "theater" : "default";
  player.root.classList.toggle("theater", th);
  const slot = th ? $(".w-full", page) : $(".w-slot", page);
  if (player.root.parentElement !== slot) slot.append(player.root);
  $(".w-full", page).hidden = !th;
  player.setIcons();
}
addEventListener("resize", () => { if (state.route === "watch") layoutWatch(); });

export async function watch(page, m, alive) {
  stopWatchingList?.();
  const requestedAt = performance.now();
  const sp = new URLSearchParams(location.search);
  const id = sp.get("v");
  if (!id || !/^[\w-]{11}$/.test(id)) return navigate("/", { replace: true });
  const listId = sp.get("list");
  const index = Math.max(1, +sp.get("index") || 1) - 1;
  const seed = sp.has("index") ? "" : id;     // a mix opened from its first video (the related list's links)
  const tParam = sp.get("t") ? parseT(sp.get("t").replace(/s$/, "")) : null;
  mini().classList.remove("show");
  player.root.classList.remove("mini", "shorts");
  player.video.loop = false;

  page.innerHTML = `<div class="watch">
    <div class="w-full" hidden></div>
    <div class="w-cols">
      <div class="w-primary">
        <div class="w-playerbox"><canvas id="ambient" width="64" height="36"></canvas><div class="w-slot"></div></div>
        <div class="w-info"><div class="sk-title"></div></div>
        <div class="w-comments"></div>
      </div>
      <div class="w-secondary"><div class="w-chat"></div><div class="w-panel"></div><div class="w-plpanel"></div><div class="w-related"></div></div>
    </div></div>`;
  layoutWatch();
  const ambient = $("#ambient", page);
  player.ambientTo(ambient);
  pageCleanup.push(() => { if (player.ambCanvas === ambient) player.ambientTo(null); });

  // the same video is already playing (back from the mini player): do not reload it
  const same = W.id === id && player.info?.videoId === id;
  const resume = !same && tParam == null && (settings.resume || sp.get("resume") === "1");
  const fetchPosition = () => ({
    token: posToken(id),
    response: lib("pos?ids=" + id, { quiet: true }).catch(() => null),
  });
  let position;
  let info, metadataMs, full = null;
  // Reattach to a pending response when returning from the mini player.
  if (same) { info = W.info; full = W.full; }
  else {
    player.cancelStartup();
    saveProgress(true);
    flushRecSig();
    W.id = id; W.v = null; W.info = null; W.sentMeta = false; W.lastSave = 0; W.unwatchedAt = null; W.watchedLocked = false;
    W.plSeq++; W.plWait = false; W.plEnded = null;   // the last one's list placing (placeInList) no longer counts
    W.sigId = id; W.sigT = 0; W.sigAt = Date.now(); W.sigSent = false; W.sigOn = recOn(state.lib.rec);
    player.next = null; player.hasPrev = false;
    W.vote = ""; player.setVote(null);
    try {
      // the full answer when it is here already (prefetched); else the quick one, so the video starts about half
      // a second sooner, and the related videos and subscriber count are filled in when the full one arrives
      // both asked for at once: when the full one is kept (here or on the server) it is the one that wins
      const began = performance.now();
      full = videoInfo(id);
      // Start attachment during metadata and resume I/O, even on direct links.
      // loadSource awaits the same initialization and reports any persistent error.
      if (!document.hidden && player.canPrepareDash()) player.init().catch(() => {});
      // Start both reads together. Only apply the result to the still-active route.
      if (resume && !known.get(id)?.live) position = fetchPosition();
      if (!known.get(id)?.live) kept().catch(() => {});
      info = await firstVideoInfo(full, id);
      metadataMs = performance.now() - began;
    }
    catch (e) {
      if (!alive()) return;
      W.id = null;
      player.stop();
      // not started yet (upcoming live / premiere): Invidious says "This live event will begin in 7 hours."
      const up = /(?:begin|premieres?) in (\d+) (minute|hour|day)/i.exec(e.message || "");
      const soon = /begin in a few moments/i.test(e.message || "");
      const detail = up || soon ? "" : player.metadataFailure("video", requestedAt, e);
      const msg = up ? $t("예정된 라이브 방송이에요. {0} 시작해요", new Intl.RelativeTimeFormat(LOCALE).format(+up[1], up[2].toLowerCase()))
        : soon ? $t("곧 시작하는 라이브 방송이에요")
        : e.status === 500 || e.status === 502 ? $t("영상을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.") : e.message;
      $(".w-info", page).innerHTML = "";
      // in a playlist (or the queue): one video that won't play (age-restricted, removed, private) doesn't stop the
      // rest; the next one starts after a moment (#138)
      if (listId && !up && !soon && e.status !== 500 && e.status !== 502) {      // not when the server or YouTube is down
        let pl = null;
        try { pl = listId === "QUEUE" ? { id: "QUEUE", videos: queue.get().map(normVideo) } : await loadPlaylist(listId, seed); } catch { }
        await placeInList(pl, id, index);   // a long playlist: up to this one and the next
        if (!alive()) return;
        const at = pl ? posIn(pl, id, index) : -1;
        const i = at < 0 && savedListKey(pl) ? index : (at >= 0 ? at : index) + 1;
        if (pl && i < pl.videos.length) {
          const href = `/watch?v=${pl.videos[i].id}&list=${encodeURIComponent(pl.id)}&index=${i + 1}`;
          if (/members[- ]only|riservat[oi] (?:solo )?agli abbonati/i.test(e.message || "")) {
            goWatch(href);
            return;
          }
          const timer = setTimeout(() => { if (alive() && location.search.includes(`v=${id}`)) goWatch(href); }, 4000);
          player.showErr(`${msg} · ${$t("다음 영상으로 넘어가요")}`, $t("다음 영상"), () => { clearTimeout(timer); goWatch(href); });
          return;
        }
      }
      // age-restricted: YouTube plays those only to a signed-in account, so the button opens the video there
      if (/\bage\b/i.test(e.message || "")) {
        player.showErr(msg, $t("YouTube에서 보기"), () => window.open(`https://www.youtube.com/watch?v=${id}`, "_blank", "noopener"));
        return;
      }
      player.showErr(msg, $t("다시 시도"), () => navigate(location.pathname + location.search, { replace: true }), detail);
      return;
    }
    if (!alive()) return;
  }
  W.info = info;
  W.full = info.partial ? full : null;
  $(".watch", page).style.setProperty("--ar", videoAspect(info));   // a wide film: no black bars (#327)
  // The fast player response often lacks the format carried by the source card.
  const video = normVideo(info);
  if (isRegularVideo(video)) Object.assign(video, mediaFlags(known.get(id)));
  W.v = remember([video])[0];
  W.v.authorThumb = pickThumb(info.authorThumbnails, 88);
  W.related = [];
  W.relSeq++;
  document.title = info.title + " - " + siteName();

  // playlist context
  W.pl = null; W.plWait = false; W.plSeq++;
  if (!same || W.plEnded !== id) W.plEnded = null;   // the same one again (the mini player opened): its end still counts
  queue.started(W.v, listId === "QUEUE");
  // Start the stream as soon as its resume point is known. A slow list
  // only delays navigation, including autoplay if a short clip ends first.
  const listSeq = W.plSeq;
  const pendingList = listId && loadPlaylist(listId, seed).catch(() => null);
  W.plWait = !!pendingList;
  // start position: ?t= > resume point > beginning
  if (!same) {
    let start = tParam;
    if (resume && !info.liveNow) {
      const { token, response } = position || fetchPosition();
      const result = await response;
      if (!alive()) return;
      if (result) applyPosFetched(id, result[id] || null, token);
      start = resumeSecond(getPos(id), info.lengthSeconds);
    }
    if (!alive()) return;
    player.load(info, { start: start || 0, requestedAt, metadataMs });
  } else {
    if (tParam != null) player.seek(tParam);
  }

  if (pendingList) {
    const loaded = await pendingList;
    if (W.plSeq !== listSeq || W.id !== id || (!alive() && player.mode !== "mini")) return;
    W.plWait = false;
    W.pl = loaded;
    if (W.pl) {
      const pl = W.pl;
      let shown = pl.videos.length;
      const place = () => {
        const i = posIn(pl, id, index);
        W.plIndex = Math.max(0, i >= 0 ? i : Math.min(index, savedListKey(pl) ? pl.videos.length : pl.videos.length - 1));
        return i;
      };
      // a long playlist (or a channel played as a list, #395): the video may be further in than the pages loaded, and the
      // next page is wanted before the end comes. The player doesn't wait for those: until the video is found, there's
      // no "next" or "previous"; then they and the panel follow, in the mini player too
      // not found yet, or the link's place not loaded yet (the video may be there again, further in)
      W.plWait = (place() < 0 || index >= pl.videos.length) && !!pl.more;
      const key = savedListKey(pl);
      if (key) stopWatchingList = savedLists.observe(key, change => {
        if (W.pl === pl && updateSavedList(pl, change, W)) syncPlayingList(key);
      });
      W.plLink = index;
      const seq = W.plSeq;
      placeInList(pl, id, index, () => {
        if (W.plSeq !== seq || W.pl !== pl || W.id !== id) return;   // another video (or this one again) since
        const was = W.plIndex, waited = W.plWait;
        W.plWait = false;
        place();
        if (W.plEnded === id && player.ended) {   // it ended while its place wasn't known (and wasn't replayed since): on to the next
          const n = nextItem();
          if (n) { W.plEnded = null; return goWatch(n.href); }
        }
        if (!waited && pl.videos.length === shown && W.plIndex === was) return;
        shown = pl.videos.length;
        player.next = nextItem()?.v || null; player.hasPrev = !!prevItem(); player.setIcons();
        const nx = player.next;
        if (waited && nx) setTimeout(() => prefetch(nx.id), 5000);
        if (player.info?.videoId === id) player.mediaSession();
        if (alive() && !document.documentElement.classList.contains("tv")) renderPlaylistPanel(page);   // none on a TV (below)
        else if (!alive() && player.mode === "mini") { mini().querySelector(".mp-a").textContent = plLine(pl); syncMiniBtns(); }
      });
    }
  }
  queue.otherList = !!W.pl && W.pl.id !== "QUEUE";   // a playlist plays its own order: no "Play next" (core.js)
  try { if (sessionStorage.getItem("yt.queueNext") === id) sessionStorage.removeItem("yt.queueNext"); } catch { }   // the "Play next" one has come

  const next = nextItem();
  player.next = next?.v || null;
  player.hasPrev = !!prevItem();
  player.setIcons();
  if (pendingList && player.info?.videoId === id) player.mediaSession();
  if (!W.plWait && W.plEnded === id && player.ended && next) {
    W.plEnded = null;
    return goWatch(next.href);
  }
  if (!alive()) {
    if (W.pl) mini().querySelector(".mp-a").textContent = plLine(W.pl);
    syncMiniBtns();
    return;
  }
  if (!info.liveNow && !hasPos(id)) ensurePos(id);

  const queued = player.next;
  if (queued) setTimeout(() => prefetch(queued.id), 5000);
  renderRelated(page, info, alive);
  // started on the quick answer: the rest when the full one comes
  if (info.partial && full) full.then((f) => {
    if (!alive() || W.id !== id || W.full !== full || !f || f.error) return;
    W.info = f;
    W.full = null;
    if (isRegularVideo(W.v) && !isRegularVideo(f)) {
      Object.assign(W.v, mediaFlags(f));
      W.sentMeta = false;
    }
    // the quick answer can come before the watch page, with the title the video was uploaded with; the full one has
    // it in the app's language (#384)
    if (f.title && f.title !== info.title) {
      W.v.title = f.title;
      document.title = f.title + " - " + siteName();
      if (player.info?.videoId === id) { player.info.title = f.title; player.mediaSession(); }
    }
    if (!W.v.authorThumb) W.v.authorThumb = pickThumb(f.authorThumbnails, 88);
    renderRelated(page, f, alive);
    if (!document.documentElement.classList.contains("tv")) {
      renderInfo(page, f);
      if (f.liveNow) renderComments(page, f);
      renderChat(page, f);
    }
  }).catch(() => { });
  // like / dislike as the library has it (it can still be on its way when the app opened on this video)
  await state.libReady;
  if (!alive()) return;
  W.vote = libVote(id);
  player.setVote(W.vote);
  // TVs show only the full-page player, so skip description, related videos and comments (less work for a weak TV)
  if (document.documentElement.classList.contains("tv")) return;
  renderInfo(page, W.info);
  if (!PUBLIC) import("./party.js").then((m) => m.onWatch(id, sp.get("party"))).catch(() => { });
  renderPlaylistPanel(page);
  renderComments(page, W.info);
  renderChat(page, W.info);
  const onKey = (e) => {
    if (e.target.closest("input,textarea,select,[contenteditable]")) return;
    if (e.key === "?" ) { keysDialog(); return; }
  };
  addEventListener("keydown", onKey);
  pageCleanup.push(() => removeEventListener("keydown", onKey));
}

// Invidious sometimes loses a video's channel picture and subscriber count (YouTube's newer page layout
// for some channels); the channel itself still has both
async function fillOwner(box, info) {
  if (!/^UC[\w-]{22}$/.test(info.authorId || "")) return;
  let c;
  try { c = await api(`/api/v1/channels/${info.authorId}?fields=subCount,authorThumbnails`, { ttl: 3600000, quiet: true }); } catch { return; }
  const own = box.isConnected && $(".w-owner", box);
  if (!own || !c) return;
  const u = pickThumb(c.authorThumbnails, 88);
  const ph = $("a > .av.ph", own);
  if (u && ph) {
    ph.outerHTML = avatar(u, "md");
    const sb = $("[data-subbtn]", own);
    if (sb && !sb.dataset.thumb) sb.dataset.thumb = u;
    if (W.info === info && !W.v.authorThumb) W.v.authorThumb = u;
  }
  const s = $(".w-ch .s", own);
  if (s && !s.textContent.trim() && c.subCount != null) s.textContent = fmtSubs(+c.subCount);
}
function renderInfo(page, info) {
  const box = $(".w-info", page);
  const v = W.v;
  const av = pickThumb(info.authorThumbnails, 88);
  const liked = W.vote === "likes", disliked = W.vote === "dislikes";
  const pub = epoch(info.published) ? new Date(epoch(info.published) * 1000) : null;
  const hashtags = (info.keywords || []).slice(0, 3);
  box.innerHTML = `
    <div class="w-tags">${hashtags.map((k) => `<a href="/results?search_query=${encodeURIComponent(k)}" data-nav dir="auto">#${esc(k.replace(/\s+/g, ""))}</a>`).join(" ")}</div>
    <h1 class="w-title" dir="auto" data-da-vid="${esc(v.id)}" data-da-channel="${esc(info.authorId || "")}">${esc(info.title)}</h1>
    <div class="w-row">
      <div class="w-owner">
        <a href="/channel/${esc(info.authorId)}" data-nav>${avatar(av, "md")}</a>
        <div class="w-ch"><a href="/channel/${esc(info.authorId)}" data-nav class="nm" dir="auto">${esc(info.author)}${info.authorVerified ? icon("verified", "vf") : ""}</a><div class="s">${esc(info.subCountText && info.subCountText !== "-" ? $t("구독자 {0}명", info.subCountText.replace(/subscribers?/i, "").trim()) : "")}</div></div>
        ${subBtn(info.authorId, info.author, av)}
      </div>
      <div class="w-actions">
        <div class="seg-btn"><button class="like ${liked ? "on" : ""}" title="${$t("좋아요")}">${icon("like")}<span>${info.likeCount ? fmtCount(info.likeCount) : ""}</span></button><button class="dislike ${disliked ? "on" : ""}" title="${$t("싫어요")}">${icon("dislike")}<span class="dc"></span></button></div>
        <button class="pill cast" title="${$t("TV로 보내기")}">${icon("tv")}<span>${$t("TV로")}</span></button>
        ${PUBLIC ? "" : `<button class="pill party" title="${$t("친구와 같이 보기")}">${icon("person")}<span>${$t("같이 보기")}</span></button>`}
        <button class="pill share">${icon("share")}<span>${$t("공유")}</span></button>
        ${info.liveNow ? "" : `<button class="pill dl">${icon("download")}<span>${$t("오프라인 저장")}</span></button>`}
        <button class="pill save">${icon("save")}<span>${$t("저장")}</span></button>
        <button class="pill round more">${icon("moreh")}</button>
      </div>
    </div>
    <div class="w-desc collapsed">
      <div class="w-dmeta"><b>${info.liveNow ? `${$t("{0}명 시청 중", fmtCount(info.viewCount))}` : fmtViews(info.viewCount)}</b> <b${pub ? ` title="${esc(exactTime(info.published))}"` : ""}>${pub ? (info.liveNow ? $t("실시간 스트리밍 시작: ") + ago(info.published) : ago(info.published)) : esc(info.publishedText || "")}</b>
        ${pub ? `<span class="full-date">${pub.toLocaleDateString(LOCALE)}</span>` : ""}<span class="w-watched" data-vid="${esc(v.id)}"${isWatched(v.id) ? "" : " hidden"}>${icon("check")}<span>${$t("시청함")}</span></span></div>
      <div class="w-dtext">${info.descriptionHtml ? safeHtml(info.descriptionHtml.replace(/\n/g, "<br>")) : linkify(info.description || "")}</div>
      ${player.chapters.length ? `<div class="w-dchap"><h4>${$t("챕터")}</h4><div class="chap-row">${player.chapters.map((c) => `<button data-seek="${c.start}"><span class="ct">${fmtTime(c.start)}</span><span dir="auto">${esc(c.title)}</span></button>`).join("")}</div></div>` : ""}
      <div class="w-dbtns"><button class="pill ghost transcript">${$t("{0} 스크립트 표시", icon("notes"))}</button></div>
      <button class="w-dmore">${$t("더보기")}</button><button class="w-dless">${$t("간략히")}</button>
    </div>`;
  if (!av || !info.subCountText || info.subCountText === "-") fillOwner(box, info);
  const desc = $(".w-desc", box);
  desc.addEventListener("click", (e) => {
    const s = e.target.closest("[data-seek]");
    if (s) { e.preventDefault(); player.seek(+s.dataset.seek); scrollTo({ top: 0, behavior: "smooth" }); return; }
    const a = e.target.closest("a[href]");
    if (a) {
      // time links inside this video's text (/watch?v=sameID&t=..)
      const u = new URL(a.href, location.origin);
      if (u.origin === location.origin && u.searchParams.get("v") === W.id && u.searchParams.get("t")) {
        e.preventDefault(); e.stopPropagation(); player.seek(parseT(u.searchParams.get("t").replace(/s$/, ""))); scrollTo({ top: 0, behavior: "smooth" }); return;
      }
      return;
    }
    if (e.target.closest(".w-dless")) { desc.classList.add("collapsed"); return; }
    if (e.target.closest(".transcript")) { openPanel("transcript"); return; }
    if (desc.classList.contains("collapsed")) desc.classList.remove("collapsed");
  });
  $(".like", box).onclick = () => vote(v, "likes");
  $(".dislike", box).onclick = () => vote(v, "dislikes");
  $(".share", box).onclick = () => shareDialog(v);
  $(".cast", box).onclick = (e) => { const btn = e.currentTarget; import("./cast.js").then((m) => m.castTo(v, btn)); };
  const pty = $(".party", box);
  if (pty) pty.onclick = (e) => { const btn = e.currentTarget; import("./party.js").then((m) => m.partyMenu(btn)); };
  $(".save", box).onclick = () => saveDialog(v);
  $(".dl", box)?.addEventListener("click", () => downloadDialog(v));
  $(".more", box).onclick = (e) => {
    let watched = isWatched(v.id);
    const seq = popup(e.currentTarget, [
      mi("queue", "playlists", $t("현재 재생목록에 추가")),
      mi("watched", watched ? "replay" : "check", watched ? $t("시청하지 않음으로 표시") : $t("시청함으로 표시")),
      settings.dearrow ? mi("da", "tune", "DeArrow") : "",
      mi("transcript", "notes", $t("스크립트 표시")),
      player.chapters.length ? mi("chapters", "sort", $t("챕터")) : "",
      mi("yt", "open", $t("YouTube 에서 열기")),
      mi("loop", "loop", player.video.loop ? $t("반복 재생 끄기") : $t("반복 재생")),
      mi("keys", "keyboard", $t("단축키")),
    ].join(""), async (a) => {
      if (a === "queue") queue.add(v);
      if (a === "watched") await setWatched(v, !watched);
      if (a === "da") (await import("./dearrow-panel.js")).openDeArrow(v);
      if (a === "transcript") openPanel("transcript");
      if (a === "chapters") openPanel("chapters");
      if (a === "yt") open(`https://www.youtube.com/watch?v=${v.id}`, "_blank", "noopener");
      if (a === "loop") { player.video.loop = !player.video.loop; toast(player.video.loop ? $t("반복 재생 켜짐") : $t("반복 재생 꺼짐")); }
      if (a === "keys") keysDialog();
    });
    if (!info.liveNow && !hasPos(v.id)) {
      ensurePos(v.id).then(() => {
        const next = isWatched(v.id);
        if (next !== watched && syncWatchedMenuItem(seq, next)) watched = next;
      });
    }
  };
  // dislike count (Return YouTube Dislike)
  if (settings.dislikes) {
    fetch(`https://returnyoutubedislikeapi.com/votes?videoId=${v.id}`, { referrerPolicy: "no-referrer" }).then((r) => r.json()).then((d) => {
      if (W.id !== v.id) return;
      $(".dc", box).textContent = d.dislikes != null ? fmtCount(d.dislikes) : "";
      if (!info.likeCount && d.likes) $(".like span", box).textContent = fmtCount(d.likes);
      const tot = (d.likes || 0) + (d.dislikes || 0);
      if (tot) $(".seg-btn", box).style.setProperty("--ratio", ((d.likes || 0) / tot) * 100 + "%");
    }).catch(() => { });
  }
}

async function renderRelated(page, info, alive) {
  const box = $(".w-related", page);
  const seq = ++W.relSeq, id = W.id;
  const stale = () => seq !== W.relSeq || W.id !== id;
  if (settings.calm || settings.hideRelated) { box.innerHTML = ""; return; }
  const filter = unseenFilter("related");
  const videos = norm(info.recommendedVideos || []);
  const visible = await filter(videos);
  if (stale()) return;
  const shown = new Set();
  W.related = takeRelated(visible, id, shown);
  player.next = nextItem()?.v || null;
  player.setIcons();
  if (player.mode === "mini") syncMiniBtns();
  const nx = player.next;
  if (nx && W.related.includes(nx)) setTimeout(() => {
    if (!stale() && player.next?.id === nx.id) prefetch(nx.id);
  }, 5000);
  if (!alive() || document.documentElement.classList.contains("tv")) return;
  const heading = LANG === "it" ? $t("관련 콘텐츠") : $t("다음 동영상");
  box.innerHTML = `<div class="rel-auto"><b>${heading}</b><label class="autosw">${$t("자동재생")} <input type="checkbox" class="sw" ${settings.autoplay ? "checked" : ""}></label></div>` +
    relatedCards(videos, info.recommendedLists || [], W.related);
  box.querySelector(".autosw input").onchange = (e) => { settings.autoplay = e.target.checked; player.setIcons(); };
  fillProgress(box);
  // the next pages as the list scrolls into view (most mixes and playlists come there); autoplay keeps to the first
  let tok = info.relatedContinuation;
  box.parentElement.querySelectorAll(":scope > .sentinel").forEach((s) => s.remove());
  if (tok && shown.size < MAX_RELATED_VIDEOS) infinite(box, async () => {
    if (stale() || !alive()) return false;
    const r = await api(`/api/v1/videos/${id}/related?continuation=${encodeURIComponent(tok)}`, { ttl: 600000 });
    if (stale() || !alive()) return false;
    const more = norm(r.recommendedVideos || []);
    const allowed = takeRelated(await filter(more), id, shown);
    if (stale() || !alive()) return false;
    const seen = new Set($$("[data-vid], [data-list]", box).map((x) => x.dataset.vid || x.dataset.list));
    box.insertAdjacentHTML("beforeend", relatedCards(more, r.recommendedLists || [], allowed, seen));
    fillProgress(box);
    tok = r.continuation;
    return !!tok && shown.size < MAX_RELATED_VIDEOS;
  });
}

// the related videos with the mixes, albums and playlists where YouTube puts them (index: after that many videos)
function relatedCards(videos, lists, visible, seen = new Set()) {
  // Keep the original indices for playlists interleaved with hidden videos.
  const allowed = new Set(visible);
  let out = "", i = 0;
  const one = (key, html) => { if (seen.has(key)) return; seen.add(key); out += html; };
  videos.forEach((v, n) => {
    for (; i < lists.length && lists[i].index <= n; i++) one(lists[i].playlistId, listCard(lists[i]));
    if (allowed.has(v) && v.id !== W.id) one(v.id, card(v, "compact"));
  });
  for (; i < lists.length; i++) one(lists[i].playlistId, listCard(lists[i]));
  return out;
}

// a mix plays from its first video with its list beside it; an album or a playlist opens on its page
function listCard(p) {
  const mix = p.kind === "mix";
  if (!p.playlistId || (mix && !/^[\w-]{11}$/.test(p.seed || ""))) return "";
  const href = mix ? `/watch?v=${p.seed}&list=${encodeURIComponent(p.playlistId)}` : `/playlist?list=${encodeURIComponent(p.playlistId)}`;
  const img = p.playlistThumbnail ? p.playlistThumbnail.replace(/^https?:\/\/[^/]+(?=\/vi\/)/, "") : mix ? thumb(p.seed) : "";
  const kind = mix ? $t("믹스") : p.kind === "album" ? $t("음반") : $t("플레이리스트");
  const count = !mix && p.videoCount ? $t("{0}동영상 {1}개", icon("playlists"), +p.videoCount) : icon("playlists") + esc(kind);
  return `<div class="card compact pl" data-list="${esc(p.playlistId)}">${settings.hideThumbs ? "" : `<a href="${esc(href)}" data-nav class="th stack">${img ? `<img loading="lazy" src="${esc(img)}" alt="">` : ""}<span class="dur">${count}</span></a>`}
    <div class="tx"><a href="${esc(href)}" data-nav class="t" dir="auto" title="${esc(p.title)}">${esc(p.title)}</a><span class="by" dir="auto">${esc([p.author, kind].filter(Boolean).join(" • "))}</span>${mix ? "" : `<a href="${esc(href)}" data-nav class="s">${$t("전체 재생목록 보기")}</a>`}</div></div>`;
}

// the queue changed (Play next, Add to queue): the next-video button, and the queue's panel when it's showing, follow it
addEventListener("queuechange", () => {
  if (!W.id || player.info?.videoId !== W.id || player.mode === "shorts") return;
  player.next = nextItem()?.v || null;
  player.setIcons();
  if (player.mode === "mini") syncMiniBtns();
  if (W.pl?.id === "QUEUE" && $(".w-plpanel")) renderPlaylistPanel(document);
});

// a page more of the playing list, loaded here or as the playlist page is scrolled: on to the next one when this one
// ended waiting for it (player.on.ended)
addEventListener("plmore", (e) => {
  if (!W.plEnded || e.detail !== W.pl || W.plEnded !== W.id || W.plWait || !player.ended) return;
  const n = nextItem();
  if (n) { W.plEnded = null; goWatch(n.href); }
});

// "12/321" (the playing one's place, "–" before it's found), and the mini player's "list • 12/321"
const plPos = (pl) => `${playingIndex(W) < 0 ? "–" : W.plIndex + 1}/${plTotal(pl)}`;
const plLine = (pl) => `${pl.title} • ${plPos(pl)}`;
// where a video is in a list: at the link's index when it's there (a list may have it twice), else where it first is
const posIn = (pl, id, index) => pl.videos[index]?.id === id ? index : pl.videos.findIndex((x) => x.id === id);
// a list's pages up to the video playing (by the link's index, else by its id among a YouTube playlist's first 500) and
// the one after it, then the next page when it's among the last 5 loaded. step(): called when it's found, and at the end
async function placeInList(pl, id, index, step = () => { }) {
  if (!pl?.more) return;
  while (pl.videos.length < index + 2 && await pl.more().catch(() => false));   // up to the link's place, and the one after it
  if (posIn(pl, id, index) < 0) await pl.ready;
  const at0 = posIn(pl, id, index);   // found by its id, last on a page: the one after it too
  if (at0 >= 0) while (pl.videos.length < at0 + 2 && await pl.more().catch(() => false));
  step();
  await pl.ready;
  const at = posIn(pl, id, index);
  await plFill(pl, (at >= 0 ? at : index) + 6);
  step();
}
// Both local edits and edits on another device update navigation without reloading playback.
function syncPlayingList(list) {
  if (list === "likes") { W.vote = libVote(W.id); showVote(); }
  player.next = nextItem()?.v || null;
  player.hasPrev = !!prevItem();
  player.setIcons();
  if (player.info?.videoId === W.id) player.mediaSession();
  if (player.mode === "mini") {
    mini().querySelector(".mp-a").textContent = plLine(W.pl);
    syncMiniBtns();
  }
  const url = new URL(location.href);
  if (url.searchParams.get("v") === W.id && url.searchParams.get("list") === W.pl.id) {
    url.searchParams.set("index", W.plIndex + 1);
    history.replaceState(history.state, "", url);
    if ($(".w-plpanel") && !document.documentElement.classList.contains("tv")) renderPlaylistPanel(document, true);
  }
}

async function lookupDuration(id) {
  // The preview endpoint reads video details without preparing playback or comments.
  const opts = { ttl: 900000, quiet: true };
  try {
    const meta = await api("/api/p/yt/dameta?kind=frames&v=" + id, opts);
    if (meta?.duration > 0) return { len: meta.duration };
  } catch (e) {
    if (e.status !== 502 && e.status !== 404) throw e;
  }
  const info = await api(`/api/v1/videos/${id}?fields=lengthSeconds,liveNow,isUpcoming&fast=1`, opts);
  return normVideo(info);
}

function playlistLabel(v) {
  if (v.live) return $t("실시간");
  if (v.upcoming) return $t("예정");
  return videoSeconds(v) ? fmtTime(v.len) : "--:--";
}

function renderPlaylistPanel(page, editing = false) {
  const box = $(".w-plpanel", page);
  if (!W.pl) { box.innerHTML = ""; return; }
  // drawn again as more of it comes: folded stays folded, and the list stays where it was looked at
  const p = W.pl, folded = !!box.querySelector(".plp.folded"), was = box.querySelector(".plp-list");
  const keep = was && (editing || box.dataset.ix === String(W.plIndex)) ? was.scrollTop : null;
  box.dataset.ix = W.plWait ? "" : W.plIndex;
  const cur = playingIndex(W);
  const videos = p.videos.map(v => v.id === W.v?.id && (videoSeconds(W.v) || W.v.live) ? W.v : v);
  let seconds = 0, missing = 0;
  for (const v of videos) {
    const len = videoSeconds(v);
    if (len) seconds += len;
    else missing++;
  }
  const more = p.next || p.cont || plTotal(p) > videos.length;
  const total = () => playlistTime(seconds, missing || more);
  const key = savedListKey(p);
  const remove = key === "wl" ? $t("나중에 볼 동영상에서 삭제") : $t("재생목록에서 삭제");
  const loopOn = sessionStorage.getItem("yt.plloop") === p.id, shufOn = sessionStorage.getItem("yt.shuffle") === p.id;
  box.innerHTML = `<div class="plp${folded ? " folded" : ""}">
    <div class="plp-h"><div><b dir="auto">${esc(p.title)}</b><div class="s">${esc(p.author || "")} - ${plPos(p)} · <span class="plp-time">${$t("길이")} <bdi dir="ltr">${total()}</bdi></span></div></div>
      <div class="plp-btns"><button class="lp ${loopOn ? "on" : ""}" title="${$t("재생목록 반복")}">${icon("loop")}</button><button class="sf ${shufOn ? "on" : ""}" title="${$t("셔플")}">${icon("shuffle")}</button>
      <button class="cl" title="${$t("접기")}">${icon("expand")}</button></div></div>
    <div class="plp-list">${p.videos.map((v, i) => {
      const label = esc(playlistLabel(videos[i]));
      const badge = `<span class="dur${videos[i].live ? " live" : ""}">${label}</span>`;
      return `<div class="plp-row ${i === cur ? "cur" : ""}"><a class="plp-it ${i === cur ? "cur" : ""}" data-vid="${esc(v.id)}" data-da-length="${videoSeconds(videos[i])}" data-da-channel="${esc(v.authorId || "")}" href="/watch?v=${esc(v.id)}&list=${encodeURIComponent(p.id)}&index=${i + 1}" data-nav>
      <span class="ix">${i === cur ? icon("play") : i + 1}</span>${thumbSlot(thumb(v.id, "mqdefault"), badge)}
      <span class="tx"><span class="t" dir="auto">${esc(v.title)}</span><span class="s"><bdi class="plp-inline">${label}</bdi><bdi>${esc(v.author)}</bdi></span></span></a>
      ${key ? `<button type="button" class="plp-remove" data-index="${i}" title="${esc(remove)}" aria-label="${esc(remove + " · " + v.title)}">${icon("trash")}</button>` : ""}</div>`;
    }).join("") || `<div class="plp-empty">${$t("재생목록에 동영상이 없어요")}</div>`}</div></div>`;
  const on = box.querySelector(".plp-row.cur");
  if (missing) {
    const time = box.querySelector(".plp-time bdi"), rows = box.querySelectorAll(".plp-it");
    fillDurations(videos, lookupDuration, () => time.isConnected && W.pl === p, (indices, len) => {
      for (const i of indices) {
        videos[i].len = len;
        rows[i].dataset.daLength = len;
        for (const badge of rows[i].querySelectorAll(".dur, .plp-inline")) badge.textContent = fmtTime(len);
      }
      seconds += len * indices.length;
      missing -= indices.length;
      time.textContent = total();
    });
  }
  if (key) box.querySelector(".plp-list").onclick = async (e) => {
    const button = e.target.closest(".plp-remove");
    if (!button || button.disabled || W.pl !== p) return;
    const v = p.videos[+button.dataset.index];
    button.disabled = true;
    try { await setList(key, v, false); }
    finally { button.disabled = false; }
  };
  if (keep != null) box.querySelector(".plp-list").scrollTop = keep;
  else if (on) on.parentElement.scrollTop = on.offsetTop - on.parentElement.offsetTop - 40;
  box.querySelector(".lp").onclick = (e) => { const on = sessionStorage.getItem("yt.plloop") !== p.id; on ? sessionStorage.setItem("yt.plloop", p.id) : sessionStorage.removeItem("yt.plloop"); e.currentTarget.classList.toggle("on", on); player.next = nextItem()?.v || null; player.setIcons(); };
  box.querySelector(".sf").onclick = (e) => { const on = sessionStorage.getItem("yt.shuffle") !== p.id; on ? sessionStorage.setItem("yt.shuffle", p.id) : sessionStorage.removeItem("yt.shuffle"); e.currentTarget.classList.toggle("on", on); };
  box.querySelector(".cl").onclick = () => box.querySelector(".plp").classList.toggle("folded");
}

// ---------------------------------------------------------------- side panel: transcript / chapters
// (the transcript's language picker and download came from Vildor Pierre's fork, micronlogivdev/tubehaus)
const vttSec = (s) => s.split(":").reduce((a, x) => a * 60 + parseFloat(x.replace(",", ".")), 0);
// a caption file -> transcript lines [{s, e, text}]. Automatic captions roll: each cue repeats the line before it,
// and between two cues comes a 10 ms one with the same words; both are kept once.
export function transcriptCues(txt) {
  const out = [];
  let last = "";
  for (const b of txt.replace(/\r/g, "").split(/\n{2,}/)) {
    const ls = b.split("\n"), i = ls.findIndex((l) => l.includes("-->"));
    if (i < 0) continue;
    const [s, e] = ls[i].split("-->").map((x) => vttSec(x.trim().split(/\s+/)[0]));
    if (!(e - s >= 0.05)) continue;
    // the cue's text as the browser reads it (tags gone, &amp; and the like decoded), then without the
    // word timings <00:01:01.809> of automatic captions, which aren't tags to the browser
    const lines = new DOMParser().parseFromString(ls.slice(i + 1).join("\n"), "text/html").body.textContent.split("\n")
      .map((l) => l.replace(/<\/?\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3}>/g, "").replace(/\s{2,}/g, " ").trim()).filter(Boolean);
    while (lines.length && lines[0] === last) lines.shift();
    if (!lines.length) continue;
    last = lines[lines.length - 1];
    out.push({ s, e, text: lines.join(" ") });
  }
  return out;
}
const stamp = (t, sep) => {
  const ms = Math.max(0, Math.round(t * 1000));
  return [ms / 3600000, (ms / 60000) % 60, (ms / 1000) % 60].map((x) => String(Math.floor(x)).padStart(2, "0")).join(":") + sep + String(ms % 1000).padStart(3, "0");
};
// fmt: txt = the words only, tt = the words with [m:ss] in front, srt / vtt = subtitle files
function saveTranscript(cues, fmt, title, lang) {
  const body = fmt === "txt" ? cues.map((c) => c.text).join("\n")
    : fmt === "tt" ? cues.map((c) => `[${fmtTime(c.s)}] ${c.text}`).join("\n")
    : fmt === "srt" ? cues.map((c, i) => `${i + 1}\n${stamp(c.s, ",")} --> ${stamp(c.e, ",")}\n${c.text}\n`).join("\n")
    : "WEBVTT\n\n" + cues.map((c) => `${stamp(c.s, ".")} --> ${stamp(c.e, ".")}\n${c.text}\n`).join("\n");
  const name = String(title || "transcript").replace(/[\\/:*?"<>|\x00-\x1f]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 120) || "transcript";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body.trimEnd() + "\n"], { type: "text/plain;charset=utf-8" }));
  a.download = `${name} [${lang}]${fmt === "tt" ? " (timestamps)" : ""}.${fmt === "tt" ? "txt" : fmt}`;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

async function openPanel(kind) {
  const box = $(".w-panel");
  if (!box) return;
  if (box.dataset.kind === kind) { box.dataset.kind = ""; box.innerHTML = ""; return; }
  box.dataset.kind = kind;
  const head = (t, extra = "") => `<div class="pn-h"><b>${t}</b><span class="pn-act">${extra}<button class="x">${icon("close")}</button></span></div>`;
  if (kind === "chapters") {
    box.innerHTML = `<div class="pn">${head($t("챕터"))}<div class="pn-list">${player.chapters.map((c) => {
      const f = player.sbFrame(c.start + 1);
      const img = f ? `<span class="cthumb" style="background-image:url('${f.url}');background-size:${(f.cols * f.w * 96) / f.w}px auto;background-position:-${(f.x * 96) / f.w}px -${(f.y * 96) / f.w}px;width:96px;height:${(f.h * 96) / f.w}px"></span>` : "";
      return `<button class="pn-it" data-seek="${c.start}">${img}<span><b dir="auto">${esc(c.title)}</b><em>${fmtTime(c.start)}</em></span></button>`;
    }).join("")}</div></div>`;
  } else {
    const dlLabel = esc($t("스크립트 다운로드"));
    box.innerHTML = `<div class="pn">${head($t("스크립트"), `<button class="tr-dl" title="${dlLabel}" aria-label="${dlLabel}" hidden>${icon("download")}</button>`)}<div class="pn-list tr"><div class="spinner"></div></div></div>`;
    const list = player.captionList().filter((c) => !c.liveCc);
    const L = box.querySelector(".pn-list"), dl = box.querySelector(".tr-dl");
    let pick = (player.capTrack && list.find((c) => c.url === player.capTrack.url)) || list.find((c) => c.lang.startsWith(LANG) && !/auto/i.test(c.label)) || list.find((c) => c.lang.startsWith(LANG)) || list[0];
    let cues = [], iv;
    const load = async (c) => {
      clearInterval(iv);
      pick = c;
      cues = [];
      dl.hidden = true;
      L.innerHTML = `<div class="spinner"></div>`;
      try {
        const got = transcriptCues(await capText(c, player.info?.videoId));
        if (pick !== c || !L.isConnected) return;      // another language was picked meanwhile
        cues = got;
        const langRow = list.length > 1
          ? `<label class="tr-lang">${$t("자막 언어")} <select class="tr-sel">${list.map((x, i) => `<option value="${i}"${x === c ? " selected" : ""}>${esc(x.label)}</option>`).join("")}</select></label>`
          : `<div class="tr-lang">${esc(c.label)}</div>`;
        L.innerHTML = langRow + cues.map((x) => `<button class="pn-it tr-it" data-seek="${x.s}"><em>${fmtTime(x.s)}</em><span>${esc(x.text)}</span></button>`).join("");
        dl.hidden = !cues.length;
        const items = $$(".tr-it", L);
        iv = setInterval(() => {
          if (!L.isConnected) return clearInterval(iv);
          const t = player.video.currentTime;
          let cur = null;
          for (const it of items) { if (+it.dataset.seek <= t) cur = it; else break; }
          items.forEach((x) => x.classList.toggle("cur", x === cur));
          if (cur && !L.matches(":hover")) L.scrollTop = cur.offsetTop - L.offsetTop - L.clientHeight / 3;
        }, 500);
      } catch { if (pick === c) L.innerHTML = `<p class='sub'>${$t("스크립트를 불러오지 못했어요")}</p>`; }
    };
    L.addEventListener("change", (e) => { if (e.target.matches(".tr-sel")) load(list[+e.target.value]); });
    dl.onclick = () => popup(dl, mi("txt", "notes", $t("텍스트 (.txt)")) + mi("tt", "notes", $t("타임스탬프 포함 텍스트 (.txt)")) +
      mi("srt", "download", "SubRip (.srt)") + mi("vtt", "download", "WebVTT (.vtt)"), (fmt) => { if (cues.length) saveTranscript(cues, fmt, W.info?.title || W.id, pick.lang); });
    if (!pick) L.innerHTML = `<p class='sub'>${$t("이 영상에는 자막이 없어요")}</p>`;
    else load(pick);
  }
  box.querySelector(".x").onclick = () => { box.dataset.kind = ""; box.innerHTML = ""; };
  box.addEventListener("click", (e) => { const s = e.target.closest("[data-seek]"); if (s) player.seek(+s.dataset.seek); });
  if (innerWidth < 1000) box.scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---------------------------------------------------------------- comments
function renderChat(page, info) {
  const box = $(".w-chat", page);
  if (!box || box.childElementCount || !info.chatToken || settings.hideComments) return;
  const replay = !!info.chatReplay;
  box.innerHTML = `<details class="chat"><summary>${icon("chat")} ${$t(replay ? "채팅 다시 보기" : "실시간 채팅")}</summary><div class="chat-list"><div class="spinner"></div></div></details>`;
  const list = $(".chat-list", box);
  const details = $("details", box);
  let cancel;
  details.ontoggle = () => {
    cancel?.();
    if (details.open) cancel = startChat(list, info, replay);
  };
  pageCleanup.push(() => { details.ontoggle = null; cancel?.(); });
}

function startChat(list, info, replay) {
  list.innerHTML = `<div class="spinner"></div>`;
  const controller = new AbortController();
  const { signal } = controller;
  let timer = 0, next = info.chatToken, ahead = [], shown = [], cleared = true;

  const seen = new Set();
  const line = m => {
    const photo = relayed(m.photo);
    return `<div class="chat-line">${photo ? `<img src="${esc(photo)}" alt="" loading="lazy">` : "<span></span>"}<div><b>${esc(m.author)}${m.paid ? ` <em>${esc(m.paid)}</em>` : ""}</b> ${esc(m.text)}</div></div>`;
  };
  const add = (ms) => {
    if (!ms.length) return;
    if (cleared) { list.innerHTML = ""; cleared = false; }
    const atEnd = list.scrollTop + list.clientHeight >= list.scrollHeight - 40;
    list.insertAdjacentHTML("beforeend", ms.map(line).join(""));
    shown.push(...ms);
    while (list.children.length > 200) { list.firstElementChild.remove(); seen.delete(shown.shift().id); }
    if (atEnd) list.scrollTop = list.scrollHeight;
  };
  const get = (t) => api(`/api/v1/chat?continuation=${encodeURIComponent(next)}${replay ? `&replay=1&t=${Math.floor(t)}` : ""}`, { signal, quiet: true });
  const live = async () => {
    if (signal.aborted || !next) return;
    let wait = 5000;
    try {
      const r = await get(0);
      if (signal.aborted) return;
      add((r.items || []).filter((m) => !seen.has(m.id) && seen.add(m.id)));
      next = r.next; wait = r.waitMs || 5000;
    } catch { if (signal.aborted) return; if (cleared) list.innerHTML = `<div class="muted">${$t("채팅을 불러오지 못했어요")}</div>`; }
    timer = setTimeout(live, wait);
  };
  let busy = false;
  const tick = async () => {
    if (signal.aborted) return;
    const here = player.info?.videoId === info.videoId;
    const now = here ? (player.video.currentTime || 0) * 1000 : 0;
    const last = ahead.length ? ahead[ahead.length - 1].offsetMs : shown.length ? shown[shown.length - 1].offsetMs : -1;
    if (shown.length && (now < shown[0].offsetMs - 5000 || now > last + 60000)) {
      ahead = []; shown = []; seen.clear(); next = info.chatToken; list.innerHTML = ""; cleared = true;
    }
    if (here && next && !busy && (ahead.length ? ahead[ahead.length - 1].offsetMs : -1) < now + 15000) {
      busy = true;
      try {
        const r = await get(now);
        if (signal.aborted) return;
        ahead = ahead.concat((r.items || []).filter((m) => !seen.has(m.id) && seen.add(m.id))).sort((a, b) => a.offsetMs - b.offsetMs);
        next = r.next;
      } catch { if (signal.aborted) return; }
      busy = false;
    }
    const out = [];
    while (ahead.length && ahead[0].offsetMs <= now) out.push(ahead.shift());
    add(out);
    timer = setTimeout(tick, 500);
  };
  replay ? tick() : live();
  return () => { controller.abort(); clearTimeout(timer); };
}

async function renderComments(page, info, sortBy = "top", target) {
  const box = target || $(".w-comments", page);
  if (settings.hideComments) { box.replaceChildren(); return; }
  if (info.liveNow) { box.innerHTML = info.chatToken ? "" : `<div class="cm-h"><b>${$t("실시간 채팅은 지원하지 않아요")}</b></div>`; return; }
  if (settings.calm && !target && !box.dataset.open) {
    // calm mode: comments stay folded until you ask for them
    box.innerHTML = `<button class="pill ghost cm-open">${$t("{0} 댓글 보기", icon("chat"))}</button>`;
    $(".cm-open", box).onclick = () => { box.dataset.open = "1"; renderComments(page, info, sortBy); };
    return;
  }
  if (!target && innerWidth < 1000) {
    box.classList.add("teaser");
    box.addEventListener("click", () => box.classList.remove("teaser"), { once: true });
  }
  box.innerHTML = `<div class="cm-h"><h3 class="cm-count">${$t("댓글")}</h3><button class="pill ghost sortb">${$t("{0} 정렬 기준", icon("sort"))}</button></div><div class="cm-list"><div class="spinner"></div></div>`;
  const list = $(".cm-list", box);
  let cont = "";
  const load = async () => {
    const r = await api(`/api/v1/comments/${info.videoId}?sort_by=${sortBy}${cont ? "&continuation=" + encodeURIComponent(cont) : ""}`);
    if (!box.contains(list)) return false; // a late live response replaced the comments
    if (!cont) { list.innerHTML = ""; if (r.commentCount != null) $(".cm-count", box).textContent = `${$t("댓글 {0}개", (+r.commentCount).toLocaleString(LOCALE))}`; }
    list.insertAdjacentHTML("beforeend", (r.comments || []).map(commentHtml).join(""));
    cont = r.continuation;
    return !!cont;
  };
  try {
    if (await load()) {
      const sent = el(`<div class="sentinel"><div class="spinner"></div></div>`);
      list.after(sent);
      const io = new IntersectionObserver(async (es) => {
        if (!es[0].isIntersecting || io.busy) return;
        io.busy = true; sent.classList.add("busy");
        const more = await load().catch(() => false);
        io.busy = false; sent.classList.remove("busy");
        if (!more) { io.disconnect(); sent.remove(); }
      }, { rootMargin: "600px" });
      io.observe(sent);
      pageCleanup.push(() => io.disconnect());
    }
  } catch (e) { list.innerHTML = `<p class="sub">${e.status === 404 || e.status === 403 ? $t("댓글이 사용 중지되었습니다.") : $t("댓글을 불러오지 못했어요")}</p>`; }
  if (!box.contains(list)) return;
  $(".sortb", box).onclick = (e) => popup(e.currentTarget, mi("top", "trending", $t("인기 댓글순")) + mi("new", "history", $t("최신순")), (a) => renderComments(page, info, a, box), { align: "left" });
  box.onclick = async (e) => {
    const s = e.target.closest("a[href*='&t='], a[href*='?t=']");
    if (s) {
      const u = new URL(s.href, location.origin);
      if (u.searchParams.get("v") === W.id || !u.searchParams.get("v")) { e.preventDefault(); e.stopPropagation(); player.seek(parseT((u.searchParams.get("t") || "0").replace(/s$/, ""))); scrollTo({ top: 0, behavior: "smooth" }); return; }
    }
    const rb = e.target.closest(".rep-btn");
    if (rb) {
      const wrap = rb.nextElementSibling;
      if (wrap.dataset.open) { delete wrap.dataset.open; wrap.hidden = true; rb.classList.remove("open"); return; }
      wrap.dataset.open = "1"; wrap.hidden = false; rb.classList.add("open");
      if (!wrap.dataset.loaded) {
        wrap.innerHTML = `<div class="spinner"></div>`;
        let c = rb.dataset.cont;
        wrap.innerHTML = "";
        while (c) {
          const r = await api(`/api/v1/comments/${info.videoId}?continuation=${encodeURIComponent(c)}`).catch(() => null);
          if (!r) break;
          wrap.insertAdjacentHTML("beforeend", (r.comments || []).map((x) => commentHtml(x, true)).join(""));
          c = r.continuation;
          if (wrap.children.length > 200) break;
        }
        wrap.dataset.loaded = "1";
      }
    }
    const rd = e.target.closest(".cm-more");
    if (rd) { rd.previousElementSibling.classList.toggle("clamp"); rd.textContent = rd.previousElementSibling.classList.contains("clamp") ? $t("자세히 보기") : $t("간략히"); }
  };
  // fold long comments
  requestAnimationFrame(() => $$(".cm-text", box).forEach((t) => { if (t.scrollHeight > t.clientHeight + 4) t.insertAdjacentHTML("afterend", `<button class="cm-more">${$t("자세히 보기")}</button>`); }));
}
function commentHtml(c, reply = false) {
  // newer Invidious sends one "authorThumbnail" address instead of the "authorThumbnails" list
  const av = pickThumb(c.authorThumbnails, 48) || pickThumb(c.authorThumbnail ? [{ url: c.authorThumbnail, width: 48 }] : [], 48);
  const owner = c.authorIsChannelOwner;
  return `<div class="cm ${reply ? "reply" : ""}">
    <a href="/channel/${esc(c.authorId)}" data-nav>${avatar(av, reply ? "xs" : "sm")}</a>
    <div class="cm-b">
      ${c.isPinned ? `<div class="pinned">${$t("{0} {1}님이 고정함", icon("pin"), `<bdi>${esc(W.info?.author || "")}</bdi>`)}</div>` : ""}
      <div class="cm-a"><a href="/channel/${esc(c.authorId)}" data-nav class="${owner ? "owner" : ""}" dir="auto">${esc(c.author)}</a> <span>${esc(c.published ? ago(c.published) : c.publishedText || "")}${c.isEdited ? $t(" (수정됨)") : ""}</span></div>
      <div class="cm-text clamp">${safeHtml(c.contentHtml || esc(c.content || ""))}</div>
      <div class="cm-act"><span>${icon("like")} ${c.likeCount ? fmtCount(c.likeCount) : ""}</span><span>${icon("dislike")}</span>${c.creatorHeart ? `<span class="heart" title="${$t("{0}님이 좋아함", esc(W.info?.author || ""))}">${avatar(pickThumb(c.creatorHeart.creatorThumbnail ? [{ url: c.creatorHeart.creatorThumbnail, width: 48 }] : [], 48), "xxs")}${icon("heart")}</span>` : ""}</div>
      ${c.replies?.replyCount ? `<button class="rep-btn" data-cont="${esc(c.replies.continuation)}">${$t("{0} 답글 {1}개", icon("expand"), c.replies.replyCount)}</button><div class="replies" hidden></div>` : ""}
    </div></div>`;
}

// ---------------------------------------------------------------- Shorts
// Keep the native picker accessible to touch and keyboard users. The video element
// moves between slides, so both late track events and listeners belong to one load.
function shortAudioPicker(media, current, warm) {
  const ui = el(`<label class="ss-local-audio" style="position:absolute;top:12px;right:12px;z-index:20;display:none;align-items:center;gap:6px;border-radius:20px;height:40px;padding:0 12px;color:white;background:rgba(0,0,0,.68);font-weight:600">
    ${icon("audio")}<span></span>
    <select aria-label="${esc($t("오디오 트랙"))}" style="position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;font-size:16px"></select>
  </label>`);
  const select = $("select", ui);
  const code = $("span", ui);
  const target = player.native ? player.video.audioTracks : player.sp;
  const events = player.native ? ["change", "addtrack", "removetrack"] : ["trackschanged", "variantchanged", "adaptation"];
  const sync = () => {
    if (!current()) return;
    const opts = player.audioOpts();
    ui.style.display = opts.length > 1 ? "flex" : "none";
    if (opts.length < 2) return;
    if (select.length !== opts.length || opts.some((o, i) => select.options[i].value !== o.key)) {
      select.replaceChildren(...opts.map((o) => new Option(o.label, o.key)));
    }
    const active = player.curAudio() || opts[0];
    select.value = active.key;
    ui.title = $t("오디오 트랙") + " · " + active.label;
    const base = (lang) => (lang || "").split("-")[0];
    const ambiguous = opts.some((o) => o.lang !== active.lang && base(o.lang) === base(active.lang));
    code.textContent = (ambiguous ? active.lang : base(active.lang)).toUpperCase();
  };
  select.onfocus = () => { ui.style.outline = "2px solid white"; };
  select.onblur = () => { ui.style.outline = ""; };
  select.onchange = () => {
    if (!current()) return;
    const pick = player.audioOpts().find((o) => o.key === select.value);
    if (!pick) return;
    player.pickAudio(pick.key);
    if (!pick.desc) settings.shortsAudioLang = pick.orig ? "" : pick.lang;
    select.blur();
    sync();
    warm();
  };
  media.append(ui);
  for (const event of events) target?.addEventListener?.(event, sync);
  sync();
  return () => {
    for (const event of events) target?.removeEventListener?.(event, sync);
    ui.remove();
  };
}

export async function shorts(page, m, alive) {
  stopWatchingList?.();
  const first = m[1];
  if (player.mode === "mini" || (player.info && state.route !== "watch")) stopPlayer();
  page.innerHTML = `<div class="shorts-view"><div class="sv-scroll"></div>
    <div class="sv-nav"><button class="up">${icon("left")}</button><button class="down">${icon("right")}</button></div></div>`;
  const sc = $(".sv-scroll", page);
  let ids = [];
  try { ids = JSON.parse(sessionStorage.getItem("yt.shortsCtx") || "[]"); } catch { }
  let i0 = ids.indexOf(first);
  const openedId = i0 < 0 ? first : null;
  const channelIds = new Set(ids);
  let channel = i0 < 0 ? null : sessionStorage.getItem("yt.shortsCh");
  const skipped = new Set();
  const authors = new Map();
  const blocked = (id, author) => author && state.blockedCh[author] && id !== openedId &&
    !(channel === author && channelIds.has(id));
  if (i0 < 0) { ids = [first, ...ids.filter((x) => x !== first)]; i0 = 0; }
  // Keep the explicitly opened Short. Recheck the remaining suggestions from the saved list.
  const filterShorts = unseenFilter("related", true);
  const pending = ids.slice(i0 + 1).map(id => known.get(id) || { id });
  ids = [first, ...(pending.length ? await filterShorts(pending) : []).map(v => v.id)];
  if (!alive()) return;
  const slides = new Map();
  const reasons = new Map();
  for (const id of ids) {
    const v=known.get(id);
    if(v?.recReason?.kind==="short") reasons.set(id,{recReason:v.recReason,mixSource:v.mixSource});
  }
  const lookahead = new ShortLookahead();
  let started = false, applied = 0, stallTimer;
  const preloads = new ShortPreloads(videoInfo, (ms) => {
    lookahead.sample(ms, performance.now());
    syncDepth();
  }, used => recordStat({ kind: "performance", format: "shorts", event: used ? "used" : "discarded" }));
  // what this viewing tells the recommender: seconds watched (loops count), like / dislike
  let watched = 0, lastT = 0, cur = null;
  const onTime = () => {
    syncDepth();
    const t = player.video.currentTime, dt = t - lastT;
    if (cur && cur.id === W.id && !W.watchedLocked && t / player.video.duration >= WATCHED_RATIO) saveProgress(true);
    if (dt > 0 && dt < 1.5) watched += dt;
    lastT = t;
  };
  player.video.addEventListener("timeupdate", onTime);
  // every slide has its own volume control, all showing the one player's volume
  const syncShortVolume = (slide) => {
    const v = player.video, range = $(".ss-volrange", slide), mute = $(".ss-mute", slide);
    const value = v.muted ? 0 : v.volume;
    range.value = value;
    range.style.setProperty("--p", value * 100 + "%");
    mute.innerHTML = icon(v.muted || v.volume === 0 ? "mute" : v.volume < 0.5 ? "vollow" : "vol");
  };
  const onVolume = () => slides.forEach((s) => syncShortVolume(s));
  player.video.addEventListener("volumechange", onVolume);
  const report = () => {
    if (!cur) return;
    const { id, info } = cur;
    cur = null;
    if (incognito.on || !isVideoItem(info)) return;
    lib("shorts/sig", { method: "POST", quiet: true, body: {
      ...(state.lib.rec?.separateProfiles && state.lib.rec?.learn ? { audioTracks: trackHints(player, id) } : {}),
      id, authorId: info.authorId, author: info.author, title: info.title, keywords: info.keywords || [], genre: info.genre || "",
      watched: Math.round(watched * 10) / 10, len: info.lengthSeconds || 0, liked: inList("likes", id), disliked: inList("dislikes", id),
    } }).catch(() => { });
  };
  const addSlide = (id, author = known.get(id)?.authorId) => {
    if (!alive() || skipped.has(id) || slides.has(id)) return;
    if (blocked(id, author)) { skipped.add(id); return; }
    if (author) authors.set(id, author);
    const s = el(`<section class="short-slide" data-id="${esc(id)}"><div class="ss-media"${settings.hideThumbs ? "" : ` style="background-image:url('${thumb(id)}')"`}>
        <div class="ss-volume"><button class="ss-mute" title="${$t("음소거 (m)")}">${icon("vol")}</button><div class="ss-volbar"><input class="ss-volrange" type="range" min="0" max="1" step="0.01" aria-label="${$t("볼륨")}"></div></div>
      </div>
      <div class="ss-meta"><div class="ss-ch"></div><div class="ss-t" dir="auto"></div></div>
      <div class="ss-act">
        <button class="sa like">${icon("like")}<span>${$t("좋아요")}</span></button>
        <button class="sa dis">${icon("dislike")}<span>${$t("싫어요")}</span></button>
        <button class="sa cmt">${icon("chat")}<span>${$t("댓글")}</span></button>
        <button class="sa shr">${icon("share")}<span>${$t("공유")}</span></button>
        <button class="sa more">${icon("moreh")}</button>
      </div></section>`);
    const range = $(".ss-volrange", s);
    range.addEventListener("input", () => { player.video.volume = +range.value; player.video.muted = +range.value === 0; });
    // let go after a drag or tap: a focused slider would keep ↑/↓ and the shortcuts from reaching the Shorts
    range.addEventListener("pointerup", () => range.blur());
    $(".ss-mute", s).onclick = () => {
      player.video.muted = !player.video.muted;
      if (!player.video.muted && player.video.volume === 0) player.video.volume = 0.5;
    };
    syncShortVolume(s);
    slides.set(id, s);
    sc.append(s);
    io.observe(s);
  };
  let loadingMore = false, active = null, removeAudio = null, loadSeq = 0, fallbackPage = 1;
  const moreShorts = async () => {
    if (!alive() || loadingMore) return;
    loadingMore = true;
    try {
      // learned on this server from what you watch; popular Shorts if it has nothing yet
      const skip = [...slides.keys(), ...skipped].slice(-200).join(",");
      const r = await lib(`shorts/next?n=10&region=${REGION}&seq=1&seed=${[...slides.keys()][0] || ""}&skip=${skip}`, { quiet: true });
      const fresh = await filterShorts(r.items);
      if (!alive()) return;
      const before = slides.size;
      fresh.forEach((v) => {
        if(v.recReason) reasons.set(v.id,{recReason:v.recReason,mixSource:v.mixSource});
        addSlide(v.id, v.authorId);
      });
      if (slides.size <= before && !r.personal) throw 0;
    } catch {
      try {
        // Filtered pages still advance. Bound retries when search keeps returning hidden channels.
        const before = slides.size;
        for (let tries = 0; tries < 3 && alive() && slides.size <= before; tries++) {
          const r = norm(await api(`/api/v1/search?q=%23shorts&type=video&duration=short&region=${REGION}&sort=views&date=week&page=${fallbackPage}`, { ttl: 600000 }));
          if (!r.length) break;
          fallbackPage++;
          const fresh = await filterShorts(r.filter(isShortVideo));
          fresh.forEach(v => addSlide(v.id, v.authorId));
        }
      } catch { }
    }
    loadingMore = false;
    if (!alive()) return;
    if (!slides.size) {
      page.innerHTML = `<div class="empty"><p>${esc($t("Shorts 를 찾지 못했어요"))}</p></div>`;
      return;
    }
    // the first Short was the only one when it started: the next ones are prefetched now that they are here
    // (once its own answer is in, as below, so they don't hold it up)
    if (active && W.id === active.dataset.id) prefetchNext(W.id);
  };
  const nextIds = (id, count) => {
    const nx = [...slides.keys()], at = nx.indexOf(id);
    return at < 0 ? [] : nx.slice(at + 1, at + 1 + count);
  };
  const connection = navigator.connection;
  const depth = () => lookahead.depth(performance.now(), connection,
    settings.dataSaver || TV_DEVICE || document.hidden || navigator.onLine === false);
  const showing = (id) => alive() && id && player.info?.videoId === id && player.mode === "shorts";
  const warm = () => {
    const id = active?.dataset.id;
    if (!showing(id) || !started || player.native || player.live) return;
    const count = depth();
    const next = nextIds(id, count);
    if (player.video.paused || player.video.readyState < 3) {
      preloads.retain(next);
      return;
    }
    applied = count;
    preloads.warm(player.sp, next, player.capHeight(), count, settings.shortsAudioLang ?? settings.audioLang);
  };
  const syncDepth = () => {
    if (started && !player.live && !player.native && applied !== depth()) warm();
  };
  const onPlaying = () => {
    if (!showing(active?.dataset.id)) return;
    clearTimeout(stallTimer);
    started = true;
    warm();
  };
  const onWaiting = () => {
    if (!started || player.video.seeking || player.video.paused) return;
    clearTimeout(stallTimer);
    // Ignore brief decoder transitions and the initial wait at every swipe.
    stallTimer = setTimeout(() => {
      if (!started || !showing(active?.dataset.id) || player.video.paused ||
          player.video.seeking || player.video.readyState >= 3) return;
      lookahead.slow(performance.now());
      warm();
    }, 600);
  };
  const changed = () => {
    if (depth() === 0) preloads.clear();
    else warm();
  };
  player.video.addEventListener("playing", onPlaying);
  player.video.addEventListener("waiting", onWaiting);
  connection?.addEventListener?.("change", changed);
  document.addEventListener("visibilitychange", changed);
  addEventListener("online", changed);
  addEventListener("offline", changed);
  const prefetchNext = (id) => {
    if (!alive() || active?.dataset.id !== id) return;
    // Keep metadata lookups bounded until actual playback has started.
    const metadata = TV_DEVICE && !settings.dataSaver && !connection?.saveData ? 2 : Math.min(2, depth());
    nextIds(id, metadata).forEach(prefetch);
    warm();
  };
  const io = new IntersectionObserver((es) => {
    for (const e of es) if (e.isIntersecting && e.intersectionRatio > 0.6) activate(e.target);
  }, { root: sc, threshold: [0.6] });
  function skipBlocked(s) {
    const id = s.dataset.id;
    if (!slides.delete(id)) return;
    skipped.add(id);
    io.unobserve(s);
    authors.delete(id);
    reasons.delete(id);
    if (s === active) {
      ++loadSeq;
      active = cur = null;
      started = W.shortReady = false;
      removeAudio?.();
      removeAudio = null;
      preloads.clear();
      stopPlayer();
    } else if (W.id === id) {
      // The next slide owns the player element but is still waiting for its metadata.
      player.stop();
      W.id = W.info = W.v = null;
    } else if (player.info?.videoId === id) {
      player.video.pause();
    }
    s.remove();
    if (slides.size < 4) moreShorts();
  }
  const onBlock = author => {
    if (!alive()) return;
    if (channel === author) channel = null;
    for (const [id, slide] of slides) {
      if ((authors.get(id) || known.get(id)?.authorId) === author) skipBlocked(slide);
    }
    warm();
  };
  async function activate(s) {
    const requestedAt = performance.now();
    if (!alive() || active === s || !slides.has(s.dataset.id)) return;
    const id = s.dataset.id;
    const queuedAuthor = authors.get(id) || known.get(id)?.authorId;
    if (blocked(id, queuedAuthor)) return skipBlocked(s);
    const seq = ++loadSeq;
    player.cancelStartup();
    removeAudio?.();
    removeAudio = null;
    if (cur) saveProgress(true);
    W.shortReady = false;
    report();
    active = s;
    started = false;
    clearTimeout(stallTimer);
    const all = [...slides.keys()];
    const index = all.indexOf(id);
    lookahead.visit(index, performance.now());
    const count = depth();
    preloads.retain(count ? [id, ...nextIds(id, count)] : []);
    history.replaceState(history.state, "", `/shorts/${id}`);
    const media = s.querySelector(".ss-media");
    player.mode = "shorts";
    player.root.classList.add("shorts");
    player.root.classList.remove("mini", "theater");
    media.prepend(player.root);   // before the volume control, which shows with the player's controls (app.css)
    player.video.loop = true;
    if (all.length - index - 1 < MAX_SHORTS_AHEAD) moreShorts();
    const retry = () => {
      if (!alive() || seq !== loadSeq) return;
      active = null;
      activate(s);
    };
    let info, full, metadataMs;
    try {
      // as on the watch page: the full answer when it is here already (prefetched), else the quick one, so the
      // Short starts about half a second sooner; the channel's picture and the title in the app's language follow
      const began = performance.now();
      full = videoInfo(id);
      [info] = await Promise.all([firstVideoInfo(full, id), state.libReady]);
      if (!alive() || seq !== loadSeq) return;
      if (info.partial && !info.authorId && id !== openedId && Object.keys(state.blockedCh).length) info = await full;
      metadataMs = performance.now() - began;
    } catch (e) {
      if (!alive() || seq !== loadSeq) return;
      player.stop();
      const detail = player.metadataFailure("shorts", requestedAt, e);
      player.showErr(e.message, $t("다시 시도"), retry, detail);
      return;
    }
    if (!alive() || seq !== loadSeq) return;
    if (blocked(id, info.authorId) || blocked(id, queuedAuthor)) return skipBlocked(s);
    if (!info.authorId && queuedAuthor) info = { ...info, authorId: queuedAuthor };
    if (!info.authorId && id !== openedId && Object.keys(state.blockedCh).length) return skipBlocked(s);
    if (info.authorId) authors.set(id, info.authorId);
    prefetchNext(id);
    flushRecSig();   // a regular video that played until now
    W.sigId = null;
    W.id = id; W.info = info; W.full = null; W.v = remember([{...normVideo(info),...reasons.get(id),short:true}])[0]; W.sentMeta = false; W.lastSave = 0; W.unwatchedAt = null; W.watchedLocked = false; W.pl = null; W.plWait = false; W.plEnded = null; W.plSeq++;
    player.next = null; player.hasPrev = false;
    const loaded = await player.load(info, { start: 0, preloads, requestedAt, metadataMs, retry });
    if (!loaded || !alive() || seq !== loadSeq) return;
    W.shortReady = true;
    removeAudio = shortAudioPicker(media, () => seq === loadSeq && showing(id), warm);
    warm();
    if (!hasPos(id)) ensurePos(id);
    player.video.loop = true;
    watched = 0; lastT = 0; cur = { id, info };
    const fill = (i) => {
      const av = pickThumb(i.authorThumbnails, 88);
      s.querySelector(".ss-ch").innerHTML = `<a href="/channel/${esc(i.authorId)}" data-nav>${avatar(av, "sm")}<b dir="auto">${esc(i.author)}</b></a>${subBtn(i.authorId, i.author, av)}`;
      s.querySelector(".ss-t").textContent = i.title;
      s.querySelector(".like span").textContent = i.likeCount ? fmtCount(i.likeCount) : $t("좋아요");
    };
    fill(info);
    // started on the quick answer: the rest when the full one comes (still on this Short)
    if (info.partial) full.then((f) => {
      if (active !== s || seq !== loadSeq || W.id !== id || !f || f.error) return;
      if (blocked(id, f.authorId)) return skipBlocked(s);
      if (!f.authorId && info.authorId) f = { ...f, authorId: info.authorId };
      if (f.authorId) {
        W.v.authorId = f.authorId;
        authors.set(id, f.authorId);
      }
      if (f.author) W.v.author = f.author;
      info = W.info = f;
      if (cur?.id === id) cur.info = f;
      if (!W.v.authorThumb) W.v.authorThumb = pickThumb(f.authorThumbnails, 88);
      if (f.title) W.v.title = f.title;
      // the player too, and the lock screen: it started with the title the video was uploaded with
      if (f.title && player.info?.videoId === id && player.info.title !== f.title) {
        player.info.title = f.title;
        player.q(".ytp-title").textContent = f.title;
        player.mediaSession();
      }
      fill(f);
    }, () => { });
    s.querySelector(".like").classList.toggle("on", inList("likes", id));
    s.querySelector(".cmt").hidden = settings.hideComments;
    s.querySelector(".cmt span").textContent = $t("댓글");
    s.querySelector(".like").onclick = (e) => { const on = !e.currentTarget.classList.contains("on"); e.currentTarget.classList.toggle("on", on); setList("likes", W.v, on); };
    s.querySelector(".dis").onclick = (e) => { const on = !e.currentTarget.classList.contains("on"); e.currentTarget.classList.toggle("on", on); setList("dislikes", W.v, on, true); };
    s.querySelector(".shr").onclick = () => shareDialog(W.v);
    const menuVideo = W.v;
    s.querySelector(".more").onclick = (e) => videoMenu(e.currentTarget, menuVideo, { onBlock });
    s.querySelector(".cmt").onclick = () => {
      const sheet = el(`<div class="sheet"><div class="sheet-in"><div class="sheet-h"><b>${$t("댓글")}</b><button>${icon("close")}</button></div><div class="sheet-body"></div></div></div>`);
      document.body.append(sheet);
      sheet.querySelector("button").onclick = () => sheet.remove();
      sheet.onclick = (ev) => { if (ev.target === sheet) sheet.remove(); };
      renderComments(null, info, "top", sheet.querySelector(".sheet-body"));
    };
  }
  ids.forEach(id => addSlide(id));
  if (slides.size < 5) moreShorts();
  const go = (d) => { const all = [...sc.children]; const i = all.indexOf(active); const t = all[Math.max(0, Math.min(all.length - 1, i + d))]; t?.scrollIntoView({ behavior: "smooth" }); };
  $(".up", page).onclick = () => go(-1);
  $(".down", page).onclick = () => go(1);
  const onKey = (e) => {
    if (e.target.closest("input,textarea,select")) return;
    if (e.key === "ArrowDown") { e.preventDefault(); go(1); }
    if (e.key === "ArrowUp") { e.preventDefault(); go(-1); }
  };
  addEventListener("keydown", onKey, true);
  pageCleanup.push(() => {
    ++loadSeq;
    removeAudio?.();
    report();
    active = null;
    started = false;
    clearTimeout(stallTimer);
    player.video.removeEventListener("playing", onPlaying);
    player.video.removeEventListener("waiting", onWaiting);
    connection?.removeEventListener?.("change", changed);
    document.removeEventListener("visibilitychange", changed);
    removeEventListener("online", changed);
    removeEventListener("offline", changed);
    preloads.clear();
    player.video.removeEventListener("timeupdate", onTime);
    player.video.removeEventListener("volumechange", onVolume);
    removeEventListener("keydown", onKey, true);
    io.disconnect();
    player.video.loop = false;
    stopPlayer();
    W.shortReady = false;
    // Drop Shaka's references to managers consumed during this Shorts session.
    player.sp?.destroyAllPreloads?.().catch(() => {});
  });
}
