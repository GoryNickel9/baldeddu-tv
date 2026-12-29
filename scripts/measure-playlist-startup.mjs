// Disposable Raspberry Pi containers forwarded over SSH, as in measure-pi-startup.mjs.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const origin = "http://127.0.0.1:19087";
const local = process.argv.includes("--local");
const ids = process.argv.slice(2).filter(s => s !== "--local");
assert.ok(ids.length && ids.every(id => /^[\w-]{11}$/.test(id)));
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const api = page.request;
  const rev = (await (await api.get(origin + "/y/homelab-revision.txt")).text()).trim();
  assert.match(rev, /^[a-f0-9]{40}$/);
  assert.equal((await (await api.get(origin + "/api/p/auth/me")).json()).accounts, false);
  console.log(rev, browser.version(), local ? "local preview" : "deployed");
  if (local) {
    for (const name of ["core.js", "video-preload.js"]) {
      const file = fileURLToPath(new URL("../web/y/" + name, import.meta.url));
      await page.route(origin + "/y/th-" + rev.slice(0, 20) + "/" + name, route =>
        route.fulfill({ path: file, contentType: "text/javascript" }));
    }
  }
  async function post(path, data) {
    const response = await api.post(origin + "/api/p/yt/" + path, { data, headers: { Origin: origin } });
    assert.ok(response.ok(), path + " " + response.status());
    return response.json();
  }
  const { id: list } = await post("pl/new", { title: "Startup test" });
  assert.match(list, /^HP[0-9a-f]{16}$/);
  await page.addInitScript(() => {
    try { localStorage.kofiShown = String(Date.now()); } catch {}
    window.routeTime = null;
    addEventListener("routed", () => { window.routeTime = performance.now(); }, { once: true });
  });
  page.on("pageerror", e => console.error(e.message.slice(0, 120)));
  try {
    for (const id of ids) await post("list", { list, video: { id, title: id }, on: true });
    for (const phase of ["direct", "thumbnail", "title", "visible"]) for (const id of ids) {
      await page.mouse.move(0, 0);
      // DeArrow hides original thumbnails. Only the thumbnail scenario needs them visible.
      await page.goto(origin + "/y/homelab-revision.txt");
      await page.evaluate(phase => localStorage.setItem("yt.settings", JSON.stringify({
        dearrow: phase !== "thumbnail", hideThumbs: phase !== "thumbnail",
      })), phase);
      await page.goto(origin + "/playlist?list=" + list, { waitUntil: "domcontentloaded" });
      const link = page.locator('.plrow[data-vid="' + id + '"] .card ' + (phase !== "thumbnail" ? "a.t" : ".th")).first();
      await link.waitFor({ timeout: 15000 });
      await page.evaluate(async rev => {
        const { player } = await import("/y/th-" + rev.slice(0, 20) + "/core.js");
        player.video.muted = true;
        window.samplePlayer = player;
      }, rev);
      if (phase !== "direct") {
        if (phase !== "visible") await link.hover({ timeout: 5000 });
        await page.waitForTimeout(1500);
      }
      const result = await link.evaluate((a, id) => {
        const p = window.samplePlayer, v = p.video;
        const state = p.hoverPreloads?.entries.get(id)?.state || "-";
        const start = performance.now();
        const routed = window.routeTime == null ? null : Math.round(start - window.routeTime);
        return new Promise(resolve => {
          const done = ms => {
            v.pause();
            const manifests = performance.getEntriesByType("resource")
              .filter(r => r.name.includes("/dash/" + id + ".mpd")).map(r => Math.round(r.startTime - start));
            resolve({ ms, state, height: v.videoHeight, method: p.attempt?.method, manifests, routed });
          };
          v.requestVideoFrameCallback(() => done(Math.round(performance.now() - start)));
          setTimeout(() => done(null), 20000);
          a.click();
        });
      }, id);
      console.log(JSON.stringify({ id, phase, ...result }));
      if (result.ms == null) process.exitCode = 1;
      await page.goto("about:blank");
    }
  } finally { await post("pl/del", { id: list }); }
} finally { await browser.close(); }
