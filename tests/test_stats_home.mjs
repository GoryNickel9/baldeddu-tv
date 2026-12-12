import assert from "node:assert/strict";
import { observeHomeStats } from "../web/y/stats-home.js";

globalThis.document = new EventTarget();
globalThis.window = new EventTarget();
const timers = new Set(), observed = new Set(), listeners = new Map(), events = [];
const tick = () => [...timers].forEach(fn => fn());
globalThis.setTimeout = (fn, delay) => {
  assert.equal(delay, 1500);
  timers.add(fn);
  return fn;
};
globalThis.clearTimeout = fn => timers.delete(fn);
let intersection, change, allowed = true;
globalThis.IntersectionObserver = class {
  constructor(cb) { intersection = cb; }
  observe(el) { observed.add(el); }
  unobserve(el) { observed.delete(el); }
  disconnect() { observed.clear(); }
};
globalThis.MutationObserver = class {
  constructor(cb) { change = cb; }
  observe() {}
  disconnect() {}
};
const card = vid => ({ isConnected: true, dataset: {vid}, matches: () => true });
const first = card("abc12345678"), second = card("bbc12345678"), third = card("cbc12345678");
const root = {
  addEventListener(name, fn) { listeners.set(name, fn); },
  removeEventListener(name) { listeners.delete(name); },
  querySelectorAll: () => [first],
};
const videos = new Map([
  [first.dataset.vid, { mixSource: "related" }],
  [second.dataset.vid, { mixSource: "private", recReason: {ignored: 2} }],
]);
const visible = (target, ratio) => intersection([{target, isIntersecting: true, intersectionRatio: ratio}]);
const click = (item, button = 0) => listeners.get(button ? "auxclick" : "click")({
  target: {closest: () => ({closest: () => item})}, button,
});
const cleanup = [];
const send = event => allowed && !!events.push(event);
observeHomeStats(root, videos, send, cleanup);
assert(observed.has(first));
const short = { ...card("sss12345678"), closest: selector => selector === ".shorts-shelf" };
visible(short, 1);
tick();
click(short);
assert.deepEqual(events, [], "the inline Shorts shelf is not part of the regular Home impressions");
visible(short, 0);
visible(first, .59);
tick();
assert.equal(events.length, 0);
visible(first, .6);
assert.equal(timers.size, 1);
document.hidden = true;
document.dispatchEvent(new Event("visibilitychange"));
tick();
assert.equal(events.length, 0);
document.hidden = false;
document.dispatchEvent(new Event("visibilitychange"));
tick();
visible(first, .8);
tick();
click(first);
click(first, 1);
assert.deepEqual(events, [{kind: "home", shown: 1, source: "related"}, {kind: "home", opened: 1}]);

change([{addedNodes: [second, third], removedNodes: [first]}]);
assert.deepEqual([...observed], [second, third]);
visible(second, .9);
click(second, 1);
tick();
assert.deepEqual(events.at(-1), {kind: "home", shown: 1, repeat: 1, opened: 1});
allowed = false;
visible(third, 1);
tick();
assert.equal(events.length, 3);
cleanup.pop()();
assert.equal(listeners.size + observed.size + timers.size, 0);

allowed = true;
observeHomeStats(root, videos, send, cleanup, "subscriptions");
click(first);
click(third);
assert.deepEqual(events.slice(-2), [
  {kind: "home", shown: 1, repeat: 1, source: "related", opened: 1},
  {kind: "home", shown: 1, source: "subscriptions", opened: 1},
]);
cleanup.pop()();
