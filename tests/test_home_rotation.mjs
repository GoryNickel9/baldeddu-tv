import assert from "node:assert/strict";
import { homeRotation, needsReserve, rotateHome } from "../web/y/home-rotation.js";

const storage = new Map();
globalThis.sessionStorage = { getItem: k => storage.get(k), setItem: (k,v) => storage.set(k,v) };
const feed = Array.from({length: 120}, (_, i) => ({id:String(i).padStart(11, "0")}));
const load = () => homeRotation("one", false, "all");
const ids = a => a.map(v => v.id);
const first = load();
assert.deepEqual(rotateHome(feed, first), feed);
first.save(feed, false);
assert.deepEqual(homeRotation("two", false, "all").previous, []);
assert.deepEqual(homeRotation("one", true, "all").previous, []);
assert.deepEqual(homeRotation("one", false, "new").previous, []);
for (let available = 0; available <= 40; ++available) {
  const subset = feed.slice(0, 20 + available);
  const result = rotateHome([...subset, ...subset], load());
  assert.equal(needsReserve(subset, load()), available < 16);
  assert.equal(result.length, subset.length);
  assert.equal(new Set(ids(result)).size, subset.length);
  assert.equal(result.slice(0,20).filter(v => !load().previous.includes(v.id)).length, Math.min(20, available));
  assert.notEqual(result[0].id, feed[0].id);
}
for (let i=1; i<=5; ++i) {
  const state = load();
  const result = rotateHome(feed, state);
  assert.deepEqual(result.slice(0,20), feed.slice(i*20,i*20+20));
  state.save(result, false);
}
assert.equal(load().recent.length, 100);
assert.deepEqual(rotateHome(feed, load()).slice(0,20), feed.slice(0,20));
console.log("OK refresh, shortage, deduplication, account separation and 5-block rotation");
