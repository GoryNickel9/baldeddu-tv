// Offline browser regression. From the repository root, run node scripts/check-notifications.mjs
// with playwright-core installed or PLAYWRIGHT_CORE pointing at its directory.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve, sep } from "node:path";
import { existsSync } from "node:fs";

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
const video = c => ({ id: c.repeat(11), title: "Video " + c, author: "Channel", authorId: "z", len: 600, published: 1000 });
const writes = [], errors = [];
let items = [video("a")], reject = false;
try {
  const page = await browser.newPage({ locale: "it-IT", viewport: { width: 380, height: 800 } });
  let started = false;
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname;
    if (url.origin !== "http://localhost") return route.abort();
    if (path.startsWith("/y/")) {
      const file = resolve("web" + path);
      if (!file.startsWith(resolve("web/y") + sep) || !existsSync(file)) return route.abort();
      return route.fulfill({ path: file });
    }
    if (req.isNavigationRequest()) return route.fulfill({ path: resolve("web/index.html") });
    if (path === "/api/p/yt/lib") return route.fulfill({ json: {
      subs: { z: { name: "Channel" } }, wl: items, likes: [], dislikes: [], playlists: {}, watched: [],
    } });
    if (path === "/api/p/yt/feed") return route.fulfill({ json: { items: [
      video("b"), video("a"),
      { ...video("c"), title: "Live highlights" },
      { ...video("d"), title: "News <test>", ...(started ? { live: true } : { upcoming: true }) },
      { ...video("e"), liveNow: true },
    ] } });
    if (path === "/api/p/yt/pl") return route.fulfill({ json: { items, title: "" } });
    if (path === "/api/p/yt/list") {
      const body = req.postDataJSON();
      writes.push([body.list, body.video.id, body.on]);
      if (reject) return route.fulfill({ status: 503, json: { error: "test error" } });
      items = body.on ? [body.video, ...items] : items.filter(v => v.id !== body.video.id);
    }
    return route.fulfill({ json: {} });
  });

  const url = "http://localhost/playlist?list=WL";
  await page.addInitScript(() => { localStorage.kofiShown = String(Date.now()); });
  await page.goto(url);
  await page.waitForSelector(".plpage");
  await page.locator("#bell").click();
  const buttons = page.locator("#popup.show .nt-later");
  const rows = page.locator("#popup.show .nt-open");
  assert.equal(await rows.nth(2).innerText(), "Channel ha caricato: Live highlights");
  assert.equal(await rows.nth(3).locator(".nt-status.upcoming").innerText(), "Diretta programmata");
  assert.equal(await rows.nth(4).locator(".nt-status.live").innerText(), "In diretta");
  assert.ok((await rows.nth(3).innerText()).includes("News <test>"));
  started = true;
  await page.keyboard.press("Escape");
  await page.locator("#bell").click();
  await rows.nth(3).locator(".nt-status.live").waitFor({ timeout: 5000 });
  assert.equal(await rows.nth(3).getAttribute("href"), "/watch?v=ddddddddddd");
  assert.equal(await rows.count(), 5);
  assert.equal(await rows.nth(3).locator(".nt-status.upcoming").count(), 0);
  const button = buttons.first();
  assert.equal(await buttons.nth(1).getAttribute("aria-pressed"), "true");
  assert.equal(await button.getAttribute("aria-pressed"), "false");
  assert.ok(await page.locator("#popup").evaluate(p => p.scrollWidth <= p.clientWidth));
  const row = '.plrow[data-vid="bbbbbbbbbbb"]';
  await button.click();
  await page.waitForSelector(row);
  assert.equal(await button.getAttribute("aria-pressed"), "true");
  assert.equal(page.url(), url);
  await button.press("Enter");
  await page.waitForSelector(row, { state: "detached" });
  reject = true;
  await button.click();
  await page.waitForFunction(() => !document.querySelector(".nt-later").disabled);
  assert.equal(await button.getAttribute("aria-pressed"), "false");
  assert.deepEqual(writes, [["wl", "bbbbbbbbbbb", true], ["wl", "bbbbbbbbbbb", false], ["wl", "bbbbbbbbbbb", true]]);
  assert.deepEqual(errors, []);
  console.log("Notification actions OK");
} finally {
  await browser.close();
}
