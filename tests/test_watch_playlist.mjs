import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { playlistSync } from "../web/y/playlist-edit.js";

const tick = () => new Promise(resolve => setImmediate(resolve));
function section(file, from, to) {
  const src = readFileSync(new URL("../web/y/" + file + ".js", import.meta.url), "utf8").replaceAll("\r\n", "\n");
  const a = src.indexOf(from), b = src.indexOf(to, a);
  assert.ok(a >= 0 && b > a);
  return src.slice(a, b).replaceAll("export ", "");
}

for (const [id, key] of [["WL", "wl"], ["LL", "likes"], ["HPabc", "HPabc"]]) {
  test("sidebar waits for player removal and late library snapshot: " + id, async () => {
    const post = Promise.withResolvers(), initial = Promise.withResolvers();
    const removed = { id: "removed" }, retained = { id: "other" };
    const state = { libReady: initial.promise };
    const snapshot = [removed, retained];
    let items = snapshot;
    const ctx = {
      state, savedLists: playlistSync(), metaOf: v => v, normVideo: v => v, remember: v => v,
      $t: s => s, icon: () => "", toast: assert.fail, playlistCard: p => p.first || "", $: () => ({}),
      async lib(path) {
        if (path === "list") {
          await post.promise;
          items = [retained];
          return { playlist: { first: retained.id, count: 1 } };
        }
        assert.equal(path, "pl?id=" + id);
        return { items };
      },
    };
    runInNewContext(section("core", "function setList(", "// ---") +
      section("pages", "async function loadPlaylist(", "async function ytList(") +
      section("pages", "async function playlists(", "\n}").concat("\n}"), ctx);
    const save = ctx.setList(key, removed, false, true);
    const page = {};
    const overview = ctx.playlists(page, null, () => true);
    const reopened = ctx.loadPlaylist(id);
    if (id === "LL") {
      post.resolve();
      await tick();
    }
    state.lib = { wl: [], likes: [], playlists: {}, [key]: snapshot };
    if (key === id) state.lib.playlists[id] = { first: removed.id, count: 2 };
    initial.resolve();
    if (id !== "LL") {
      await tick();
      assert.equal(page.innerHTML, undefined);
      post.resolve();
    }
    assert.equal(await save, true);
    await overview;
    assert.ok(page.innerHTML.includes("other"));
    assert.ok(!page.innerHTML.includes("removed"));
    assert.deepEqual((await reopened).videos, [retained]);
  });
}

test("a slow playlist cannot delay playback or override a newer route", async () => {
  const list = Promise.withResolvers(), position = Promise.withResolvers();
  const starts = [], W = { plSeq: 0 };
  const ctx = {
    W, listId: "HPabc", id: "current", seed: "", same: false, tParam: null, resume: true,
    info: {}, position: { response: position.promise }, getPos: () => 37, resumeSecond: n => n,
    requestedAt: 0, metadataMs: 0, alive: () => true, queue: { started() {} },
    loadPlaylist: () => list.promise, player: { load: (_, opts) => starts.push(opts.start) },
  };
  const pending = runInNewContext("(async () => {" +
    section("watch", "// playlist context\n  W.pl =", "  queue.otherList =") + "})()", ctx);
  await tick();
  assert.deepEqual(starts, []);
  position.resolve(null);
  await tick();
  assert.deepEqual(starts, [37]);
  assert.equal(W.plWait, true);
  W.plSeq++;
  list.resolve({ videos: [] });
  await pending;
  assert.equal(W.pl, null);
});

test("failed writes release the next edit without blocking another playlist", async () => {
  const sync = playlistSync();
  const first = Promise.withResolvers(), changes = [];
  const failed = sync.write("wl", () => first.promise);
  const retry = sync.write("wl", () => changes.push("retry"));
  await sync.write("likes", () => changes.push("other"));
  assert.deepEqual(changes, ["other"]);
  first.reject(Error("offline"));
  await assert.rejects(failed, /offline/);
  await retry;
  await sync.settled();
  assert.deepEqual(changes, ["other", "retry"]);
});
