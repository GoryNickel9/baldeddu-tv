import assert from "node:assert/strict";
import test from "node:test";
import { PlaybackMetrics, playbackMethod, observeDash, startupDiagnostic } from "../web/y/playback-metrics.js";
import { ShortPreloads } from "../web/y/shorts-preload.js";

test("DASH timings use current foreground responses, not preloads, initialization or audio", t => {
  let now = 2, request, response;
  const active = { dashPath: "/api/p/dash/demo.mpd", timings: {} };
  let attempt = active;
  globalThis.location = { href: "https://example.test/" };
  t.after(() => { delete globalThis.location; });
  observeDash({
    registerRequestFilter(fn) { request = fn; },
    registerResponseFilter(fn) { response = fn; },
  }, { RequestType: { MANIFEST: 0, SEGMENT: 1 }, AdvancedRequestType: { MEDIA_SEGMENT: 1 } }, () => attempt, () => now);
  const send = (type, ctx, path = active.dashPath) => {
    request(type, { uris: [path] }, ctx);
    now += 10;
    response(type, {}, ctx);
  };
  send(0, { isPreload: true });
  send(0, {}, "/api/p/dash/other.mpd");
  assert.deepEqual(active.timings, {});
  send(0, {}, active.dashPath + "?ready=248");
  send(1, { type: 0, stream: { type: "video" } });
  send(1, { type: 1, stream: { type: "audio" } });
  send(1, { type: 1, isPreload: true, stream: { type: "video" } });
  assert.deepEqual(active.timings, { manifest: 10 });
  const ctx = { type: 1, stream: { type: "video" } };
  request(1, {}, ctx);
  attempt = null;
  response(1, {}, ctx);
  assert.equal(active.timings.segment, undefined);
  attempt = active;
  send(1, { ...ctx });
  assert.deepEqual(active.timings, { manifest: 10, segment: 10 });
});

test("DASH cache age belongs to the final foreground manifest, even without timing consent", t => {
  const active = { dashPath: "/api/p/dash/demo.mpd" };
  globalThis.location = { href: "https://example.test/" };
  t.after(() => { delete globalThis.location; });
  let request, response;
  observeDash({
    registerRequestFilter(fn) { request = fn; },
    registerResponseFilter(fn) { response = fn; },
  }, { RequestType: { MANIFEST: 0 } }, () => active);
  const start = ctx => request(0, { uris: [active.dashPath] }, ctx);
  const end = (ctx, value) => response(0, { headers: { "x-video-cache-age": value } }, ctx);
  const first = {}, second = {}, preload = { isPreload: true };
  start(first);
  start(second);
  end(second, "4915");
  end(first, "2");
  start(preload);
  end(preload, "0");
  assert.equal(active.cacheAge, 4915);
  assert.equal(active.phase, "tracks");
  for (const [value, expected] of [["0", 0], ["miss", "miss"], ["7200", undefined], ["url", undefined], [undefined, undefined]]) {
    const ctx = {};
    start(ctx);
    assert.equal(active.cacheAge, undefined);
    end(ctx, value);
    assert.equal(active.cacheAge, expected);
  }
});

test("signed addresses and bodies never enter diagnostics, and Shaka status stays separate", () => {
  const attempt = { phase: "play", cacheAge: 4915 };
  const url = "https://example.test/companion/videoplayback?private=secret";
  assert.deepEqual(startupDiagnostic(attempt, { code: 1001, data: [url, 403, "secret"] }),
    { phase: "segment", cacheAge: 4915, shaka: 1001, http: 403 });
  assert.deepEqual(startupDiagnostic(attempt, { code: 3016, data: ["private", 504] }),
    { phase: "play", cacheAge: 4915, shaka: 3016 });
  assert.deepEqual(startupDiagnostic({ phase: "manifest" }, { code: 1001, data: [url, 530, "error code: 1033\nsecret"] }),
    { phase: "segment", shaka: 1001, http: 530, edge: 1033 });
});

test("only successful starts carry the selected cache age, never subsequent stalls", () => {
  const video = new EventTarget(), events = [];
  const metrics = new PlaybackMetrics(video, e => events.push(e), () => 10);
  metrics.arm("video", "direct", 0, null, 0);
  metrics.playing();
  metrics.wait = 5;
  metrics.playing();
  assert.deepEqual(events.map(e => e.diagnostic), [{ cacheAge: 0 }, undefined]);
});

test("only one set of timings after playing and first frame, in either order", () => {
  for (const first of [true, false]) {
    let cb;
    const video = Object.assign(new EventTarget(), { requestVideoFrameCallback(fn) { cb = fn; return 1; } });
    const events = [];
    const m = new PlaybackMetrics(video, event => events.push(event), () => 180);
    m.arm("video", "direct", 10, { metadata: 40.2, segment: undefined });
    if (first) cb(200, { presentationTime: 192 });
    video.dispatchEvent(new Event("playing"));
    if (!first) cb(200, { presentationTime: 192 });
    video.dispatchEvent(new Event("playing"));
    assert.deepEqual(events.map(e => e.event), ["start", "timings"]);
    assert.deepEqual(events[1].timings, { metadata: 40, playFrame: 12, firstFrame: 182 });
    m.arm("shorts", "direct", 100, { metadata: 12 });
    m.cancelStart();
    cb(222, {});
    video.dispatchEvent(new Event("playing"));
    assert.equal(events.length, 2);
  }
});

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
  for (const id of ["evicted", "stale", "loaded"]) cache.entries.set(id, { manager, sp, limit: 1080, state: "ready" });
  cache.retain(["stale", "loaded"]);
  assert.equal(cache.take("stale", sp, 720), null);
  assert.equal(cache.take("loaded", sp, 1080), manager);
  assert.equal(cache.take("loaded", sp, 1080), null);
  cache.clear();
  assert.deepEqual(outcomes, [false, false]);
});
