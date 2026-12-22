import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";
import { runInNewContext } from "node:vm";
import { MAX_SHORTS_AHEAD, ShortLookahead, ShortPreloads } from "../web/y/shorts-preload.js";

const source = readFileSync(new URL("../web/y/watch.js", import.meta.url), "utf8");
const view = source.slice(source.indexOf("async function firstVideoInfo"), source.indexOf("const W ="))
  + source.slice(source.indexOf("export async function shorts(")).replace("export ", "");
const noop = () => {};
const videos = {
  a: { id: "a", authorId: "hidden" },
  b: { id: "b", authorId: "visible" },
  c: { id: "c", authorId: "hidden" },
};

async function feed({ ids = ["a", "b"], first = ids[0], channel = null, blocked = true, ready,
  full = async id => videos[id], fast = async id => ({ id, partial: true }),
  cached = [], next = [], search = () => [], personal = false } = {}) {
  const slides = new Map(), played = [], stopped = [], pages = [], known = new Map();
  const state = { blockedCh: blocked ? { hidden: "Hidden" } : {}, libReady: ready };
  const remember = items => { for (const v of items) known.set(v.id, v); return items; };
  remember(cached);
  let observe;
  class Observer {
    constructor(fn) { observe = fn; }
    observe(slide) { slides.set(slide.dataset.id, slide); }
    unobserve(slide) { slides.delete(slide.dataset.id); }
  }
  function el(html = "") {
    const children = new Map();
    return {
      dataset: { id: html.match(/data-id="([^"]+)"/)?.[1] },
      style: { setProperty: noop }, classList: { add: noop, remove: noop, toggle: noop },
      append: noop, prepend: noop, remove: noop, addEventListener: noop,
      querySelector(key) {
        if (!children.has(key)) children.set(key, el());
        return children.get(key);
      },
    };
  }
  const player = {
    root: el(), video: { ...el(), paused: true, pause: noop }, cancelStartup: noop,
    load: async info => { played.push(info.id); player.info = { videoId: info.id }; return true; },
    stop: () => { stopped.push(player.info?.videoId); player.info = null; },
    capHeight: () => 1080,
  };
  const shorts = runInNewContext(view + "\nshorts", {
    state, known, remember, player, el, W: {}, pageCleanup: [], incognito: { on: true }, settings: {},
    MAX_SHORTS_AHEAD, ShortLookahead, ShortPreloads, performance, clearTimeout, navigator: {}, document: el(),
    stopWatchingList: null, TV_DEVICE: false, shortAudioPicker: () => noop, saveProgress: noop,
    $: () => el(), esc: String, icon: noop, thumb: noop, $t: String, REGION: "IT",
    sessionStorage: { getItem: key => key === "yt.shortsCh" ? channel : JSON.stringify(ids) },
    history: { replaceState: noop }, IntersectionObserver: Observer, addEventListener: noop,
    unseenFilter: () => async items => items.filter(v => v.id !== "watched"),
    lib: async () => ({ items: next, personal }), isShortVideo: () => true,
    api: async url => {
      const num = Number(new URL(url, "https://example.org").searchParams.get("page"));
      pages.push(num);
      return search(num);
    },
    norm: remember, normVideo: v => v, videoInfoFast: fast, videoInfo: full,
    prefetch: noop, flushRecSig: noop, stopPlayer: () => player.stop(), hasPos: () => true,
    pickThumb: noop, avatar: noop, subBtn: noop, inList: noop,
    videoMenu: (_, v, ctx) => { state.blockedCh[v.authorId] = "Hidden"; ctx.onBlock(v.authorId); },
  });
  await shorts(el(), [null, first], () => true);
  await tick();
  const enter = async id => {
    observe([{ target: slides.get(id), isIntersecting: true, intersectionRatio: 1 }]);
    await tick();
  };
  return { slides, played, stopped, enter, pages, state };
}

test("cached IDs wait for both library and author before starting", async () => {
  const ready = Promise.withResolvers(), full = Promise.withResolvers();
  const f = await feed({ ready: ready.promise, full: id => id === "a" ? full.promise : videos[id], blocked: false });
  await f.enter("a");
  assert.deepEqual(f.played, []);
  f.state.blockedCh.hidden = "Hidden";
  ready.resolve();
  await tick();
  assert.deepEqual(f.played, []);
  full.resolve(videos.a);
  await tick();
  assert(!f.slides.has("a"));
  await f.enter("b");
  assert.deepEqual(f.played, ["b"]);
});

test("a direct link and a channel page keep their own exceptions local", async () => {
  const direct = await feed({ ids: ["b", "c"], first: "a", cached: [videos.c] });
  await direct.enter("a");
  assert.deepEqual(direct.played, ["a"]);
  assert(!direct.slides.has("c"));
  const fromChannel = await feed({ channel: "hidden", next: [videos.c] });
  await fromChannel.enter("a");
  assert.deepEqual(fromChannel.played, ["a"]);
  assert(!fromChannel.slides.has("c"));
});

test("blocking during a swipe stops old audio without cancelling the new slide", async () => {
  const pending = Promise.withResolvers();
  const info = id => id === "b" ? pending.promise : videos[id];
  const f = await feed({ blocked: false, full: info, fast: info });
  await f.enter("a");
  const block = f.slides.get("a").querySelector(".more").onclick;
  await f.enter("b");
  block({});
  assert.deepEqual(f.stopped, ["a"]);
  pending.resolve(videos.b);
  await tick();
  assert(!f.slides.has("a"));
  assert.deepEqual(f.played, ["a", "b"]);
  assert(!f.stopped.includes("b"));
});

test("blocking the current channel removes its queued videos and stops playback", async () => {
  const f = await feed({ ids: ["a", "b", "c"], blocked: false, cached: [videos.c] });
  await f.enter("a");
  f.slides.get("a").querySelector(".more").onclick({});
  assert.deepEqual(f.stopped, ["a"]);
  assert.deepEqual([...f.slides.keys()], ["b"]);
  await f.enter("b");
  assert.deepEqual(f.played, ["a", "b"]);
});

test("unidentified suggestions cannot start with an active block list", async () => {
  const f = await feed({ full: async id => ({ id }) });
  await f.enter("a");
  assert.deepEqual(f.played, []);
  assert(!f.slides.has("a"));
});

test("a stale full response cannot cancel a later swipe", async () => {
  const pending = Promise.withResolvers();
  const f = await feed({ full: id => id === "a" ? pending.promise : videos[id] });
  await f.enter("a");
  await f.enter("b");
  pending.resolve(videos.a);
  await tick();
  assert.deepEqual(f.played, ["b"]);
  assert.deepEqual(f.stopped, []);
});

test("skip hidden results and watched items without bypassing a personal feed", async () => {
  const options = { ids: ["a"], cached: [videos.a], next: [videos.c],
    search: page => page === 1 ? [videos.c, { id: "watched" }] : [videos.b] };
  const f = await feed(options);
  assert.deepEqual(f.pages, [1, 2]);
  assert.deepEqual([...f.slides.keys()], ["b"]);
  const personal = await feed({ ...options, personal: true });
  assert.deepEqual(personal.pages, []);
  assert.equal(personal.slides.size, 0);
});
