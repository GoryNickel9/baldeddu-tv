// node --expose-gc tests/test_sabr_stops.mjs [another sabr.mjs]
// A SABR fetch ends when its player is gone, also when YouTube keeps answering without a piece the file can use:
// the real fetchFrom, ensure, until and sweep with a stand-in stream that answers for ever.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

// Keep the memory regression active under the normal "node --test" command too.
if (!globalThis.gc) {
  execFileSync(process.execPath, ["--expose-gc", ...process.argv.slice(1)], { stdio: "inherit" });
  process.exit(0);
}

const src = readFileSync(process.argv[2] || new URL("../server/sabr/sabr.mjs", import.meta.url), "utf8").replace(/\r\n/g, "\n");
const cut = (a, b) => { const i = src.indexOf(a); assert.ok(i >= 0, a); return src.slice(i, src.indexOf(b, i)); };
const code = cut("function onDisk(t, n)", "\n") + "\n" + cut("function addRange(", "\n}\n") + "\n}\n"
  + cut("function trackOptions(", "\nasync function sweep()") + "\n" + cut("async function sweep()", "\n}\n") + "\n}\n";

const PIECE = 1e6;
let streams = [];
let mode = "none";      // none: answers with nothing for this file; same: one piece again and again; good: piece after piece; quiet: nothing at all
class SabrStream {
  constructor(o) {
    const kind = () => { const k = {}; k.stream = new ReadableStream({ start: (c) => { k.controller = c; } }); return { output: k }; };
    this.trackCollection = { video: kind(), audio: kind() };
    this.segmentBuffer = { pendingSegments: new Map(), finalizeSegment: () => this.trackCollection.video.output.controller.enqueue(new Uint8Array(PIECE)) };
    Object.assign(this, { o, dead: false, asked: 0, on() { } });
    streams.push(this);
  }
  start(o) {
    if (mode !== "quiet") this.run(Math.round(o.startTimeMs / 1000));
    return { videoStream: this.trackCollection.video.output.stream, audioStream: this.trackCollection.audio.output.stream };
  }
  async run(n) {
    while (!this.dead) {
      try { await this.o.fetchFunction("x"); this.asked++; } catch { /* tried again, as the library does */ }
      await new Promise((r) => setTimeout(r, 5));
      if (this.dead) break;
      if (mode === "none") { this.trackCollection.audio.output.controller.enqueue(new Uint8Array(10)); continue; }
      this.segmentBuffer.pendingSegments.set(1, { mediaHeader: { segmentByteRangeStart: 1000 + n * PIECE, segmentNum: n + 1, startMs: n * 1000 } });
      this.segmentBuffer.finalizeSegment(1);
      if (mode === "good") n++;
    }
  }
  async abort() { this.dead = true; for (const k of ["video", "audio"]) try { this.trackCollection[k].output.controller.error(new Error("Stream aborted")); } catch { } }
}
const build = new Function("resumable", "SabrStream", "buildSabrFormat", "prepare", "fetch", "Deno", "tracks", "sessions", "forbidden", "fkey", "log", "wake", "timeOf", "learnIndex",
  "getMinter", "turnedDown", "reloaded", "minter", "UA", "DIR", "AHEAD", "NEAR", "IDLE_MS", "DISK_MAX", "SESSION_MS", "setInterval", "lives", "liveSweep",
  code + "\nreturn { ensure, until, sweep, track, want };");
const tracks = new Map(), logs = [];
const written = [];
const fh = {
  seek: async () => {},
  async write(b) {
    // Track only data the reader has written, excluding pieces queued by the producer.
    written.push(new WeakRef(b.buffer));
    return b.length;
  },
  close() {},
};
const wake = (t) => { const w = t.waiters; t.waiters = []; for (const f of w) f(); };
const S = build((s) => s, SabrStream, (f) => ({ ...f, hasAudio: false }), async () => ({ formats: new Map([["1", { itag: 1, mimeType: "video/mp4" }]]), sabrUrl: "", ustreamer: "", ver: "1" }),
  async () => ({ status: 200 }), { open: async () => fh, SeekMode: { Start: 0 }, remove: async () => { } }, tracks, new Map(), new Map(), (f) => String(f.itag),
  (...a) => logs.push(a.join(" ")), wake, (t, n) => Math.max(0, (n - 1000) / PIECE) * 1000, () => { },
  async () => null, () => { }, async () => ({}), null, "", "", 24e6, 6e6, 20 * 60e3, 3e9, 4 * 3600e3, () => { }, new Map(), () => { });
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const running = () => streams.filter((s) => !s.dead).length;
async function waitFor(condition, maxMs = 5000) {
  const deadline = Date.now() + maxMs;
  while (!condition() && Date.now() < deadline) await pause(25);
}
const fresh = (vid) => { streams = []; const t = S.track(vid, { itag: 1, mimeType: "video/mp4", contentLength: 1e9 }); t.headEnd = 1000; return t; };

// 1. only answers without a piece for this file: the fetch gives up by itself
for (const m of ["none", "same"]) {
  mode = m;
  const t = fresh("a-" + m);
  S.ensure(t, 5e8, 1);
  await waitFor(() => streams.length && running() === 0);
  assert.equal(running(), 0, m + ": still downloading after " + streams[0].asked + " answers");
  assert.ok(streams[0].asked <= 25, m + ": " + streams[0].asked);
  assert.equal(t.fails, 1, m);
  t.dead = true;
}
// a player that reads on gets its pieces; one that pauses for long doesn't lose the fetch
{
  mode = "good";
  written.length = 0;
  const t = fresh("good");
  S.want(t, 1000, 1);
  for (let n = 0; n <= 15; n += 3) await S.until(t, 1000 + n * PIECE, 1);
  // Windows timers can round a 5 ms sleep up to a full system tick.
  await waitFor(() => streams[0].asked > 60 || !running());
  assert.ok(streams[0].asked > 60, "asked " + streams[0].asked);
  assert.equal(running(), 1, "a waiting fetch was stopped");
  // Follow the same download in order. A long seek would replace it, releasing
  // the old reader's memory before the check.
  for (let n = 16; n <= 260; n += 4) {
    S.want(t, 1000 + n * PIECE, n);
    await S.until(t, 1000 + n * PIECE, n);
  }
  assert.deepEqual([streams.length, t.fails], [1, 0]);
  assert.ok(written.length > 250, `only ${written.length} pieces written`);
  await pause(50);
  globalThis.gc();
  await pause(0);
  globalThis.gc();
  const held = written.filter(ref => ref.deref() !== undefined).length;
  console.log(`SABR: ${held} of ${written.length} written buffers still reachable`);
  assert.ok(held < 10, "written video retained by active reader");
  assert.equal(running(), 1);
  t.used = 0;
  await S.sweep();
  await pause(50);
  assert.equal(running(), 0);
}
// 2. the format is swept while its fetch waits for a piece that never comes
mode = "quiet";
{
  const t = fresh("b");
  S.ensure(t, 5e8, 1);
  await pause(50);
  assert.equal(running(), 1);
  t.used = 0;
  await S.sweep();
  await pause(50);
  assert.equal(running(), 0, "a swept format's fetch goes on");
}
// 3. taken over by a request for another place: the old one ends, and says nothing about the format
{
  const t = fresh("c");
  S.ensure(t, 5e8, 1);
  await pause(50);
  S.ensure(t, 1e8, 2);
  await waitFor(() => streams.length === 2 && streams[0].dead);
  assert.deepEqual(streams.map((s) => s.dead), [true, false], "a fetch taken over goes on");
  assert.equal(t.fails, 0);
  t.used = 0;
  await S.sweep();
  await pause(50);
  assert.equal(running(), 0);
}
// A quiet live stream has no next segment to drive the idle check. Recent audio
// requests keep the pair alive even if the viewer stopped requesting video.
{
  streams = [];
  let tick, cleared = false;
  const audio = { used: Date.now() };
  const video = { vid: "live", f: { itag: 1 }, used: 0, runId: 0, fails: 0 };
  const mocks = {
    SabrStream, prepare: async () => ({ formats: new Map() }), buildSabrFormat: f => f,
    liveFormats: () => ({ audio: {} }), liveTrack: () => audio, liveAudio: () => audio,
    getMinter: async () => ({ m: { mintAsWebsafeString: async () => "" } }),
    Deno: { env: { get() {} } }, LIVE_IDLE_MS: 60000,
    setInterval(fn) { tick = fn; return 42; },
    clearInterval(id) { assert.equal(id, 42); cleared = true; },
    liveWake() {}, log() {},
  };
  const liveRun = new Function(...Object.keys(mocks),
    cut("async function liveRun(", "\nasync function liveReady(") + "\nreturn liveRun;")(...Object.values(mocks));
  const finished = liveRun(video);
  await waitFor(() => tick);
  tick();
  assert.equal(running(), 1);
  audio.used = 0;
  tick();
  await finished;
  assert.equal(running(), 0);
  assert.equal(video.fails, 0);
  assert.ok(cleared && !video.running);
}
console.log("SABR fetches stop: ok");
process.exit(0);
