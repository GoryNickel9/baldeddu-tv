import assert from "node:assert/strict";
import { createHash, webcrypto } from "node:crypto";
import { homeSource, observeHomeStats } from "../web/y/stats-home.js";
import { linkHomePlayback, flushStats, initAccountStats, mediaCounter, setStatsConsent } from "../web/y/stats-events.js";

globalThis.document = new EventTarget();
globalThis.window = new EventTarget();
let focused = true;
document.hasFocus = () => focused;
globalThis.addEventListener = window.addEventListener.bind(window);
globalThis.setInterval = () => {};
globalThis.crypto ??= webcrypto;
const account = "alice", privacy = { on: false };
const timers = new Set(), observed = new Set(), listeners = new Map(), events = [];
globalThis.fetch = async (_, options) => {
  if (options.body) events.push(...JSON.parse(options.body).events);
  return Response.json({account, enabled:true});
};
initAccountStats(account, privacy);
await new Promise(resolve => setImmediate(resolve));
const tick = () => [...timers].forEach(fn => fn());
globalThis.setTimeout = (fn, delay) => {
  assert.equal(delay, 1000);
  timers.add(fn);
  return fn;
};
globalThis.clearTimeout = fn => timers.delete(fn);
let intersection, change, queued = [];
globalThis.IntersectionObserver = class {
  constructor(cb, opts) { intersection = cb; assert.equal(opts.threshold, .5); }
  observe(el) { observed.add(el); }
  unobserve(el) { observed.delete(el); }
  disconnect() { observed.clear(); }
  takeRecords() { return queued.splice(0); }
};
globalThis.MutationObserver = class {
  constructor(cb) { change = cb; }
  observe() {}
  disconnect() {}
};
const card = vid => ({ isConnected: true, dataset: {vid}, matches: () => true, closest: () => null });
const first = card("abc12345678"), second = card("bbc12345678"), third = card("cbc12345678");
const short = { ...card("sss12345678"), closest: selector => selector === ".shorts-shelf" };
const resume = { ...card(), dataset:{id:"rrr12345678"} };
let cards = [first, short, second, resume];
const root = {
  addEventListener(name, fn) { listeners.set(name, fn); },
  removeEventListener(name) { listeners.delete(name); },
  querySelectorAll: () => cards,
};
const videos = new Map([
  [first.dataset.vid, { mixSource:"related" }],
  [second.dataset.vid, { mixSource:"private", recReason:{ignored:2}, live:true }],
]);
const visible = (target, ratio) => intersection([{target, isIntersecting:true, intersectionRatio:ratio}]);
const click = (item, button = 0) => listeners.get(button ? "auxclick" : "click")({
  target: {closest: () => ({closest: () => item})}, button,
});
const cleanup = [];
observeHomeStats(root, videos, account, cleanup, "all");
assert(observed.has(first));
visible(first, .49);
tick();
visible(first, .5);
assert.equal(timers.size, 1);
queued.push({target:first, isIntersecting:true, intersectionRatio:.49});
tick();
click(first); // a fast tap cannot synthesize a qualified exposure
await flushStats();
assert.deepEqual(events, []);
visible(first, .5);
document.hidden = true;
document.dispatchEvent(new Event("visibilitychange"));
tick();
assert.equal(timers.size, 0);
await flushStats();
document.hidden = false;
document.dispatchEvent(new Event("visibilitychange"));
tick();
visible(first, .8);
tick();
click(first);
click(first, 1);
await flushStats();
const impression = events[0].impression;
assert.match(impression, /^[a-f0-9]{32}$/);
assert.deepEqual(events, [
  {kind:"home", shown:1, source:"related", position:1, surface:"all", platform:"web",
    format:"video", algorithm:"v1", impression, item:createHash("sha256").update("alice:abc12345678").digest("hex")},
  {kind:"home", opened:1, impression},
]);
let now = 0, track = {id:first.dataset.vid, kind:"video"};
const media = {currentTime:0, duration:100, readyState:4};
const playback = [];
const counter = mediaCounter(media, () => track, e => playback.push(e), () => now);
const play = () => {
  counter.sample({type:"playing"});
  now += 1000;
  media.currentTime++;
  counter.sample({type:"timeupdate"});
};
play();
assert.equal(playback.at(-1).impression, impression);
track = {id:"unrelated", kind:"video"};
play();
assert(!playback.at(-1).impression);
track = {id:first.dataset.vid, kind:"video"};
play();
assert(!playback.at(-1).impression);

linkHomePlayback(first.dataset.vid, impression);
track = {id:first.dataset.vid, kind:"music"};
const beforeLegacy = playback.length;
play();
assert.equal(playback.length, beforeLegacy);
assert(!playback.at(-1).impression);
track = {id:first.dataset.vid, kind:"video"};
play();
assert(!playback.at(-1).impression);

visible(second, .6);
visible(short, .97);
visible(resume, 1);
tick();
click(short, 1);
await flushStats();
assert.deepEqual(events.slice(2, 5).map(e => [e.position, e.format, e.surface, e.source]), [
  [2, "live", "all", "unknown"], [1, "shorts", "shorts", "shorts"], [1, "video", "all", "continue"],
]);
assert.equal(events[5].impression, events[3].impression);
assert(!JSON.stringify(events).includes("12345678"));
assert(!JSON.stringify(events).includes("repeat"));
cards = [third];
change([{addedNodes:[third], removedNodes:[first, second, short, resume]}]);
assert.deepEqual([...observed], [third]);
visible(third, 1);
privacy.on = true;
window.dispatchEvent(new Event("incognito-change"));
tick();
click(third);
privacy.on = false;
setStatsConsent(account, true);
click(third);
await flushStats();
assert.equal(events.length, 6);
assert.equal(timers.size, 1);
focused = false;
window.dispatchEvent(new Event("blur"));
assert.equal(timers.size, 0);
focused = true;
window.dispatchEvent(new Event("focus"));
tick();
visible(third, .1);
click(third);
await flushStats();
assert.equal(events.length, 7);
visible(third, .9);
tick();
await flushStats();
assert.notEqual(events.at(-1).impression, events.at(-2).impression);
cleanup.pop()();
assert.equal(listeners.size + observed.size + timers.size, 0);
for (const [surface, source] of [["group","subscriptions"], ["recent","subscriptions"], ["new","unknown"], ["discover","trending"]]) {
  observeHomeStats(root, videos, account, cleanup, surface);
  visible(third, 1);
  tick();
  await flushStats();
  assert.equal(events.at(-1).surface, surface);
  assert.equal(events.at(-1).source, source);
  cleanup.pop()();
}
assert.equal(homeSource({src:"kw",mixSource:"discovery"}), "discovery");
assert.equal(homeSource({why:"near"}), "discovery");
assert.equal(homeSource({why:"sub"}), "subscriptions");
assert.equal(homeSource({src:"rel"}), "related");
assert.equal(homeSource({src:"trend"}), "trending");
