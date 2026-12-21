// Run with Node and Playwright installed. All requests are intercepted locally.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function check(browser) {
  const page = await browser.newPage({ locale: "it-IT" });
  page.setDefaultTimeout(10000);
  const id = "UC" + "a".repeat(22);
  const channel = "/channel/" + id;
  const api = "/api/v1/channels/" + id;
  const video = { type: "video", videoId: "abcdefghijk", authorId: id, title: "Ultimo tutorial", author: "Test" };
  const subs = { [id]: { name: "Test" }, other: { name: "Altro" } };
  const web = path.resolve(__dirname, "../web");
  await page.addInitScript(() => {
    localStorage.kofiNever = "1";
    localStorage.setItem("yt.settings", JSON.stringify({ lang: "it" }));
  });
  page.on("pageerror", e => console.error(e.message));
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.hostname !== "localhost") return route.abort();
    const p = url.pathname;
    if (p === channel) return route.fulfill({ path: path.join(web, "index.html") });
    if (p.startsWith("/y/") && fs.existsSync(web + p)) return route.fulfill({ path: web + p });
    if (p === api) return route.fulfill({ json: { author: "Test", authorId: id,
      latestVideos: [{ ...video, title: "Vecchio video popolare" }] } });
    if (p === api + "/videos" && url.searchParams.get("sort_by") === "newest")
      return route.fulfill({ json: { videos: [video] } });
    if (p.endsWith("/yt/lib")) return route.fulfill({ json: { subs } });
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("http://localhost" + channel);
  await page.locator(".ch-body").getByText(video.title, { exact: true }).first().waitFor();
  assert.doesNotMatch(await page.locator(".ch-body").innerText(), /Vecchio video popolare/);
  const button = page.locator(".ch-head [data-subbtn]");
  const rules = () => page.evaluate(async () => (await import("/y/util.js")).settings.bellRules);
  await page.evaluate(async () => { (await import("/y/util.js")).settings.bellRules = { other: "none" }; });
  for (const mode of ["none", "auto", "all"]) {
    await button.click();
    await page.locator('#popup [data-a="' + mode + '"]').click();
    if (mode === "auto") {
      assert.equal(await page.locator("#popup select, #modal.show").count(), 0);
      await page.locator("#popup input").first().fill("ISEE");
      await page.locator("#popup input").last().fill("live");
      await page.locator("#popup button[type=submit]").click();
    }
    assert.deepEqual(await rules(), { other: "none", [id]: mode === "auto" ? "auto:ISEE|live" : mode });
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try { await check(browser); } finally { await browser.close(); }
})();
