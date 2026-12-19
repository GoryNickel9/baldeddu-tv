// Durations are whole seconds. A live window and a scheduled premiere have no final length.
export function videoSeconds(v) {
  if (!v || v.live || v.upcoming) return 0;
  const seconds = Math.floor(v.len);
  return Number.isSafeInteger(seconds) && seconds > 0 ? seconds : 0;
}

export function playlistTime(seconds, partial) {
  if (!seconds && partial) return "--:--:--";
  const parts = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60];
  return (partial ? "≥ " : "") + parts.map(n => String(n).padStart(2, "0")).join(":");
}

// Count repeated entries separately, but look up each missing video only once.
// Work on the rows of this render only. A list edit or navigation replaces them.
export async function fillDurations(videos, lookup, active, paint) {
  const missing = new Map();
  for (const [i, v] of videos.entries()) {
    if (videoSeconds(v) || v.live || v.upcoming || !/^[\w-]{11}$/.test(v.id)) continue;
    if (!missing.has(v.id)) missing.set(v.id, []);
    missing.get(v.id).push(i);
  }
  const jobs = missing.entries();
  async function worker() {
    for (const [id, indices] of jobs) {
      if (!active()) return;
      let seconds;
      try { seconds = videoSeconds(await lookup(id)); }
      catch { continue; } // Unavailable video. Leave its placeholder and the partial total.
      if (!active()) return;
      if (seconds) paint(indices, seconds);
    }
  }
  await Promise.all([worker(), worker()]);
}
