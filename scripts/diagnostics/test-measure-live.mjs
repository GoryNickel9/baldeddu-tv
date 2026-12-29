// Local integration fixture for the collector, not a playback benchmark.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdtemp, readFile, rm, rmdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { once } from "node:events";

const core = `
const video = Object.assign(new EventTarget(), {
  currentTime: 50, paused: true, seeking: false, readyState: 4, videoHeight: 720,
  buffered: { length: 1, start: () => 0, end: () => 100 },
  getVideoPlaybackQuality: () => ({totalVideoFrames: 12, droppedVideoFrames: 1})
});
export const player = {
  live: true, video, range: () => [0, 100],
  play() { video.paused = false; },
  seek(t) { video.currentTime = t; },
  menuAct(action, rate) {
    video.playbackRate = Number(rate);
    fetch('/live/private-segment?token=private-value');
  }
};`;
const server = createServer((req, res) => {
  if (req.url === "/api/p/auth/me") return res.end(JSON.stringify({accounts:false}));
  if (req.url === "/y/homelab-revision.txt") { res.writeHead(404); return res.end(); }
  if (req.url === "/y/core.js") {
    res.writeHead(200, {"Content-Type":"text/javascript"});
    return res.end(core);
  }
  res.writeHead(200, {"Content-Type":"text/html"});
  res.end("<title>private-title</title>");
});
const cwd = await mkdtemp(join(tmpdir(), "btv-live-test-"));
try {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const args = [resolve("scripts/diagnostics/measure-live.mjs"),
    "http://127.0.0.1:" + server.address().port, "aaaaaaaaaaa", "trial", "1", "25", "1.5"];
  await promisify(execFile)(process.execPath, args, {cwd, timeout: 120000});
  const file = join(cwd, "build/qa/live/trial.web.jsonl");
  const text = await readFile(file, "utf8");
  assert.doesNotMatch(text, /private-|aaaaaaaaaaa|127\.0\.0\.1/);
  const rows = text.trim().split("\n").map(line => JSON.parse(line));
  assert.equal(rows.at(-1).type, "complete");
  assert.ok(rows.some(x => x.type === "segment" && x.payload.status === 200));
  const samples = rows.filter(x => x.type === "sample");
  assert.ok(samples.length >= 2);
  assert.ok(samples.every(x => x.payload.lag === 25 && x.payload.speed === 1.5));
  console.log("Loopback collector, rate, delay and redaction OK");
} finally {
  server.close();
  await rm(join(cwd, "build/qa/live/trial.web.jsonl"), { force: true });
  for (const dir of ["build/qa/live", "build/qa", "build", "."]) {
    await rmdir(join(cwd, dir)).catch(e => { if (e.code !== "ENOENT") throw e; });
  }
}
