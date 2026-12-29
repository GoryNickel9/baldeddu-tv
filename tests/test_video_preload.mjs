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
function fixture(t, { tv = false, incognito = false, dataSaver = false, home = true, playlist = false } = {}) {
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
  installVideoPreloads({ player, tv, isHome: () => home, isPlaylist: () => playlist, settings: {dataSaver},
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
  const link = { isConnected: true, contains: () => false, closest: () => ({dataset:{vid:"c"}}) };
  function pointer(type, pointerType = "mouse") {
    const event = new Event(type);
    Object.defineProperties(event, {
      pointerType: { value: pointerType }, target: { value: {closest: () => link} },
    });
    doc.dispatchEvent(event);
  }
  return { player, doc, win, started, destroyed, down, pointer };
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

test("finishing a slow route preserves a hover, leaving it releases the handle", async t => {
  const { win, pointer, started, destroyed } = fixture(t, { home: false });
  location.pathname = "/playlist";
  pointer("pointerover");
  t.mock.timers.tick(100);
  win.dispatchEvent(new Event("routed"));
  t.mock.timers.tick(110);
  await tick();
  assert.deepEqual(started, ["/api/p/dash/c.mpd"]);
  win.dispatchEvent(new Event("routing"));
  assert.deepEqual(destroyed, started);
});

test("a Home refresh retains the pointed video until the watch route adopts it", async t => {
  const { win, pointer, player, started } = fixture(t);
  pointer("pointerover");
  t.mock.timers.tick(210);
  await tick();
  win.dispatchEvent(new Event("resize"));
  t.mock.timers.tick(250);
  await tick();
  assert.deepEqual(started, ["/api/p/dash/c.mpd"]);
  location.pathname = "/watch";
  win.dispatchEvent(new Event("routing"));
  assert.ok(player.hoverPreloads.take("c", player.sp, 1080));
});

test("short passes and touch scrolling do not prepare media", async t => {
  const { pointer, started } = fixture(t, { home: false });
  pointer("pointerover");
  t.mock.timers.tick(150);
  pointer("pointerout");
  pointer("pointerover", "touch");
  t.mock.timers.tick(600);
  await tick();
  assert.deepEqual(started, []);
});

test("playlist rows use the same two-video budget as Home", async t => {
  const { started, doc } = fixture(t, { home: false, playlist: true });
  const query = doc.querySelectorAll;
  doc.querySelectorAll = selector => {
    assert.match(selector, /\.plrow /);
    return query();
  };
  t.mock.timers.tick(400);
  await tick();
  assert.deepEqual(started, []);
  t.mock.timers.tick(150);
  await tick();
  assert.deepEqual(started, ["/api/p/dash/a.mpd", "/api/p/dash/b.mpd"]);
});

test("playlist hover beats prediction and shares one manifest with pointerdown", async t => {
  const { pointer, down, started } = fixture(t, { home: false, playlist: true });
  pointer("pointerover");
  t.mock.timers.tick(210);
  await tick();
  down(0);
  t.mock.timers.tick(500);
  await tick();
  assert.deepEqual(started, ["/api/p/dash/c.mpd"]);
});
