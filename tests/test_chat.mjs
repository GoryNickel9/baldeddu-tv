import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

// Use the browser's real selectors, escaping, request wrapper and avatar relay.
// Isolate the chat from the rest of the player and its startup side effects.
function declarations(file, ...names) {
  const src = readFileSync(new URL("../web/y/" + file, import.meta.url), "utf8");
  return names.map(name => {
    const start = src.indexOf(name);
    assert.notEqual(start, -1, name);
    const end = name.startsWith("const ") ? src.indexOf("\n", start) : src.indexOf("\n}", start) + 2;
    return src.slice(start, end);
  }).join("\n");
}

const source = [
  declarations("util.js", "const $ =", "const ESC =", "const esc =", "async function api("),
  declarations("avatars.js", "function relayed("),
  declarations("watch.js", "function renderChat(", "function startChat("),
  "renderChat",
].join("\n");

function fixture(replay, hideComments = false) {
  const calls = [], timers = new Map(), pageCleanup = [];
  const details = { open: false };
  const list = {
    scrollHeight: 10, scrollTop: 0, clientHeight: 5, children: [],
    insertAdjacentHTML(where, html) {
      assert.equal(where, "beforeend");
      this.innerHTML += html;
    },
  };
  const box = { querySelector: s => ({ details, ".chat-list": list })[s] };
  const page = { querySelector: s => s === ".w-chat" ? box : null };
  const player = { info: { videoId: "video" }, video: { currentTime: 12 } };
  const render = runInNewContext(source, {
    AbortController, player, pageCleanup, dropped: 0, settings: { hideComments }, LANG: "it",
    icon: () => "", $t: key => key,
    setTimeout(fn, ms) { timers.set(fn, ms); return fn; },
    clearTimeout(fn) { timers.delete(fn); },
    fetch(path, options) {
      return new Promise(resolve => {
        calls.push({ url: new URL(path, "https://local.test"), options,
          reply: data => resolve({ ok: true, status: 200, json: async () => data }) });
      });
    },
  });
  render(page, { chatToken: "aa%=bb", chatReplay: replay, liveNow: !replay, videoId: "video" });
  return { calls, timers, pageCleanup, details, list, player };
}

test("hidden comments suppress the chat", () => {
  const { calls, details } = fixture(false, true);
  assert.equal(details.ontoggle, undefined);
  assert.equal(calls.length, 0);
});

for (const replay of [false, true]) {
  test((replay ? "replay" : "live") + " fetches only while open and stops on navigation", async () => {
    const { calls, timers, pageCleanup, details, list } = fixture(replay);
    assert.equal(calls.length, 0);
    details.open = true;
    details.ontoggle();
    assert.equal(calls.length, 1);
    const { url, options, reply } = calls[0];
    assert.equal(url.pathname, "/api/v1/chat");
    assert.equal(url.searchParams.get("hl"), "it");
    assert.equal(url.searchParams.get("continuation"), "aa%=bb");
    assert.equal(url.searchParams.get("replay"), replay ? "1" : null);
    assert.equal(url.searchParams.get("t"), replay ? "12000" : null);
    assert.equal(options.credentials, "same-origin");
    assert.equal(options.signal.aborted, false);
    const item = { id: "a", text: "<hello>", photo: "https://yt3.googleusercontent.com/abc", author: "A", offsetMs: 12000 };
    const future = { ...item, id: "b", text: "Later", offsetMs: 20000 };
    reply({ items: replay ? [item, item, future] : [item, item], next: "next", waitMs: 1500 });
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(list.innerHTML.match(/&lt;hello&gt;/g)?.length, 1);
    assert.ok(list.innerHTML.includes('/api/p/yt/avatar?u=' + encodeURIComponent(item.photo)));
    assert.ok(!list.innerHTML.includes("Later"));
    assert.deepEqual([...timers.values()], [replay ? 500 : 1500]);
    details.open = false;
    details.ontoggle();
    assert.equal(options.signal.aborted, true);
    assert.equal(timers.size, 0);
    details.open = true;
    details.ontoggle();
    assert.equal(calls.length, 2);
    pageCleanup.pop()();
    assert.equal(details.ontoggle, null);
    assert.equal(calls[1].options.signal.aborted, true);
    calls[1].reply({ items: [item], next: "late" });
    await new Promise(resolve => setImmediate(resolve));
    assert.ok(!list.innerHTML.includes("hello"));
    assert.equal(timers.size, 0);
  });
}

test("calm mode keeps the column for the live chat even when folded", () => {
  const css = readFileSync(new URL("../web/y/app.css", import.meta.url), "utf8");
  for (const selector of [".w-secondary", ".w-cols"]) {
    const rule = css.split("html.calm " + selector + ":not(:has(")[1];
    assert.ok(rule?.split("))")[0].includes(".w-chat > *"));
  }
});

test("a delayed live response clears the placeholder when chat becomes available", async () => {
  const box = {};
  const render = runInNewContext(declarations("watch.js", "async function renderComments(") + "\nrenderComments", {
    settings: { calm: true }, $: () => box, $t: () => "unavailable",
  });
  await render({}, { liveNow: true });
  assert.match(box.innerHTML, /unavailable/);
  await render({}, { liveNow: true, chatToken: "live" });
  assert.equal(box.innerHTML, "");
});

test("returning from the mini player attaches live chat only to the current page", async () => {
  const watch = readFileSync(new URL("../web/y/watch.js", import.meta.url), "utf8");
  const block = watch.slice(watch.indexOf("  if (info.partial && full)"), watch.indexOf("  // like / dislike as"));
  const rendered = [];
  const W = { id: "stream", v: { authorThumb: "known" } };
  const full = W.full = Promise.resolve({ liveNow: true, chatToken: "live" });
  const attach = runInNewContext("(page, alive, full) => {" + block + "}", {
    W, id: W.id, info: { partial: true }, isRegularVideo: () => false,
    document: { documentElement: { classList: { contains: () => false } } },
    renderRelated() {}, renderInfo() {},
    renderComments: page => rendered.push("comments " + page),
    renderChat: page => rendered.push("chat " + page),
  });
  attach("old", () => false, full);
  attach("stale", () => true, Promise.resolve({ liveNow: true, chatToken: "stale" }));
  attach("returned", () => true, full);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(W.info.chatToken, "live");
  assert.deepEqual(rendered, ["comments returned", "chat returned"]);
});
