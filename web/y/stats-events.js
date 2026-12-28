// The queue belongs to one signed-in page. Never persist it in shared browser storage.
const endpoint = "/api/p/yt/stats";
const pending = [], trackers = [];
let account = "", allowed = false, incognito, activeBatch, sending, generation = 0;
let today = null;
let stallMethods = false;
let startupFailures = false;
let startupTimings = false;
let startupDiagnostics = false;

export function timingsEnabled() {
  return startupTimings && statsEnabled();
}

export const randomId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
  x => x.toString(16).padStart(2, "0")).join("");

// A browser profile gets a different ID for each account on this origin. There is
// no hardware fingerprint, and no new device on the server until an event arrives.
export function statsDevice(user, create = false) {
  if (!user || incognito?.on) return "";
  try {
    const key = "yt.statsDevice." + user;
    let id = localStorage.getItem(key);
    if (!/^[a-f0-9]{32}$/.test(id || "")) {
      if (!create) return "";
      id = randomId();
      localStorage.setItem(key, id);
    }
    return id;
  } catch {
    // When persistent storage is blocked, contribute only to the account total.
    return "";
  }
}

function deviceName() {
  const agent = globalThis.navigator?.userAgent || "";
  const browser = /Edg[A-Za-z]*\//.test(agent) ? "Edge" : /Firefox|FxiOS/.test(agent) ? "Firefox"
    : /Chrome|CriOS/.test(agent) ? "Chrome" : /Safari/.test(agent) ? "Safari" : "Web";
  const os = /Android|iPhone|iPad|Windows|Macintosh|Linux/.exec(agent)?.[0];
  return os ? browser + " (" + os + ")" : browser;
}

export function statsEnabled() {
  return !!account && allowed && !incognito.on;
}

// Only the server knows today's combined total and the account's day boundary.
// Never add queued seconds here or store daily totals on this device.
export function statsToday() {
  return statsEnabled() ? today : null;
}

function updateToday(data) {
  const available = !!today;
  if (!statsEnabled()) today = null;
  else if (data?.account === account && data.enabled === true && /^\d{4}-\d{2}-\d{2}$/.test(data.today)
      && Number.isSafeInteger(data.todaySeconds) && data.todaySeconds >= 0
      && (!today || data.today > today.day || (data.today === today.day && data.todaySeconds >= today.seconds))) {
    today = { day: data.today, seconds: data.todaySeconds };
  }
  if (available !== !!today) document.dispatchEvent(new Event("stats-availability"));
}

export function recordStat(event) {
  if (!statsEnabled() || pending.length >= 300) return false;
  if (event.kind === "performance" && event.event === "timings" && !startupTimings) return false;
  // An unsupported event would invalidate the entire batch on older servers.
  if (!startupFailures && event.kind === "performance" &&
      (event.event === "failed" || event.event === "timeout")) return false;
  if (!startupDiagnostics && event.kind === "performance" && event.diagnostic) {
    event = { ...event };
    delete event.diagnostic;
  }
  // Servers predating Android diagnostics reject a method on a stall, including
  // all unrelated statistics sharing that batch.
  if (!stallMethods && event.kind === "performance" && event.event === "stall") {
    event = { ...event };
    delete event.method;
  }
  pending.push(event);
  if (pending.length === 100) void flushStats();
  return true;
}

// The token only follows one same-tab navigation. No ID or token is persisted.
let destination;
export function linkHomePlayback(id, impression) {
  destination = statsEnabled() ? { id, impression, expires: performance.now() + 60000 } : null;
}

function claimHomePlayback(track) {
  if (!destination) return;
  const target = destination;
  destination = null;
  if (target.id === track.id && performance.now() < target.expires) return target.impression;
}

export function setStatsConsent(user, enabled, data) {
  if (user !== account || !user) return;
  const wasAllowed = allowed;
  generation++;
  allowed = enabled === true && !incognito.on;
  stallMethods = allowed && data?.account === account && data.androidPerformance === true;
  startupFailures = allowed && data?.account === account && data.startupFailures === true;
  startupTimings = allowed && data?.account === account && data.startupTimings === true;
  startupDiagnostics = allowed && data?.account === account && data.startupDiagnostics === true;
  if (!allowed) {
    destination = null;
    pending.length = 0;
    activeBatch = null;
    trackers.forEach(t => t.reset());
  }
  updateToday(data);
  if (wasAllowed !== allowed) document.dispatchEvent(new Event("stats-consent"));
}

async function checkConsent() {
  const request = ++generation;
  if (!account || incognito.on) return;
  try {
    const response = await fetch(endpoint + "?control=1", { cache: "no-store" });
    const data = response.ok && await response.json();
    if (request === generation) setStatsConsent(account, data && data.account === account && data.enabled, data);
  } catch { /* No collection until the account has been verified. */ }
}

async function send() {
  while (statsEnabled() && (activeBatch || pending.length)) {
    if (!activeBatch) {
      const device = statsDevice(account, true);
      const body = { account, batch: randomId(), events: pending.splice(0, 100) };
      if (device) Object.assign(body, { device, deviceName: deviceName() });
      activeBatch = { body: JSON.stringify(body), attempts: 0 };
    }
    const current = activeBatch;
    current.attempts++;
    try {
      const response = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" },
        body: current.body, keepalive: true });
      if (current !== activeBatch) return;
      if ([401, 403].includes(response.status)) return setStatsConsent(account, false);
      if (!response.ok) throw new Error("Statistics unavailable");
      const data = await response.json();
      if (current !== activeBatch) return;
      activeBatch = null;
      if (data.account !== account || !data.enabled) return setStatsConsent(account, false);
      updateToday(data);
    } catch {
      // Retrying the identical batch prevents counting it twice after an interrupted response.
      if (current === activeBatch && current.attempts >= 3) activeBatch = null;
      return;
    }
  }
}

export function flushStats() {
  trackers.forEach(t => t.sample());
  if (!sending) sending = send().finally(() => { sending = null; });
  return sending;
}

export function initAccountStats(user, privacy) {
  if (!user || account) return;
  account = user;
  incognito = privacy;
  addEventListener("incognito-change", () => {
    setStatsConsent(user, false);
    void checkConsent();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) void flushStats();
    else void checkConsent();
  });
  addEventListener("pagehide", () => { void flushStats(); });
  setInterval(() => { if (statsEnabled()) void flushStats(); }, 20000);
  setInterval(() => { if (!document.hidden) void checkConsent(); }, 120000);
  void checkConsent();
}

// Only advance while media progresses. Wall time excludes pauses, seeks and buffering.
// The media id stays in memory and is used only to detect changes of track.
export function mediaCounter(media, describe, accept, clock = () => performance.now()) {
  let impression, track, last, position, remainder = 0, complete = false, started = false, watched = 0, fraction = 0;
  function reset() {
    impression = track = last = position = null;
    remainder = watched = fraction = 0;
    started = complete = false;
  }
  function sample(event) {
    const next = describe();
    const now = clock();
    const type = event?.type;
    if (track && (track.id !== next?.id || track.kind !== next?.kind)) {
      if (started && track.kind === "shorts" && fraction < .2) accept({ kind: "shorts", skipped: 1 });
      reset();
    }
    if (!next?.id) return;
    if (next.kind !== "video" && next.kind !== "shorts") {
      destination = null;
      return;
    }
    if (!track || destination?.id === next.id) impression = claimHomePlayback(next);
    track = next;
    const pos = media.currentTime;
    const stopped = ["waiting", "pause", "ended"].includes(type) || media.paused || media.ended;
    if (media.seeking || type === "seeking" || type === "emptied" || !Number.isFinite(pos)) {
      last = null;
      return;
    }
    const moved = last !== null && last !== undefined && pos > position;
    if (moved) {
      // A stalled background tab cannot claim more than the time the track actually played.
      const rate = media.playbackRate || 1;
      const elapsed = Math.min(300, (now - last) / 1000, (pos - position) / rate);
      remainder += elapsed;
      watched += elapsed * rate;
      const seconds = Math.floor(remainder);
      const event = { kind: track.kind };
      if (seconds > 0) { event.seconds = seconds; remainder -= seconds; }
      if (!started) event.views = 1;
      if (Number.isFinite(media.duration) && media.duration > 0) {
        fraction = watched / media.duration;
        if (!complete && fraction >= .8) event.finished = 1;
      }
      if (event.views || event.seconds || event.finished) {
        if (/^UC[\w-]{22}$/.test(track.channel || "")) {
          event.channel = track.channel;
          event.name = Array.from(String(track.name || "").replace(/[\x00-\x1f\ud800-\udfff]/gu, " ")).slice(0, 120).join("");
        }
        if (impression) event.impression = impression;
        if (accept(event)) { started = true; complete ||= !!event.finished; }
      }
    }
    position = pos;
    last = stopped || media.readyState < 2 ? null : now;
    if (type === "ended") reset();
  }
  return { sample, reset };
}

export function trackMedia(media, describe) {
  const counter = mediaCounter(media, describe, recordStat);
  const sample = event => statsEnabled() ? counter.sample(event) : counter.reset();
  trackers.push({ sample, reset: counter.reset });
  for (const type of ["playing", "pause", "ended", "seeking", "seeked", "waiting", "emptied", "timeupdate"]) {
    media.addEventListener(type, sample);
  }
}
