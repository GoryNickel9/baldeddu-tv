// Offline Chromium check. All traffic, including playlist polling, is intercepted.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { existsSync } from "node:fs";
import { resolve, sep } from "node:path";

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const origin = "http://localhost";
const video = c => ({ id: c.repeat(11), title: "Video " + c, author: "Latest", authorId: "z", len: 600 });
const first = video("a"), second = video("b");
const writes = [], errors = [];
let items = [], position = 30;
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
try {
  const page = await browser.newPage({ locale: "it-IT", serviceWorkers: "block" });
  page.on("pageerror", e => errors.push(e.name));
  await page.addInitScript(() => { localStorage.kofiShown = String(Date.now()); });
  await page.route("**/*", route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname;
    if (url.origin !== origin) return route.abort();
    if (path.startsWith("/y/")) {
      const file = resolve("web" + path);
      if (!file.startsWith(resolve("web/y") + sep) || !existsSync(file)) return route.abort();
      return route.fulfill({ path: file });
    }
    if (req.isNavigationRequest()) return route.fulfill({ path: resolve("web/index.html") });
    let json = {};
    if (path === "/api/p/yt/lib") json = {
      subs: { a: { name: "Earlier" }, z: { name: "Latest" } }, wl: items,
      likes: [], dislikes: [], groups: [], playlists: {}, watched: [],
    };
    if (path === "/api/p/yt/feed") json = { items: [
      { authorId: "z", published: 8000 }, { authorId: "a", published: 3000 },
    ] };
    if (path === "/api/p/yt/pl") json = { items, title: "", revision: items.map(v => v.id).join("-") };
    if (path === "/api/p/yt/list") {
      const body = req.postDataJSON();
      writes.push([body.list, body.video.id, body.on]);
      items = body.on ? [body.video, ...items] : items.filter(v => v.id !== body.video.id);
      json = { ok: true };
    }
    if (path === "/api/p/yt/pos") json = { [first.id]: [position, 600] };
    if (path === "/api/v1/videos/" + second.id) {
      return route.fulfill({ status: 404, json: { error: "Join this channel to get access to members-only content like this video." } });
    }
    if (path === "/api/v1/videos/" + first.id) json = {
      ...first, videoId: first.id, lengthSeconds: 600, adaptiveFormats: [], relatedVideos: [],
    };
    return route.fulfill({ json });
  });
  await page.goto(origin + "/playlist?list=WL");
  await page.locator(".plpage").waitFor();
  await page.waitForFunction(() => document.querySelector("#guide .g-subs a")?.innerText.trim() === "Latest");
  items = [first];
  await page.locator('.plrow[data-vid="' + first.id + '"]').waitFor({ timeout: 15000 });
  const rows = await page.evaluate(async video => {
    const { setList } = await import("/y/core.js");
    await setList("wl", video, true, true);
    return [...document.querySelectorAll(".plrow")].map(v => v.dataset.vid);
  }, second);
  assert.deepEqual(rows, [second.id, first.id]);
  assert.deepEqual(writes, [["wl", second.id, true]]);
  items = [];
  await page.locator(".plrow").first().waitFor({ state: "detached", timeout: 15000 });
  position = 127;
  await page.evaluate(async id => {
    const { player, navigate } = await import("/y/core.js");
    player.load = (_, args) => { window.startAt = args.start; };
    navigate("/watch?v=" + id + "&resume=1");
  }, first.id);
  await page.waitForFunction(() => window.startAt !== undefined);
  assert.equal(await page.evaluate(() => window.startAt), position);
  items = [second, first];
  await page.goto(origin + "/watch?v=" + second.id + "&list=WL&index=1");
  await page.waitForURL(url => url.searchParams.get("v") === first.id && url.searchParams.get("index") === "2",
    { timeout: 3000 });
  assert.deepEqual(errors, []);
  console.log("Subscription order, remote insert/clear, local insert and fresh resume OK");
} finally {
  await browser.close();
}
