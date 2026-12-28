// Only run against the disposable Pi stack forwarded to loopback.
import { createRequire } from "node:module";
import assert from "node:assert/strict";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const origin = "http://127.0.0.1:19087";
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
try {
  const ids = process.argv.slice(2).filter(s => s !== "--cold-hover");
  const phases = process.argv.includes("--cold-hover") ? ["cold-hover"] : ["cold", "warm", "hover"];
  assert.ok(ids.length && ids.every(id => /^[\w-]{11}$/.test(id)));
  const tab = await browser.newPage();
  const rev = (await (await tab.request.get(origin + "/y/homelab-revision.txt")).text()).trim();
  console.log(rev, browser.version());
  const me = await (await tab.request.get(origin + "/api/p/auth/me")).json();
  assert.equal(me.accounts, false);
  let clicked = false, early = false, segments = 0;
  tab.on("request", r => {
    if (r.resourceType() === "media" || /\/latest_version|\/videoplayback|\/api\/p\/stream/.test(r.url())) {
      segments++;
      if (!clicked) early = true;
    }
  });
  tab.on("pageerror", e => console.log(e.name, e.message.slice(0, 100)));
  for (const phase of phases) for (const id of ids) {
    await tab.goto(origin + "/results?search_query=demo", {waitUntil:"domcontentloaded"});
    await tab.waitForFunction(() => !!document.body.dataset.route, null, {timeout: 10000});
    await tab.mouse.move(0,0);
    clicked = early = false;
    segments = 0;
    await tab.evaluate(async ({id, rev}) => {
      const {player} = await import("/y/th-" + rev.slice(0,20) + "/core.js");
      window.samplePlayer = player;
      player.video.muted = true;
      document.body.insertAdjacentHTML("beforeend", `<div class="card grid" data-vid="${id}" style="position:fixed;left:100px;top:100px;z-index:99999"><a id="sample" class="th" data-nav href="/watch?v=${id}" style="display:block;width:200px;height:120px">Test</a></div>`);
    }, {id, rev});
    if (phase.endsWith("hover")) {
      await tab.locator("#sample").hover({timeout:3000});
      await tab.waitForTimeout(1500);
    }
    clicked = true;
    const result = await tab.evaluate(async () => {
      const p = window.samplePlayer, v = p.video;
      const state = p.hoverPreloads?.entries.values().next().value?.state || "-";
      const start = performance.now();
      return new Promise(resolve => {
        const done = ms => {
          v.pause();
          resolve({ms, state, height:v.videoHeight, step:p.attempt?.phase, method:p.attempt?.method});
        };
        v.requestVideoFrameCallback(() => done(Math.round(performance.now()-start)));
        setTimeout(() => done(null), 20000);
        document.querySelector("#sample").click();
      });
    });
    console.log(JSON.stringify({id,phase,early,segments,...result}));
    await tab.goto("about:blank");
  }
} finally {
  await browser.close();
}
