import assert from "node:assert/strict";
import test from "node:test";

globalThis.window = { requestIdleCallback() {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.addEventListener = () => {};
globalThis.dispatchEvent = () => {};
globalThis.fetch = async () => Response.json({});
globalThis.document = { documentElement: { classList: { toggle() {} } } };
const { Player } = await import("../web/y/player.js");

function makePlayer(error) {
  const classes = new Set(["paused", "buffering"]);
  const video = Object.assign(new EventTarget(), {
    muted: false, volume: 0.37, paused: true, attempts: [],
    async play() {
      this.attempts.push(this.muted);
      if (error && this.attempts.length === 1) throw error;
      this.paused = false;
      this.dispatchEvent(new Event("play"));
    },
  });
  const player = Object.assign(Object.create(Player.prototype), {
    video, info: {}, classes,
    root: { classList: {
      add: name => classes.add(name),
      remove: (...names) => names.forEach(name => classes.delete(name)),
    } },
    metrics: { cancelled: false, cancelStart() { this.cancelled = true; } },
    setIcons() {}, autoHide() {}, bezel() {},
    onError(err) { this.error = err; },
  });
  player.bindVideo();
  return player;
}

test("blocked autoplay waits for Play without a silent retry or a volume change", async () => {
  const p = makePlayer(new DOMException("Gesture required", "NotAllowedError"));
  p.play();
  await Promise.resolve();
  assert.deepEqual(p.video.attempts, [false]);
  assert.equal(p.video.muted, false);
  assert.ok(p.metrics.cancelled);
  assert.deepEqual(p.classes, new Set(["paused", "play-blocked", "ctl"]));
  p.toggle();
  assert.deepEqual(p.video.attempts, [false, false]);
  assert.equal(p.video.volume, 0.37);
  assert.ok(!p.classes.has("play-blocked"));
});

test("allowed playback respects the viewer's mute choice", () => {
  for (const muted of [false, true]) {
    const p = makePlayer();
    p.video.muted = muted;
    p.play();
    assert.deepEqual(p.video.attempts, [muted]);
    assert.equal(p.video.paused, false);
  }
});

test("a late rejection for the previous video leaves the new one alone", async () => {
  const p = makePlayer(new DOMException("Gesture required", "NotAllowedError"));
  p.play();
  p.info = {};
  await Promise.resolve();
  assert.ok(!p.metrics.cancelled);
  assert.ok(!p.classes.has("play-blocked"));
});

test("aborts and unsupported media do not trigger muted playback", async () => {
  for (const name of ["AbortError", "NotSupportedError"]) {
    const err = new DOMException("Playback failed", name);
    const p = makePlayer(err);
    p.play();
    await Promise.resolve();
    assert.deepEqual(p.video.attempts, [false]);
    assert.ok(!p.classes.has("play-blocked"));
    assert.equal(p.error, name === "AbortError" ? undefined : err);
  }
});
