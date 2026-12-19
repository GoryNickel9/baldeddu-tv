// Offline Chromium check. Use the same PLAYWRIGHT_CORE and CHROMIUM as check-notifications.mjs.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { resolve, sep } from "node:path";
import { existsSync } from "node:fs";

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
const video = (key, len = 0) => ({ id: key.repeat(11), title: "Video " + key, author: "Channel", len });
let items = [video("a", 4043), video("b"), video("c"), video("d")];
const errors = [], lookups = [];
try {
  const page = await browser.newPage({ locale: "it-IT", viewport: { width: 1400, height: 900 } });
  await page.addInitScript(() => localStorage.setItem("yt.settings", JSON.stringify({theme: "dark", dearrow: false})));
  page.setDefaultTimeout(8000);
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
      subs: {}, wl: items, likes: [], dislikes: [], playlists: {}, watched: [],
    } });
    if (path === "/api/p/yt/pl") return route.fulfill({ json: { items, title: "" } });
    if (path === "/api/p/yt/list") items = items.filter(v => v.id !== req.postDataJSON().video.id);
    if (path === "/api/p/yt/dameta" && url.searchParams.get("kind") === "frames") {
      const id = url.searchParams.get("v");
      lookups.push(id[0]);
      return route.fulfill({ json: { duration: id.startsWith("c") ? 37 : 0 } });
    }
    if (path.startsWith("/api/v1/videos/")) {
      const videoId = path.split("/").at(-1);
      return route.fulfill({ json: { videoId, title: "Test", author: "Channel", lengthSeconds: videoId.startsWith("b") ? 600 : 120,
        adaptiveFormats: [], formatStreams: [], recommendedVideos: [] } });
    }
    return route.fulfill({ json: {} });
  });
  await page.goto("http://localhost/watch?v=bbbbbbbbbbb&list=WL&index=2");
  const total = page.locator(".plp-time");
  await total.getByText("01:20:00", { exact: true }).waitFor();
  const expected = ["1:07:23", "10:00", "0:37", "2:00"];
  assert.deepEqual(await page.locator(".plp-it .dur:visible").allTextContents(), expected);
  assert.equal(await page.locator(".plp-inline:visible").count(), 0);
  assert.deepEqual(lookups.sort(), ["c", "d"]);
  if (process.env.PANEL_SCREENSHOT) await page.locator(".plp").screenshot({ path: process.env.PANEL_SCREENSHOT });
  await page.locator(".plp-it .th").evaluateAll(nodes => nodes.forEach(node => node.hidden = true));
  assert.deepEqual(await page.locator(".plp-inline:visible").allTextContents(), expected);
  await page.setViewportSize({ width: 360, height: 780 });
  assert.ok(await page.locator(".plp-h").evaluate(el => el.scrollWidth <= el.clientWidth));
  await page.locator(".plp-remove").first().click();
  await total.getByText("00:12:37", { exact: true }).waitFor();
  assert.deepEqual(errors, []);
  console.log("Playlist durations OK");
} finally {
  await browser.close();
}
