import assert from "node:assert/strict";
import test from "node:test";
import { installVideoPreloads, visibleVideos } from "../web/y/video-preload.js";

const tick = () => new Promise(resolve => setImmediate(resolve));
function thumbnail(id, top) {
  const card = { dataset: { vid: id } };
  return {
    dataset: card.dataset,
    querySelector() { return this; },
    contains(node) { return node === this; },
    getBoundingClientRect: () => ({ top, left: 0, width: 100, height: 100 }),
  };
}
function fixture(t, { tv = false, incognito = false, dataSaver = false } = {}) {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const buttons = ["a","b","c"].map((id, i) => thumbnail(id, i * 120));
  const doc = Object.assign(new EventTarget(), {
    querySelector: () => ({}), querySelectorAll: () => buttons,
    elementFromPoint: (x, y) => buttons[Math.floor(y / 120)],
  });
  const win = new EventTarget();
  const globals = { document: doc, window: win, innerWidth: 400, innerHeight: 360,
    location: { pathname: "/" },
    MutationObserver: class { observe() {} disconnect() {} },
  };
  for (const [k,v] of Object.entries(globals)) {
    const old = Object.getOwnPropertyDescriptor(globalThis, k);
    Object.defineProperty(globalThis, k, { configurable: true, value: v });
    t.after(() => old ? Object.defineProperty(globalThis, k, old) : delete globalThis[k]);
  }
  const started = [], destroyed = [];
  const player = {
    canPrepareDash: () => true, capHeight: () => 1080, init: async () => {},
    sp: {
      getConfiguration: () => ({ abr: {restrictions:{}}, streaming:{} }),
      async preload(url) {
        started.push(url);
        return { waitForFinish: async () => {}, destroy: async () => destroyed.push(url) };
      },
    },
  };
  installVideoPreloads({ player, tv, isHome: () => true, settings: {dataSaver},
    incognito: {on: incognito}, kept: async () => ({}),
    videoInfo: async () => ({adaptiveFormats:[{}]}) });
  win.dispatchEvent(new Event("routed"));
  function down(button) {
    const link = { closest: () => ({dataset:{vid:"c"}}) };
    const event = new Event("pointerdown");
    Object.defineProperties(event, {
      button: { value: button }, target: { value: {closest: () => link} },
    });
    doc.dispatchEvent(event);
  }
  return { player, doc, started, destroyed, down };
}

test("skip occluded, duplicate and offscreen thumbnails in feed order", () => {
  const cards = ["a","b","b","c","d"].map((id,i) => thumbnail(id, i * 120));
  const doc = { querySelectorAll: () => cards,
    elementFromPoint: (x,y) => y < 100 ? null : cards[Math.floor(y / 120)] };
  assert.deepEqual(visibleVideos(doc, 200, 300), ["b"]);
  assert.deepEqual(visibleVideos(doc, 200, 650), ["b","c"]);
});

test("a visible title counts when DeArrow hides the original thumbnail", () => {
  const title = thumbnail("title", 0);
  const card = { dataset: {vid:"title"}, querySelector: sel => sel === "a.t" ? title : null };
  const doc = { querySelectorAll: () => [card], elementFromPoint: () => title };
  assert.deepEqual(visibleVideos(doc, 200, 200), ["title"]);
});

test("only two candidates, press takes priority, hidden tab frees both", async t => {
  const { player, doc, started, destroyed, down } = fixture(t);
  t.mock.timers.tick(250);
  await tick();
  const ids = () => [...player.hoverPreloads.entries.keys()].sort();
  assert.deepEqual(ids(), ["a","b"]);
  down(2);
  assert.deepEqual(ids(), ["a","b"]);
  down(0);
  await tick();
  assert.deepEqual(ids(), ["a","c"]);
  assert.equal(destroyed.length, 1);
  doc.hidden = true;
  doc.dispatchEvent(new Event("visibilitychange"));
  assert.deepEqual(ids(), []);
  assert.equal(destroyed.length, started.length);
});

test("pointerdown starts immediately and the manager expires without a click", async t => {
  const { started, destroyed, down } = fixture(t);
  down(0);
  await tick();
  assert.deepEqual(started, ["/api/p/dash/c.mpd"]);
  t.mock.timers.tick(30001);
  assert.deepEqual(destroyed, started);
});

test("a tab becoming hidden while Shaka attaches cannot start a download later", async t => {
  const { player, doc, started } = fixture(t);
  let attached;
  player.sp = null;
  player.init = () => new Promise(resolve => { attached = resolve; });
  t.mock.timers.tick(250);
  doc.hidden = true;
  doc.dispatchEvent(new Event("visibilitychange"));
  attached();
  await tick();
  assert.deepEqual(started, []);
  assert.equal(player.hoverPreloads.entries.size, 0);
});

for (const option of ["tv", "dataSaver", "incognito"]) {
  test("no automatic preparation with " + option, async t => {
    const { started, down } = fixture(t, { [option]: true });
    t.mock.timers.tick(500);
    if (option !== "tv") down(0);
    await tick();
    assert.deepEqual(started, []);
  });
}
