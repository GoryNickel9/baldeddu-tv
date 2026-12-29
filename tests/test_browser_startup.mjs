import assert from "node:assert/strict";
import { getEventListeners } from "node:events";
import test from "node:test";
import { PlaybackMetrics } from "../web/y/playback-metrics.js";
import { ShortPreloads } from "../web/y/shorts-preload.js";
import { initAccountStats } from "../web/y/stats-events.js";
import { diagnostics } from "../web/y/performance.js";

globalThis.window = { requestIdleCallback() {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.document = Object.assign(new EventTarget(), { documentElement: { classList: { toggle() {} } } });
globalThis.addEventListener = document.addEventListener.bind(document);
globalThis.dispatchEvent = document.dispatchEvent.bind(document);
globalThis.fetch = async () => Response.json({ account: "test", enabled: true, startupFailures: true });
globalThis.setInterval = () => {};
const { Player } = await import("../web/y/player.js");
const tick = () => new Promise(resolve => setImmediate(resolve));
initAccountStats("test", { on: false });
await tick();

const noop = () => {};
const info = { videoId: "fake", client: "TEST", title: "title", description: "", lengthSeconds: 30 };
const config = () => ({ abr: { restrictions: {} }, streaming: {}, abrFactory: noop });
function player(load) {
  const events = [], errors = [], requests = [];
  const video = Object.assign(new EventTarget(), {
    pause: noop, paused: false, play() { this.dispatchEvent(new Event("playing")); return Promise.resolve(); },
  });
  const p = Object.assign(Object.create(Player.prototype), {
    video, events, errors, requests, metrics: new PlaybackMetrics(video, e => events.push(e)),
    root: { classList: { toggle: noop, remove: noop, add: noop } },
    sp: { configure: noop, getConfiguration: config, unload: async () => {},
      async load(src, start) { requests.push(src); return load(src, start); } },
    sponsor: { reset: noop, refresh: noop }, on: {}, q: () => ({ style: {} }),
    init: noop, hideEnd: noop, hideErr: noop, closeMenu: noop, drawSegs: noop, pickStoryboard: noop,
    startAudio: noop, rateTracks: noop, applyDefaultQuality: noop, dropWatch: noop, setupCaptions: noop,
    syncQualityLabel: noop, mediaSession: noop, capHeight: () => 1080,
    showErr(...args) { errors.push(args); },
  });
  p.bindVideo();
  return p;
}

const av1 = { type: 'video/mp4; codecs="av01.0.08M.08"', url: "/v", itag: "399",
  init: "0-7", index: "8-15", size: "1920x1080" };
const vp9 = { ...av1, type: 'video/webm; codecs="vp9"', itag: "248", size: "1080x1920" };
const avc = { ...av1, type: 'video/mp4; codecs="avc1.640028"', itag: "137", index: null };
function mediaSupport(t, check) {
  window.MediaSource = { isTypeSupported: check };
  t.after(() => { delete window.MediaSource; });
}

test("video and Shorts preload use the same indexed track supported by MSE", async t => {
  let supported;
  mediaSupport(t, mime => mime === supported);
  for (const track of [av1, vp9]) {
    supported = track.type;
    const data = { ...info, adaptiveFormats: [avc, av1, vp9] };
    const p = player(noop);
    const url = "/api/p/dash/fake.mpd?ready=" + track.itag;
    await p.load(data);
    assert.deepEqual(p.requests, [url]);
    p.sp.preload = async src => { p.requests.push(src); return null; };
    const q = new ShortPreloads(async () => data);
    q.warm(p.sp, ["fake"], 1080);
    await tick();
    assert.deepEqual(p.requests, [url, url]);
    q.clear();
  }
});

test("no ready hint for unsupported, unindexed, oversized or unavailable video", async t => {
  mediaSupport(t, mime => {
    if (mime === vp9.type) throw new Error("unavailable");
    return mime === av1.type;
  });
  const p = player(noop);
  await p.load({ ...info, adaptiveFormats: [avc, vp9, { ...av1, index: null }, { ...av1, url: "" },
    { ...av1, size: "3840x2160" }, { ...av1, itag: "399&other=1" },
    { ...av1, type: 'video/mp4; codecs="av01.0.12M.10"' }] });
  assert.deepEqual(p.requests, ["/api/p/dash/fake.mpd"]);
});

test("Shaka rejecting an advertised codec retries once with AVC, a timeout does not", async t => {
  mediaSupport(t, () => true);
  for (const code of [4032, 4036, 4012, 1003]) {
    const p = player(src => { if (src.includes("?ready=")) throw { code }; });
    const ok = await p.load({ ...info, adaptiveFormats: [av1, avc] });
    const timeout = code === 1003;
    assert.equal(ok, !timeout);
    const fast = "/api/p/dash/fake.mpd?ready=399";
    assert.deepEqual(p.requests, timeout ? [fast] : [fast, "/api/p/dash/fake.mpd"]);
    assert.deepEqual(p.events.map(e => e.event), [timeout ? "timeout" : "start"]);
  }
});

test("hover is a video start, with cold fallback and no override of seek/resume", async () => {
  for (const start of [0, 12]) {
    const handle = {};
    let cleared = 0;
    const starts = [];
    const p = player((src, time) => {
      starts.push(time);
      if (src === handle) throw new Error("expired preload");
    });
    p.hoverPreloads = { language: "", take: () => handle, clear() { cleared++; } };
    assert.equal(await p.load(info, { start }), true);
    const url = "/api/p/dash/fake.mpd";
    assert.deepEqual(p.requests, start ? [url] : [handle, url]);
    assert.deepEqual(starts, start ? [12] : [0, 0]);
    assert.equal(cleared, 1);
    assert.deepEqual(p.events.map(e => [e.format, e.event]), [["video", "start"]]);
  }
});

test("hover and click share the pending Shaka attachment", async () => {
  let finish, count = 0;
  const p = Object.create(Player.prototype);
  p.attachShaka = () => {
    count++;
    p.sp = {};
    return new Promise(resolve => { finish = resolve; });
  };
  const first = p.init();
  let ready = false;
  const second = p.init().then(() => { ready = true; });
  await tick();
  assert.equal(ready, false);
  finish();
  await Promise.all([first, second]);
  assert.equal(count, 1);
});

test("a rejected Shorts preload switches directly to the compatibility manifest", async t => {
  mediaSupport(t, () => true);
  const handle = {}, outcomes = [];
  const p = player(src => { if (src === handle) throw { code: 4032 }; });
  const preloads = { take: () => handle, outcome: ok => outcomes.push(ok) };
  assert.equal(await p.load({ ...info, adaptiveFormats: [vp9, avc] }, { preloads }), true);
  assert.deepEqual(p.requests, [handle, "/api/p/dash/fake.mpd"]);
  assert.deepEqual(outcomes, [false]);
  assert.deepEqual(p.events.map(e => e.event), ["start"]);
});

test("regular click adopts the pending pointerdown manager without a duplicate manifest", async () => {
  const p = player(noop);
  let finish, destroyed = 0;
  const manifests = [], restored = [];
  const handle = {
    configure: (key, value) => restored.push([key, value]),
    waitForFinish: () => new Promise(resolve => { finish = resolve; }),
    async destroy() { destroyed++; },
  };
  p.sp.preload = async url => { manifests.push(url); return handle; };
  p.hoverPreloads = new ShortPreloads(async () => ({ adaptiveFormats: [{}] }));
  p.hoverPreloads.warm(p.sp, [info.videoId], 1080);
  await tick();
  assert.equal(await p.load(info), true);
  finish();
  await tick();
  assert.deepEqual(manifests, ["/api/p/dash/fake.mpd"]);
  assert.deepEqual(p.requests, [handle]);
  assert.deepEqual(restored, [["abrFactory", noop]]);
  assert.equal(destroyed, 0);
  assert.equal(p.hoverPreloads.entries.size, 0);
  assert.deepEqual(p.events.map(e => [e.format, e.event]), [["video", "start"]]);
});

test("pending manager is discarded on swipe and cannot change the active load", async () => {
  let finish, destroyed = 0;
  const outcomes = [];
  const p = player(noop);
  p.sp.preload = async () => ({
    waitForFinish: () => new Promise(resolve => { finish = resolve; }),
    async destroy() { destroyed++; },
  });
  const preloads = new ShortPreloads(async () => ({ adaptiveFormats: [{}] }), null, ok => outcomes.push(ok));
  preloads.warm(p.sp, ["fake"], 1080);
  await tick();
  assert.equal(await p.load(info, { preloads }), true);
  finish();
  await tick();
  assert.equal(destroyed, 1);
  assert.deepEqual(outcomes, [false]);
  assert.deepEqual(p.requests, ["/api/p/dash/fake.mpd"]);
  assert.deepEqual(p.events.map(e => [e.format, e.event]), [["shorts", "start"]]);
});

test("preload deadline frees a slot, late readiness cannot restart the expired entry", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let destroyed = 0;
  const samples = [], order = [];
  const sp = { getConfiguration: config, async preload(url) {
    order.push(url);
    return { waitForFinish: () => new Promise(noop), async destroy() { destroyed++; } };
  } };
  const q = new ShortPreloads(async () => ({ adaptiveFormats: [{}] }), ms => samples.push(ms));
  q.warm(sp, ["a", "b", "c"], 1080, 3);
  await tick();
  t.mock.timers.tick(3200);
  await tick();
  assert.deepEqual(samples, [3200, 3200]);
  assert.equal(destroyed, 2);
  q.warm(sp, ["a", "b", "c"], 1080, 3);
  assert.equal(order.length, 3);
  assert.equal(q.take("a", sp, 1080), null);
  q.clear();
});

test("stuck handoff falls back once and successful recovery is one start", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const handle = {}, outcomes = [];
  const p = player(src => src === handle ? new Promise(noop) : undefined);
  const result = p.load(info, { preloads: { take: () => handle, outcome: ok => outcomes.push(ok) } });
  await tick();
  t.mock.timers.tick(2500);
  assert.equal(await result, true);
  t.mock.timers.tick(30000);
  assert.deepEqual(outcomes, [false]);
  assert.deepEqual(p.requests, [handle, "/api/p/dash/fake.mpd"]);
  assert.deepEqual(p.events.map(e => e.event), ["start"]);
});

test("a terminal DASH failure is counted once without a duplicate manifest request", async () => {
  for (const [status, event] of [[504, "timeout"], [502, "failed"]]) {
    const p = player(() => { throw { code: 1001, data: ["url", status] }; });
    assert.equal(await p.load(info), false);
    assert.deepEqual(p.requests, ["/api/p/dash/fake.mpd"]);
    assert.equal(p.errors.length, 1);
    assert.deepEqual(p.events.map(e => [e.event, e.method]), [[event, "direct"]]);
    assert.deepEqual(p.events[0].diagnostic, { phase: "manifest", http: status, shaka: 1001 });
    assert.match(p.errors[0][3], /Shaka 1001 · HTTP 50[24]/);
    assert.equal(JSON.stringify(p.events).includes("fake"), false);
  }
});

test("530 on the video API stays a metadata failure with no guessed cache status", async t => {
  const { api } = await import("../web/y/util.js");
  const p = player(noop);
  const savedFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = savedFetch; });
  globalThis.fetch = async () => new Response('<span class="cf-error-code">1033</span> private', { status: 530 });
  const err = await api("/api/v1/videos/abcdefghijk").catch(e => e);
  assert.match(p.metadataFailure("video", performance.now(), err), /HTTP 530 · Cloudflare 1033/);
  assert.deepEqual(p.events[0].diagnostic, { phase: "metadata", http: 530, edge: 1033 });
  assert.equal(p.events[0].event, "failed");
  assert.doesNotMatch(JSON.stringify(p.events), /private|abcdefghijk/);
  assert.doesNotMatch(p.metadataFailure("video", performance.now(), { status: 530 }), /1033/);
});

function tab(t) {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let now = 0;
  t.mock.method(performance, "now", () => now);
  const listeners = () => getEventListeners(document, "visibilitychange").length;
  const before = listeners();
  t.after(() => {
    delete document.hidden;
    assert.equal(listeners(), before, "startup must release its visibility listener");
  });
  return {
    switchTo(hidden) {
      document.hidden = hidden;
      document.dispatchEvent(new Event("visibilitychange"));
    },
    advance(ms) { now += ms; t.mock.timers.tick(ms); },
  };
}

test("background video waits for selection, starts once and excludes hidden time", async t => {
  const { switchTo, advance } = tab(t);
  const p = player(noop);
  switchTo(true);
  const result = p.load(info);
  await tick();
  advance(90000);
  assert.deepEqual([p.requests, p.errors, p.events], [[], [], []]);
  switchTo(false);
  assert.equal(await result, true);
  switchTo(true);
  advance(60000);
  switchTo(false);
  advance(30000);
  assert.deepEqual(p.requests, ["/api/p/dash/fake.mpd"]);
  assert.deepEqual(p.events.map(e => [e.event, e.ms]), [["start", 0]]);
  assert.deepEqual(p.errors, []);
});

test("replaced or stopped background loads cannot wake up on selection", async t => {
  const { switchTo, advance } = tab(t);
  const p = player(noop);
  switchTo(true);
  const first = p.load(info);
  const next = p.load({ ...info, videoId: "next" });
  assert.equal(await first, false);
  p.stop();
  assert.equal(await next, false);
  switchTo(false);
  await tick();
  advance(30000);
  assert.deepEqual([p.requests, p.errors, p.events], [[], [], []]);
});

test("hiding during loading defers play without a second manifest request", async t => {
  const { switchTo, advance } = tab(t);
  const manifest = Promise.withResolvers();
  const p = player(() => manifest.promise);
  const result = p.load(info);
  await tick();
  advance(750);
  switchTo(true);
  manifest.resolve();
  await tick();
  advance(45000);
  assert.deepEqual([p.events, p.errors], [[], []]);
  switchTo(false);
  assert.equal(await result, true);
  assert.equal(p.requests.length, 1);
  assert.deepEqual(p.events.map(e => [e.event, e.ms]), [["start", 750]]);
});

test("only visible time counts towards the video and live startup deadlines", async t => {
  const { switchTo, advance } = tab(t);
  for (const [liveNow, limit] of [[false, 15000], [true, 30000]]) {
    const p = player(() => new Promise(noop));
    const result = p.load({ ...info, liveNow });
    await tick();
    for (let i = 0; i < 2; i++) {
      advance(3000);
      switchTo(true);
      advance(60000);
      switchTo(false);
    }
    advance(limit - 6001);
    assert.deepEqual(p.errors, []);
    advance(1);
    assert.equal(await result, false);
    assert.deepEqual(p.events.map(e => [e.event, e.ms]), [["timeout", limit]]);
  }
});

test("a pending play resumes without a second play call or a late timeout", async t => {
  const { switchTo, advance } = tab(t);
  const p = player(noop);
  const play = t.mock.method(p.video, "play", () => new Promise(noop));
  assert.equal(await p.load(info), true);
  switchTo(true);
  advance(60000);
  switchTo(false);
  p.video.dispatchEvent(new Event("playing"));
  advance(30000);
  assert.equal(play.mock.callCount(), 1);
  assert.deepEqual([p.events, p.errors], [[], []]);
});

test("an existing playlist can advance in the background", async t => {
  const { switchTo } = tab(t);
  const p = player(noop);
  await p.load(info);
  switchTo(true);
  assert.equal(await p.load({ ...info, videoId: "next" }), true);
  assert.deepEqual(p.events.map(e => e.event), ["start", "start"]);
});

test("a hung load expires, a superseded load and late errors stay silent", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const reject = [];
  const p = player(() => new Promise((_, no) => reject.push(no)));
  const first = p.load(info);
  await tick();
  const second = p.load(info);
  await tick();
  assert.equal(await first, false);
  t.mock.timers.tick(15000);
  assert.equal(await second, false);
  reject.forEach(no => no(new Error("late")));
  await tick();
  assert.equal(p.errors.length, 1);
  assert.deepEqual(p.events.map(e => e.event), ["timeout"]);
});

test("legacy manifest alias only on a missing endpoint", async () => {
  const p = player(src => {
    if (src.endsWith(".mpd")) throw { code: 1001, data: [src, 404] };
  });
  assert.equal(await p.load(info), true);
  assert.deepEqual(p.requests, ["/api/p/dash/fake.mpd", "/api/manifest/dash/id/fake?local=true"]);
  assert.deepEqual(p.events.map(e => e.event), ["start"]);
});

test("autoplay policy is not a failed start, including after the deadline", async t => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const p = player(noop);
  p.showCtl = p.setIcons = noop;
  p.video.play = async () => { throw new DOMException("Gesture required", "NotAllowedError"); };
  await p.load(info);
  await tick();
  t.mock.timers.tick(30000);
  assert.deepEqual(p.events, []);
  assert.deepEqual(p.errors, []);
});

test("diagnostics show browser failures even with no successful starts", async () => {
  const controls = {};
  const box = {
    parentElement: { classList: { add: noop, remove: noop } },
    querySelector: id => controls[id] ??= {},
    replaceChildren: noop,
  };
  const row = { starts: 0, methods: { sabr: 0 }, failures: 0, timeouts: 0, stalls: 0, stallMs: 0 };
  const timings = { firstFrame: { samples: 3, meanMs: 370 } };
  const web = { video: row, live: row, shorts: { ...row, failures: 2, timeouts: 1 }, all: { ...row, failures: 2, timeouts: 1, timings } };
  const android = { all: row, video: row, shorts: row, live: row };
  web.all.recentFailures = [{ format: "shorts", phase: "metadata", method: "unknown", http: 530, edge: 1033, ms: 310, ageSeconds: 30 }];
  web.all.dashCache = { aging: { starts: 0, failures: 1 } };
  const report = { samples: [], uptime: 60, groups: web, clients: { web, android } };
  const win = globalThis.window;
  globalThis.window = new EventTarget();
  try {
    await diagnostics(box, async () => report, err => { throw err; }, "it", true);
    const html = controls["#results"].innerHTML;
    assert.match(html, /Metadati · HTTP 530 · Cloudflare 1033/);
    assert.match(html, /Oltre 15 min[\s\S]*100%/);
    assert.match(html, /Browser · Shorts[\s\S]*?<td>2<\/td><td>1<\/td>/);
    assert.match(html, /Dalla selezione al primo fotogramma<\/td><td>370 ms<\/td><td>3<\/td>/);
    assert.match(html, /App Android · Shorts[\s\S]*?<td>—<\/td><td>—<\/td>/);
    controls["#client"].onchange({ target: { value: "android" } });
    assert.doesNotMatch(controls["#results"].innerHTML, /Avvii falliti nel browser/);
    assert.doesNotMatch(controls["#results"].innerHTML, /Avvio nel browser/);
    assert.doesNotMatch(controls["#results"].innerHTML, /HTTP 530|Oltre 15 min/);
  } finally {
    window.dispatchEvent(new Event("pagehide"));
    globalThis.window = win;
  }
});
