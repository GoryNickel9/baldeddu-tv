import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// Load just the selection and read logic, without starting the Deno HTTP server.
const source = readFileSync(new URL("../server/sabr/sabr.mjs", import.meta.url), "utf8");
const { trackOptions, readPiece } = runInNewContext(
  source.slice(source.indexOf("function trackOptions("), source.indexOf("async function fetchFrom(")) +
  source.slice(source.indexOf("async function readPiece("), source.indexOf("const PENDING_MS")) +
  "({ trackOptions, readPiece })", { setTimeout, clearTimeout, PENDING_MS: 5 });

const audio = { hasAudio: true, bitrate: 128000 };
const low = { height: 144, bitrate: 85000 };
const hd = { height: 720, bitrate: 900000 };
const formats = [hd, audio, { height: 144, hasAudio: true, bitrate: 100 }, low];

test("a far seek keeps the selected audio and requests the cheapest video-only track", () => {
  const request = trackOptions(formats, audio, false, 300000);
  assert.equal(request.enabledTrackTypes, 0);
  assert.equal(request.videoFormat, low);
  assert.equal(request.audioFormat, audio);
  assert.equal(request.startTimeMs, 300000);
});

test("startup, a missing picture and a retry stay audio-only", () => {
  for (const opt of [trackOptions(formats, audio, false, 0),
    trackOptions([audio], audio, false, 4000), trackOptions(formats, audio, false, 4000, true)]) {
    assert.equal(opt.enabledTrackTypes, 1);
    assert.equal(opt.videoFormat, undefined);
    assert.equal(opt.audioFormat, audio);
  }
});

test("video requests keep their own format", () => {
  const opt = trackOptions([audio, low, hd], hd, true, 12000);
  assert.equal(opt.enabledTrackTypes, 2);
  assert.equal(opt.videoFormat, hd);
  assert.equal(opt.audioFormat, audio);
});

test("a stalled first read times out, a ready piece passes through and errors propagate", async () => {
  assert.equal(await readPiece({ read: () => new Promise(() => {}) }, true), null);
  const piece = { done: false, value: new Uint8Array([42]) };
  assert.equal(await readPiece({ read: async () => piece }, true), piece);
  await assert.rejects(readPiece({ read: async () => { throw Error("offline"); } }, true), /offline/);
});

test("concurrent range waiters share one fallback, and a superseded seek never retries", async () => {
  for (const replaced of [false, true]) {
    const attempts = [];
    const ensure = runInNewContext(source.slice(source.indexOf("function ensure("), source.indexOf("function track(")) +
      "\nensure", {
        NEAR: 6000000, failed: () => false, onDisk: () => 0,
        async fetchFrom(track, offset, back, run) {
          attempts.push(run.audioOnly);
          if (!run.audioOnly) {
            run.retryAudio = true;
            run.replaced = replaced;
          }
        },
      });
    const track = { wantWaiters: [], retryAt: 0 };
    ensure(track, 50000000, 1);
    ensure(track, 50000000, 2);
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(attempts, replaced ? [false] : [false, true]);
  }
});
