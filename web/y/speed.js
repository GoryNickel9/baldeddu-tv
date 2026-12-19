// Temporary playback adjustments never change the configured default.
export const SPEEDS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

const rate = (r) => (Number.isFinite(+r) && +r > 0 ? +r : 0);

export function startRate(def) {
  return rate(def) || 1;
}

// Keep fast DVR playback until the final seconds of the seekable live window.
export function caughtUpToLive(end, position, speed) {
  return speed > 1 && end > 0 && end - position <= 3;
}

/** Whether a rate change is a speed the viewer picked. Not one: while a video is still loading (loading resets
 *  the rate), while held down for 2x, a rate of 0 (the player waiting for data) or one that didn't change
 *  (a late event for the rate the load set). */
export function isPick(r, last, { loading = false, held = false } = {}) {
  return !loading && !held && rate(r) > 0 && r !== last;
}
