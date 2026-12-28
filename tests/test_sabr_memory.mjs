// Exercise the real cleanup paths with fake windows. No network or external scripts.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const source = name => readFileSync(new URL("../server/sabr/" + name, import.meta.url), "utf8");
const main = source("botguard.mjs");
const worker = source("bgproc.mjs");
function section(src, from, to) {
  const start = src.indexOf(from);
  const end = src.indexOf(to, start + from.length);
  assert.ok(start >= 0 && end > start, from);
  return src.slice(start, end);
}

test("a failed attempt closes its window and the next starts without the previous wrapper", async () => {
  const opened = [];
  const closed = [];
  const context = {
    CHROME_UA: "", HL: "it",
    JSDOM: class {
      constructor() {
        const id = opened.length;
        opened.push(context.currentNames());
        this.window = { close: () => closed.push(id) };
      }
    },
  };
  const original = section(main, "const plainNames =", "\n");
  const attempt = section(main, "async function jsdomBotGuard(", "export const jsdomOnce");
  runInNewContext(`
    ${original}
    globalThis.currentNames = () => Object.getOwnPropertyNames;
    globalThis.wrap = () => { Object.getOwnPropertyNames = () => []; };
    ${attempt}
  `, context);
  const plain = context.currentNames();
  for (let i = 0; i < 60; i++) {
    context.wrap();
    await assert.rejects(context.jsdomBotGuard("", { html: "" }), /no ytcfg/);
    assert.equal(opened[i], plain);
    assert.equal(closed[i], i);
  }
  assert.equal(closed.length, opened.length);
});

for (const [mode, src] of [["serial", main], ["worker", worker]]) {
  test(mode + " keeps only the best window and closes discarded and superseded attempts", () => {
    const choose = section(src, "if (!best || got.size < best.size)", mode === "worker" ? "if (best.size <=" : "if (got.size <=");
    const keep = runInNewContext(`(best, got) => { ${choose} return best; }`);
    const open = new Set();
    let best = null;
    for (const size of [8, 10, 6, 6, 9, 4, 5]) {
      const current = { size, close() { assert.ok(open.delete(this)); } };
      open.add(current);
      best = keep(best, current);
      assert.equal(open.size, 1);
      assert.ok(open.has(best));
    }
    assert.equal(best.size, 4);
  });
}
