import assert from "node:assert/strict";
import { placeHomeShorts } from "../web/y/home-layout.js";

// Model only the grid's direct children. Nested Short cards are not video rows.
let cols = 4, resize, changed, disconnected = 0;
globalThis.getComputedStyle = () => ({ getPropertyValue(key) {
  assert.equal(key, "--video-columns");
  return String(cols);
} });
globalThis.ResizeObserver = class {
  constructor(cb) { resize = cb; }
  observe() {}
  disconnect() { disconnected++; }
};
globalThis.MutationObserver = class {
  constructor(cb) { changed = cb; }
  observe() {}
  disconnect() { disconnected++; }
};

const children = [], cleanup = [];
const grid = {
  get firstElementChild() { return children[0] || null; },
  insertBefore(el, before) {
    if (children.includes(el)) children.splice(children.indexOf(el), 1);
    children.splice(before ? children.indexOf(before) : children.length, 0, el);
    el.parentElement = grid;
  },
};
const card = () => ({
  classList: { contains: cls => cls === "card" },
  get nextElementSibling() { return children[children.indexOf(this) + 1] || null; },
});
const shelf = card();
shelf.parentElement = {};
children.push(...Array.from({ length: 14 }, card));
placeHomeShorts(grid, shelf, cleanup);
assert.equal(children.indexOf(shelf), 8);
for (cols of [3, 2, 1, 4]) {
  resize();
  assert.equal(children.indexOf(shelf), cols * 2);
}
children.shift(); // a watched video disappears
changed();
assert.equal(children.indexOf(shelf), 8);
children.splice(0, 7); // fewer than two rows
changed();
assert.equal(children.at(-1), shelf);
children.push(...Array.from({ length: 8 }, card)); // another page loads
changed();
assert.equal(children.indexOf(shelf), 8);
children.splice(children.indexOf(shelf), 1);
shelf.parentElement = null;
changed();
assert(!children.includes(shelf), "do not reinsert an exhausted Shorts shelf");
cleanup.pop()();
assert.equal(disconnected, 2);
