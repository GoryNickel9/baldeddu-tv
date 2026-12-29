// Run with a disposable pair of containers, never a personal library.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const probe = process.argv.includes("--probe");
const [target, key, prefix, ...ids] = process.argv.slice(2).filter(s => s !== "--probe");
assert.match(target, /^\w[\w.-]*@[\w.-]+$/);
assert.match(prefix, /^btv-predict-[a-z0-9]+$/);
assert.equal(ids.length, 3);
for (const id of ids) assert.match(id, /^[\w-]{11}$/);
const helper = await readFile(new URL("pi_playback_counters.py", import.meta.url), "utf8");
const ssh = spawn("ssh", ["-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
  "-o", "ExitOnForwardFailure=yes", "-i", key, "-L", "127.0.0.1:19087:127.0.0.1:19087",
  target, "python3 -u -c '" + helper.replaceAll("'", "'\\''") + "' " + prefix],
  { stdio: ["pipe", "pipe", "inherit"] });
const rows = createInterface({ input: ssh.stdout })[Symbol.asyncIterator]();
async function counters(command) {
  if (command) ssh.stdin.write(command + "\n");
  const { value, done } = await rows.next();
  assert.ok(!done, "Pi counter process stopped");
  return JSON.parse(value);
}
const origin = "http://127.0.0.1:19087";
let browser;
try {
  console.error(await counters());
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 } });
  const rev = (await (await ctx.request.get(origin + "/y/homelab-revision.txt")).text()).trim();
  assert.match(rev, /^[a-f0-9]{40}$/);
  assert.equal((await (await ctx.request.get(origin + "/api/p/auth/me")).json()).accounts, false);
  console.error(rev, browser.version());
  const base = "/y/th-" + rev.slice(0,20) + "/";
  const baseline = new Map(["core.js", "player.js", "watch.js", "shorts-preload.js"].map(name =>
    [name, execFileSync("git", ["show", "15d5f08c5156265c74dbb16bf759543d046ca23e:web/y/" + name])]));
  let version;
  // Both builds run checkout sources over the same ARM64 web and playback services.
  await ctx.route(origin + base + "*.js*", async route => {
    const name = new URL(route.request().url()).pathname.slice(base.length);
    if (!/^[\w-]+\.js$/.test(name) || ["app-version.js","local.js"].includes(name)) return route.continue();
    if (version === "A" && baseline.has(name)) {
      return route.fulfill({ contentType: "text/javascript", body: baseline.get(name) });
    }
    return route.fulfill({ path: fileURLToPath(new URL("../web/y/" + name, import.meta.url)) });
  });
  await ctx.addInitScript(() => {
    localStorage.setItem("yt.settings", JSON.stringify({ homeOff: true }));
    addEventListener("routed", () => { window.rendered = true; });
  });
  // Warm metadata for all three videos outside the measured windows.
  for (const id of ids) {
    const response = await ctx.request.get(origin + "/api/v1/videos/" + id);
    assert.ok(response.ok());
  }
  for (const scenario of probe ? ["immediate"] : ["immediate","visible","idle"]) {
    for (let i = 0; i < ids.length; ++i) {
      for (version of probe ? "B" : "ABBA") await measure(scenario, i);
    }
  }
  async function measure(scenario, i) {
    const tab = await ctx.newPage();
    const errors = [];
    const manifests = [];
    tab.on("request", r => {
      const path = new URL(r.url()).pathname;
      if (path.startsWith("/api/p/dash/")) manifests.push(path.split("/").pop());
    });
    tab.on("pageerror", e => errors.push(e.message));
    await tab.goto(origin);
    await tab.waitForFunction(() => window.rendered, null, {timeout: 10000});
    const order = [ids[i], ids[(i+1)%3], ids[(i+2)%3]];
    const chosen = i === 1 ? 1 : 0;
    if (chosen) [order[0], order[1]] = [order[1], order[0]];
    await tab.evaluate(async base => {
      window.core = await import(base + "core.js");
      window.core.player.video.muted = true;
    }, base);
    await tab.waitForTimeout(500);
    await counters("start");
    const began = Date.now();
    await tab.evaluate(order => {
      const page = document.querySelector("#page");
      page.innerHTML = '<div data-ctx="home"><div class="vgrid"></div></div>';
      const grid = page.querySelector(".vgrid");
      order.forEach((id, i) => {
        grid.insertAdjacentHTML("beforeend", `<div class="card grid" data-vid="${id}" style="position:fixed;left:${300+i*290}px;top:${i===2?1200:180}px;width:250px;z-index:9999"><a class="th" data-nav href="/watch?v=${id}" style="display:block;width:250px;height:150px">Test</a></div>`);
      });
      window.dispatchEvent(new CustomEvent("routed"));
    }, order);
    if (scenario !== "immediate") await tab.waitForTimeout(2500);
    const ready = await tab.evaluate(() => [...window.core.player.hoverPreloads.entries].map(([id,e]) => [id,e.state]));
    assert.ok(!ready.some(([id]) => id === order[2]));
    const pre = scenario === "immediate" ? null : await counters("pre");
    let frame = null, pressed = null;
    if (scenario !== "idle") {
      const pos = await tab.locator(".card.grid .th").nth(chosen).boundingBox();
      await tab.mouse.move(pos.x+80, pos.y+60);
      await tab.evaluate(() => {
        document.addEventListener("click", () => {
          const start = performance.now();
          const v = window.core.player.video;
          v.requestVideoFrameCallback(() => {
            window.first = {ms:Math.round(performance.now()-start),height:v.videoHeight};
            v.pause();
          });
        }, {capture:true,once:true});
      });
      await tab.mouse.down();
      await tab.waitForTimeout(75);
      pressed = await tab.evaluate(id => {
        const entry = window.core.player.hoverPreloads.entries.get(id);
        return entry?.state === "loading" && entry.manager ? "pending" : entry?.state || "-";
      }, order[chosen]);
      await tab.mouse.up();
      await tab.waitForFunction(() => window.first, null, {timeout:20000});
      frame = await tab.evaluate(() => window.first);
    }
    await tab.close();
    await new Promise(resolve => setTimeout(resolve, Math.max(0, 5000-(Date.now()-began))));
    const totals = await counters("stop");
    console.log(JSON.stringify({version,scenario,i,chosen,ready,pressed,manifests,frame,pre,totals,errors}));
    assert.deepEqual(errors, []);
  }
} finally {
  ssh.stdin.end();
  await browser?.close();
}
