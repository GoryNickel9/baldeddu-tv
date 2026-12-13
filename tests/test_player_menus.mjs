import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import test from "node:test";

globalThis.window = { requestIdleCallback() {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.addEventListener = () => {};
globalThis.document = { documentElement: { classList: { toggle() {} } } };
globalThis.fetch = async () => Response.json({});
const { sponsorButtons, sponsorSegments } = await import("../web/y/sponsor-panel.js");
const source = name => readFileSync(new URL("../web/y/" + name + ".js", import.meta.url), "utf8");

test("profile destinations are native anchors and the channel entry is gone", () => {
  const account = source("main").split('$("#acct").onclick =')[1].split('\n};')[0];
  assert.match(account, /<a class="mi" href="\$\{href\}"/);
  for (const route of ["/feed/history", "/feed/channels", "/settings"]) assert.ok(account.includes('link("' + route + '"'));
  assert.doesNotMatch(account, /내 페이지|\/feed\/you/);
});

test("the SponsorBlock shield precedes autoplay, with locally packaged icons", () => {
  const buttons = sponsorButtons();
  assert.match(source("player"), /\$\{sponsorButtons\(\)\}\s*<button class="b-auto"/);
  assert.match(buttons, /class="b-sb-info"[^>]+aria-haspopup="dialog"[^>]*>\s*<img[^>]+><\/button>$/);
  for (const [, path] of buttons.matchAll(/src="([^"]+)"/g)) assert.ok(existsSync(new URL(path)), path);
  assert.doesNotMatch(source("watch"), /mi\("sb",/);
});

test("segment lookup uses a hash prefix, keeps only this video and rejects invalid intervals", async () => {
  const id = "abcdefg-123";
  globalThis.fetch = async (url, opts) => {
    assert.ok(!url.includes(id));
    assert.match(url, /skipSegments\/[0-9a-f]{4}\?/i);
    assert.equal(opts.referrerPolicy, "no-referrer");
    return Response.json([
      { videoID: "differentID", segments: [{ category: "intro", segment: [0, 5] }] },
      { videoID: id, segments: [
        { category: "sponsor", segment: [12, 16], UUID: "s" },
        { category: "intro", segment: [5, 1] },
        { category: "intro", segment: [-1, 4] },
        { category: "constructor", segment: [5, 9] },
        { category: "poi_highlight", actionType: "poi", segment: [2], UUID: "h" },
      ] },
    ]);
  };
  assert.deepEqual(await sponsorSegments(id), [
    { start: 2, end: 2, cat: "poi_highlight", uuid: "h" },
    { start: 12, end: 16, cat: "sponsor", uuid: "s" },
  ]);
  globalThis.fetch = async () => new Response(null, { status: 404 });
  assert.deepEqual(await sponsorSegments(id), []);
  globalThis.fetch = async () => new Response(null, { status: 503 });
  await assert.rejects(() => sponsorSegments(id), /503/);
});
