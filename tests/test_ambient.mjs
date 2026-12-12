import assert from "node:assert/strict";

globalThis.window = { requestIdleCallback() {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.addEventListener = () => {};
globalThis.dispatchEvent = () => {};
globalThis.fetch = async () => Response.json({});
globalThis.document = { documentElement: { classList: { toggle() {} } } };
const { Player } = await import("../web/y/player.js");
const { settings } = await import("../web/y/util.js");
const originalInterval = globalThis.setInterval, originalClear = globalThis.clearInterval;
try {
  const timers = new Set(), classes = new Set();
  globalThis.setInterval = fn => { timers.add(fn); return fn; };
  globalThis.clearInterval = fn => timers.delete(fn);
  let draws = 0, height = 1080;
  const canvas = {
    classList: { add: c => classes.add(c), remove: c => classes.delete(c) },
    isConnected: true, getContext: () => ({ drawImage() { draws++; } }),
  };
  const player = Object.assign(Object.create(Player.prototype), {
    video: { readyState: 4, paused: false }, mode: "default", curTrack: () => ({ height }),
  });
  const theme = name => { settings.theme = name; player.ambientTo(canvas); timers.forEach(fn => fn()); };
  theme("dark");
  assert.equal(timers.size, 0);
  assert.equal(draws, 0);
  for (const name of ["light", "spatial"]) {
    theme(name);
    assert.equal(timers.size, 1);
    assert.ok(classes.has("on"));
    theme("dark");
    assert.equal(timers.size, 0);
    assert.ok(!classes.has("on"));
  }
  assert.equal(draws, 2);
  height = 2160;
  theme("spatial");
  assert.ok(!classes.has("on"));
  assert.equal(draws, 2);
  player.ambientTo(null);
  assert.equal(timers.size, 0);
} finally {
  globalThis.setInterval = originalInterval;
  globalThis.clearInterval = originalClear;
}
