import assert from "node:assert/strict";
import test from "node:test";
import { PlaybackMetrics, playbackMethod } from "../web/y/playback-metrics.js";
import { ShortPreloads } from "../web/y/shorts-preload.js";

test("one startup including metadata, one completed wait, no private identifiers", () => {
  let now = 400;
  const video = new EventTarget(), events = [];
  const metrics = new PlaybackMetrics(video, e => events.push(e), () => now);
  const emit = name => video.dispatchEvent(new Event(name));
  metrics.arm("video", "sabr", 100);
  emit("waiting");
  now = 600;
  emit("playing");
  emit("playing");
  now = 2000;
  emit("waiting");
  now = 2100;
  emit("waiting");
  now = 2300;
  emit("playing");
  assert.deepEqual(events, [
    { kind: "performance", format: "video", event: "start", ms: 500, method: "sabr" },
    { kind: "performance", format: "video", event: "stall", ms: 300, method: "sabr" },
  ]);
});

test("pause, seek, teardown and superseded loads never count as buffering", () => {
  let now = 100;
  const video = new EventTarget(), events = [];
  const metrics = new PlaybackMetrics(video, e => events.push(e), () => now++);
  const emit = name => video.dispatchEvent(new Event(name));
  metrics.arm("shorts", "direct", 10);
  emit("playing");
  for (const event of ["seeking", "pause", "ended", "error", "emptied"]) {
    emit("waiting");
    emit(event);
    emit("playing");
  }
  video.seeking = true;
  emit("waiting");
  video.seeking = false;
  emit("playing");
  metrics.reset();
  emit("playing");
  metrics.arm("video", "direct", 10);
  metrics.cancelStart();
  emit("playing");
  metrics.arm("live", "hls", 1000);
  emit("playing");
  assert.equal(events.length, 1);
});

test("playback method follows the chosen source over the original provider", () => {
  const info = { client: "WEB_SABR" };
  assert.equal(playbackMethod(info, true, "/api/p/yt/saved/file?id=test"), "local");
  assert.equal(playbackMethod(info, true, "/latest_version?id=test"), "direct");
  assert.equal(playbackMethod(info, true), "hls");
  assert.equal(playbackMethod({ liveNow: true, hlsUrl: "stream" }, false), "hls");
  assert.equal(playbackMethod(info, false), "sabr");
  assert.equal(playbackMethod({ adaptiveFormats: [{ url: "/companion/sabr?v=1" }] }), "sabr");
  assert.equal(playbackMethod({ client: "TV" }), "direct");
  assert.equal(playbackMethod({}), "unknown");
});

test("only materialized preloads count and ownership passes to the player exactly once", () => {
  const outcomes = [], sp = {}, manager = { destroy: async () => {} };
  const cache = new ShortPreloads(null, null, value => outcomes.push(value));
  cache.entries.set("pending", { sp, limit: 1080 });
  for (const id of ["evicted", "stale", "loaded"]) cache.entries.set(id, { manager, sp, limit: 1080 });
  cache.retain(["stale", "loaded"]);
  assert.equal(cache.take("stale", sp, 720), null);
  assert.equal(cache.take("loaded", sp, 1080), manager);
  assert.equal(cache.take("loaded", sp, 1080), null);
  cache.clear();
  assert.deepEqual(outcomes, [false, false]);
});
