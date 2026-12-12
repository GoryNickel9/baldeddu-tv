// node tests/test_dearrow.mjs
import assert from "node:assert/strict";
import { setImmediate as tick } from "node:timers/promises";

const events = new EventTarget();
globalThis.addEventListener = events.addEventListener.bind(events);
globalThis.dispatchEvent = events.dispatchEvent.bind(events);
globalThis.MutationObserver = class { observe() {} };
const title = { textContent: "Original", title: "Original", getAttribute(k) { return this[k]; } };
const slot = { hidden: false };
const image = {
  src: "/original.jpg", parentElement: slot, dataset: {},
  getAttribute(k) { return this[k] ?? null; }, removeAttribute(k) { delete this[k]; },
};
let frame = null, size = 1280, miss = false, hold;
const requests = [];
image.after = node => { frame = node; };
globalThis.Image = class {
  classList = new Set();
  constructor() { this.naturalWidth = size; this.naturalHeight = size * 9 / 16; }
  async decode() {
    requests.push(this.src);
    if (hold) await hold;
    if (miss && (this.src.includes("/dapreview?") || this.src.startsWith("https:"))) throw Error("not cached");
  }
  remove() { frame = null; }
};
const card = {
  dataset: { vid: "dQw4w9WgXcQ" }, isConnected: true, classList: new Set(),
  matches: () => false, querySelector: s => s === ".t" ? title : s.includes("img") ? image : null,
};
card.classList.contains = () => false;
card.classList.remove = (...names) => names.forEach(name => card.classList.delete(name));
const body = { querySelectorAll: () => [card] };
globalThis.document = Object.assign(new EventTarget(), { documentElement: {}, body, ...body });
let calls = 0, data = {};
const counts = [];
globalThis.fetch = async (url, opts) => {
  if (url.startsWith("/api/p/yt/stats")) {
    if (opts.body) counts.push(...JSON.parse(opts.body).events);
    return Response.json({ account: "test", enabled: true });
  }
  if (url.startsWith("/api/")) return Response.json({});
  assert.equal(url, "https://sponsor.ajay.app/api/branding/5f6b");
  if (++calls === 1) return new Response("", { status: 503 });
  return Response.json(data);
};
const { branding, initDeArrow, pickBranding, thumbSlot, toggleOriginal, refreshDeArrow } = await import("../web/y/dearrow.js");
const { settings } = await import("../web/y/util.js");
const { initAccountStats, flushStats } = await import("../web/y/stats-events.js");
const interval = globalThis.setInterval;
globalThis.setInterval = () => {};
initAccountStats("test", { on: false });
globalThis.setInterval = interval;
await tick();
const id = card.dataset.vid;
assert.deepEqual(await Promise.all([branding(id), branding(id)]), [null, null]);
assert.equal(calls, 2);
assert.equal(pickBranding({ titles: [{ original: true, votes: 1 }, { title: "Ignored", votes: 0 }] }), null);
assert.equal(settings.dearrow, true);
assert.equal(settings.hideThumbs, true);
settings.hideThumbs = false;
assert.equal(settings.hideThumbs, false);
assert.equal(settings.dearrow, false);
settings.dearrow = true;
assert.equal(settings.hideThumbs, true);
settings.daFallback = "original";
initDeArrow();
await tick();
assert.equal(title.textContent, "Original");
assert.equal(image.getAttribute("src"), null);
await flushStats();
assert.deepEqual(counts, [], "unchanged titles and original thumbnails are not replacements");

const now = Date.now();
Date.now = () => now + 16 * 60 * 1000;
data[id] = { titles: [{ title: "The >iPhone", votes: 0 }], thumbnails: [{ timestamp: 0, locked: true }] };
settings.dearrow = false;
settings.dearrow = true;
await tick();
assert.equal(calls, 3);
assert.equal(title.textContent, "The iPhone");
const preview = "/api/p/yt/dapreview?remote=1&v=dQw4w9WgXcQ&t=0";
const extraction = "/api/p/yt/daframe?v=dQw4w9WgXcQ&t=0";
assert.deepEqual(requests, [preview]);
assert.equal(frame.src, preview);
await flushStats();
assert.deepEqual(counts.splice(0), [
  {kind:"features", attempts:1}, {kind:"features", titles:1}, {kind:"features", images:1},
]);
assert.equal(image.getAttribute("src"), null);
settings.dearrowThumbs = false;
await tick();
assert.equal(frame, null);
assert.equal(title.textContent, "The iPhone");
assert.equal(image.getAttribute("src"), null);
settings.daThumbServer = "https://cdn.example";
settings.dearrowThumbs = true;
await tick();
assert.equal(frame.src, "https://cdn.example/api/v1/getThumbnail?videoID=dQw4w9WgXcQ&time=0");
miss = true;
settings.daThumbServer = "https://cdn.example";
await tick();
assert.equal(frame.src, extraction);
miss = false;
assert.equal(image.getAttribute("src"), null);
settings.dearrow = true;
settings.dearrow = false;
await tick();
assert.equal(title.textContent, "Original");
assert.equal(title.title, "Original");
assert.equal(image.getAttribute("src"), null);

// A rejected thumbnail must keep the original hidden until the 720p frame is ready.
settings.daThumbServer = "https://dearrow-thumb.ajay.app";
size = 160;
card.dataset.daLength = "120";
settings.daFallback = "random";
await flushStats();
counts.length = 0;
settings.dearrow = true;
await tick();
assert.deepEqual(requests.slice(-2), [preview, extraction]);
await flushStats();
assert.deepEqual(counts.splice(0), [{kind:"features", attempts:1}, {kind:"features", titles:1}]);
assert.equal(image.getAttribute("src"), null);
assert.equal(frame, null);
size = 1280;
requests.length = 0;
settings.daService = "off";
await tick();
assert.deepEqual(requests, [extraction]);
assert.equal(frame.src, extraction);
settings.dearrow = false;
assert.equal(frame, null);
assert.equal(image.getAttribute("src"), null);
settings.daService = "all";
miss = true;
settings.dearrow = true;
await tick();
assert.deepEqual(requests.slice(-2), [preview, extraction]);
assert.equal(frame.naturalWidth, 1280);
assert(frame.classList.has("ld"), "a decoded frame must be visible with imgfx enabled");
settings.dearrow = false;

// Changing settings while a miss is in flight must not start an extraction.
let release;
hold = new Promise(resolve => { release = resolve; });
requests.length = 0;
settings.dearrow = true;
await tick();
settings.dearrow = false;
release();
await tick();
assert.deepEqual(requests, [preview]);
assert.equal(frame, null);

// Hidden originals never enter src. Only a successfully decoded replacement
// opens the slot, including when settings are synced onto an existing card.
miss = false;
settings.hideThumbs = true;
assert.doesNotMatch(thumbSlot("/original.jpg"), /\ssrc=/);
assert.equal(slot.hidden, true);
assert.equal(image.getAttribute("src"), null);
hold = new Promise(resolve => { release = resolve; });
settings.dearrow = true;
await tick();
assert.equal(slot.hidden, true);
assert.equal(title.textContent, "The iPhone");
release();
await tick();
assert.equal(slot.hidden, false);
assert.equal(frame.src, preview);
assert.equal(image.getAttribute("src"), null);
toggleOriginal(id);
assert.equal(title.textContent, "Original");
assert.equal(frame, null);
assert.equal(slot.hidden, true);
assert.equal(image.getAttribute("src"), null);
size = 160;
toggleOriginal(id);
await tick();
assert.equal(frame, null);
assert.equal(slot.hidden, true);
assert.equal(title.textContent, "The iPhone");
size = 1280;
settings.daNoAB = false;
card.dataset.daAb = "hqdefault_custom_1";
data[id].thumbnails = [{ original: true, votes: 1 }];
refreshDeArrow(id, true);
await tick();
assert.equal(image.getAttribute("src"), null);
assert.equal(slot.hidden, true);
assert.equal(frame, null);
settings.dearrow = false;
assert.equal(slot.hidden, true);
settings.hideThumbs = false;
assert.equal(image.src, "/original.jpg");
assert.equal(slot.hidden, false);
settings.hideThumbs = true;
assert.equal(settings.dearrow, false);
assert.equal(slot.hidden, true);
settings.hideThumbs = false;
settings.dearrow = true;
assert.equal(settings.hideThumbs, true);
assert.equal(slot.hidden, true);
settings.hideThumbs = false;
await tick();
assert.equal(settings.dearrow, false);
assert.equal(slot.hidden, false);
assert.equal(image.src, "/original.jpg");
assert.equal(frame, null);
assert.equal(title.textContent, "Original");

const { remoteThumb, preferences } = await import("../web/y/dearrow.js");
assert.equal(remoteThumb(id, 1, { daService:"off" }, false), null);
assert.equal(remoteThumb(id, 1, { daService:"lists" }, true), null);
assert.equal(remoteThumb(id, 1, { daService:"lists", daThumbServer:"https://cdn.example" }, false), "https://cdn.example/api/v1/getThumbnail?videoID=dQw4w9WgXcQ&time=1");
globalThis.sessionStorage = { getItem: () => "1" };
assert.equal(preferences(), false);
settings.daPrivateVotes = true;
assert.equal(preferences(), true);
console.log("dearrow: ok");
