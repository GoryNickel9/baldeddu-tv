// the answer, or null when it fails or takes longer than ms
export function withTimeout(p, ms) {
  let t;
  return Promise.race([
    Promise.resolve(p).catch(() => null),
    new Promise((r) => { t = setTimeout(() => r(null), ms); }),
  ]).finally(() => clearTimeout(t));
}

// the server ordered Home and has something to show
export const serverHomeUsable = (r) => !!(r && Array.isArray(r.items) && r.items.length > 0);

// the account learns from regular videos: both of its switches are on
export const recOn = (rec) => !!(rec?.learn && rec?.home);

// one viewing's watch time, for the account's recommendations: only what is watched with the switches on counts.
// Switching them on or off starts the viewing anew, so nothing watched before counts
export function recTick(w, on, dt, now) {
  if (on !== w.sigOn) { w.sigOn = on; recRestart(w, now); }
  else if (on && dt > 0 && dt <= 1.5) w.sigT += dt;
}

// a new viewing from now, as after resetting what was learned: nothing watched before counts
export function recRestart(w, now) {
  Object.assign(w, { sigT: 0, sigAt: now, sigSent: false });
}

// a hidden tab ends the viewing only when the video has ended: a paused one may still be watched to the end
export const recDoneOnHide = (video) => !!video?.ended;
