import test from "node:test";
import assert from "node:assert/strict";
import { retryThumbnail } from "../web/y/thumbnail-retry.js";

const original = "/vi/abcdefghijk/hqdefault.jpg";
const image = () => ({ src: original, isConnected: true, getAttribute() { return this.src; } });

test("retry once, fall back to another size, then stop", t => {
  const pending = [];
  t.mock.method(globalThis, "setTimeout", fn => pending.push(fn));
  const img = image();
  retryThumbnail(img);
  pending.shift()();
  assert.equal(img.src, original + "?retry=1");
  retryThumbnail(img);
  pending.shift()();
  assert.equal(img.src, "/vi/abcdefghijk/mqdefault.jpg?retry=2");
  retryThumbnail(img);
  assert.equal(pending.length, 0);
});

test("never override custom, hidden, replaced or successfully loaded images", t => {
  const pending = [];
  t.mock.method(globalThis, "setTimeout", fn => pending.push(fn));
  retryThumbnail({ ...image(), src: "/vi/abcdefghijk/hq2.jpg" });
  assert.equal(pending.length, 0);
  for (const change of [{hidden:true}, {isConnected:false}, {naturalWidth:480}, {src:"/different.jpg"}]) {
    const img = image();
    retryThumbnail(img);
    Object.assign(img, change);
    pending.shift()();
    assert.equal(img.src, change.src || original);
  }
});
