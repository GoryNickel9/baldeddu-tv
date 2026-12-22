import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("../web/y/core.js", import.meta.url), "utf8");
function browser(lib, writable = true) {
  const state = { hidden: new Set(), lib: { hidden: [] } };
  const local = { get: () => true, set: () => writable };
  const dropped = [];
  const ctx = { state, lib, local, dropCache: path => dropped.push(path), syncBlocked() {}, renderGuideSubs() {} };
  const code = src.slice(src.indexOf("function keepHidden("), src.indexOf("export const isSub"));
  runInNewContext(code.replaceAll("export ", ""), ctx);
  return { ...ctx, dropped };
}

test("failed bulk restore can be retried without losing hidden videos", async () => {
  let offline = true;
  const b = browser(async () => { if (offline) throw Error("offline"); });
  const ids = ["aaaaaaaaaaa", "bbbbbbbbbbb"];
  b.state.hidden = new Set(ids);
  assert.equal(await b.hideVideos(ids, false), false);
  assert.deepEqual([...b.state.hidden], ids);
  offline = false;
  assert.equal(await b.hideVideos(ids, false), true);
  assert.equal(b.state.hidden.size, 0);
  assert.deepEqual(b.dropped, ["/yt/home"]);
});

test("late library responses cannot erase a hide or resurrect an undo", async () => {
  let reply;
  const b = browser(path => path === "lib" ? new Promise(resolve => { reply = resolve; }) : Promise.resolve());
  const pending = b.loadLib();
  await b.hideVideos(["aaaaaaaaaaa", "bbbbbbbbbbb"]);
  await b.hideVideos(["aaaaaaaaaaa"], false);
  reply({ hidden: ["aaaaaaaaaaa"] });
  await pending;
  assert.deepEqual([...b.state.hidden], ["bbbbbbbbbbb"]);
});

test("import waits for edits made during the first load", async () => {
  const writes = [];
  let reply;
  const b = browser((path, opts) => path === "lib" ? new Promise(resolve => { reply = resolve; }) : writes.push(opts.body.on));
  b.state.lib = {};
  b.loadLib();
  const ids = ["aaaaaaaaaaa"];
  b.hideVideos(ids);
  b.hideVideos(ids, false);
  const settled = b.hiddenSettled();
  reply({ hidden: [] });
  await settled;
  assert.deepEqual(writes, [true, false]);
  assert.equal(b.state.hidden.size, 0);
});

test("local imports respect the account limit and signal storage failures", () => {
  const b = browser();
  const ids = Array.from({ length: 5001 }, (_, i) => String(i).padStart(11, "0"));
  b.state.hidden.add(ids[0]);
  assert.equal(b.hideImported(ids), 4999);
  assert.equal(b.state.hidden.size, 5000);
  assert.ok(b.state.hidden.has(ids[0]));
  assert.equal(browser(null, false).hideImported(ids), -1);
});
