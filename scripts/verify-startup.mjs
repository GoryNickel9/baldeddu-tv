// Offline integration check. Run with Node and a local playwright-core + Chromium.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { existsSync } from "node:fs";

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
try {
  const page = await browser.newPage();
  const origin = "http://localhost";
  const script = name => readFile(new URL("../web/y/" + name, import.meta.url));
  const files = new Map([
    ["/", ["text/html", '<video muted playsinline></video><script src="/shaka.js"></script>']],
    ["/shaka.js", ["text/javascript", await script("lib/shaka-player.compiled.js")]],
    ["/metrics.js", ["text/javascript", await script("playback-metrics.js")]],
  ]);
  // Intercept all requests before the browser can open any socket.
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    const entry = url.origin === origin && files.get(url.pathname);
    return entry ? route.fulfill({ contentType: entry[0], body: entry[1] }) : route.abort();
  });
  await page.goto(origin);
  const bytes = Buffer.from(await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 160;
    canvas.height = 90;
    const ctx = canvas.getContext("2d");
    const recorder = new MediaRecorder(canvas.captureStream(25), { mimeType: "video/webm;codecs=vp8" });
    const result = new Promise(resolve => {
      recorder.ondataavailable = async e => resolve([...new Uint8Array(await e.data.arrayBuffer())]);
    });
    recorder.start();
    for (let i = 0; i < 25; ++i) {
      ctx.fillStyle = i % 2 ? "#111" : "#aaa";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      await new Promise(resolve => setTimeout(resolve, 40));
    }
    recorder.stop();
    return result;
  }));
  const split = bytes.indexOf(Buffer.from("1f43b675", "hex")); // WebM Cluster
  assert.ok(split > 0);
  files.set("/init.webm", ["video/webm", bytes.subarray(0, split)]);
  files.set("/first.webm", ["video/webm", bytes.subarray(split)]);
  files.set("/test.mpd", ["application/dash+xml", `<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"
    type="static" mediaPresentationDuration="PT1S" minBufferTime="PT0.1S"><Period>
    <AdaptationSet mimeType="video/webm" contentType="video" codecs="vp8">
      <Representation id="1" bandwidth="200000" width="160" height="90">
        <SegmentList duration="1"><Initialization sourceURL="/init.webm"/>
        <SegmentURL media="/first.webm"/></SegmentList>
      </Representation>
    </AdaptationSet></Period></MPD>`]);
  const events = await page.evaluate(async () => {
    const { observeDash, PlaybackMetrics } = await import("/metrics.js");
    const video = document.querySelector("video");
    const player = new shaka.Player();
    await player.attach(video);
    const attempt = { dashPath: "/test.mpd", timings: {} };
    observeDash(player.getNetworkingEngine(), shaka.net.NetworkingEngine, () => attempt);
    const events = [];
    const metrics = new PlaybackMetrics(video, e => events.push(e));
    const start = performance.now();
    await player.load("/test.mpd?ready=1");
    metrics.arm("video", "direct", start, attempt.timings);
    await video.play();
    await new Promise(resolve => setTimeout(resolve, 1100));
    await player.destroy();
    return events;
  });
  const times = events.find(e => e.event === "timings")?.timings;
  console.log(events);
  assert.equal(events.filter(e => e.event === "start").length, 1);
  for (const k of ["manifest", "segment", "playFrame", "firstFrame"]) assert.ok(times?.[k] >= 0, k);
  assert.ok(times.firstFrame >= times.playFrame);

  // Headless tabs stay visible. Simulate only the visibility signal and use
  // the real watch route, player, Shaka and generated video for the rest.
  const tab = await browser.newPage();
  const requests = [], errors = [];
  const id = "testvideo01";
  const manifest = `/api/p/dash/${id}.mpd`;
  const benchmark = process.argv.includes("--benchmark");
  const predictive = process.argv.includes("--predictive");
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  files.set(manifest, files.get("/test.mpd"));
  tab.on("pageerror", e => errors.push(e.message));
  await tab.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    const path = url.pathname;
    if (path === "/watch" || path === "/results" || path === "/") return route.fulfill({ path: fileURLToPath(new URL("../web/index.html", import.meta.url)) });
    if (benchmark) {
      if (path === "/api/p/yt/pos" && url.searchParams.get("ids") === id) {
        requests.push("resume");
        await delay(150);
      }
      if (path === manifest) await delay(200);
      if (path === "/first.webm" || path === "/init.webm") {
        requests.push(path);
        await delay(200);
      }
    }
    if (/^\/y\/[\w./-]+$/.test(path) && !path.includes("..")) {
      const file = fileURLToPath(new URL("../web" + path, import.meta.url));
      return existsSync(file) ? route.fulfill({ path: file }) : route.abort();
    }
    if (path === "/api/p/yt/lib") return route.fulfill({ json: {
      subs: {}, wl: [], likes: [], dislikes: [], playlists: {}, watched: [],
    } });
    if (path.startsWith("/api/v1/videos/")) {
      requests.push(path);
      if (benchmark) await delay(250);
      return route.fulfill({ json: { videoId: path.split("/").pop(), title: "Test", lengthSeconds: 1, adaptiveFormats: [{ itag: 1 }] } });
    }
    if (path === manifest) requests.push(path);
    const entry = files.get(path);
    return entry ? route.fulfill({ contentType: entry[0], body: entry[1] }) : route.fulfill({ json: {} });
  });
  if (predictive) {
    const ids = [id, "testvideo02", "testvideo03"];
    for (const key of ids) files.set(`/api/p/dash/${key}.mpd`, files.get("/test.mpd"));
    await tab.route("**/api/p/yt/feed*", route => route.fulfill({ json: {
      items: ids.map(id => ({ id, title: id, lengthSeconds: 240, published: 1700000000 })),
    }}));
    await tab.addInitScript(() => {
      localStorage.setItem("yt.settings", JSON.stringify({ hideThumbs: false }));
      addEventListener("routed", () => { window.rendered = true; });
    });
    await tab.goto(origin + "/?chip=recent");
    await tab.waitForFunction(() => window.rendered);
    assert.equal(await tab.locator("#page .card.grid").count(), 3);
    await tab.addStyleTag({ content: `
      #page .vgrid { display:block; min-height:2000px; }
      #page .card.grid { width:230px; height:300px; }
    ` });
    await tab.evaluate(async () => {
      window.p = (await import("/y/core.js")).player;
      window.settings = (await import("/y/util.js")).settings;
      window.p.video.muted = true;
      window.readyIds = () => [...window.p.hoverPreloads.entries].filter(([,e]) => e.state === "ready").map(([key]) => key);
      dispatchEvent(new Event("resize"));
    });
    await tab.waitForFunction(() => window.readyIds().length === 2, null, {timeout: 3000}).catch(async e => {
      console.log(requests, errors, await tab.evaluate(async () => ({
        visible: (await import("/y/video-preload.js")).visibleVideos(document,innerWidth,innerHeight),
        boxes: [...document.querySelectorAll(".card.grid .th")].map(el => el.getBoundingClientRect().toJSON()),
        state: [...window.p.hoverPreloads.entries].map(([id,e]) => [id,e.state]),
      })));
      throw e;
    });
    assert.deepEqual(await tab.evaluate(() => window.readyIds()), ids.slice(0,2));
    assert.ok(!requests.some(r => r.includes(ids[2])));
    await tab.evaluate(() => scrollTo(0, 260));
    await tab.waitForFunction(() => window.readyIds().includes("testvideo03"), null, {timeout:5000});
    assert.deepEqual(await tab.evaluate(() => window.readyIds()), ids.slice(1));
    await tab.evaluate(() => { window.settings.dataSaver = true; });
    assert.deepEqual(await tab.evaluate(() => window.readyIds()), []);
    await tab.evaluate(() => {
      window.settings.dataSaver = false;
      document.querySelector('[data-vid="testvideo02"] a.t').dispatchEvent(new PointerEvent("pointerdown", {bubbles:true, button:0}));
    });
    await tab.waitForFunction(() => window.readyIds().includes("testvideo02"), null, {timeout:5000});
    await tab.evaluate(() => {
      window.p.video.requestVideoFrameCallback(() => window.didPlay = true);
      document.querySelector('[data-vid="testvideo02"] a.t').click();
    });
    await tab.waitForFunction(() => window.didPlay, null, {timeout:5000});
    assert.deepEqual(await tab.evaluate(() => window.readyIds()), []);
    assert.deepEqual(errors, []);
    console.log("Predictive Home, scroll, data saver, pointerdown and first frame passed");
  } else if (benchmark) {
    for (const hover of [0, 1500]) {
      const samples = [];
      for (let i = 0; i < 7; i++) {
        await tab.goto(origin + "/results?search_query=demo");
        await tab.waitForFunction(() => !!document.body.dataset.route);
        await tab.mouse.move(0, 0);
        requests.length = 0;
        await tab.evaluate(id => {
          document.body.insertAdjacentHTML("beforeend", `<div class="card grid" data-vid="${id}" style="position:fixed;left:100px;top:100px;z-index:99999"><a id="sample" class="th" data-nav href="/watch?v=${id}" style="display:block;width:200px;height:120px">Test</a></div>`);
        }, id);
        if (hover) {
          await tab.locator("#sample").hover({ timeout: 3000 });
          await delay(hover);
        }
        const early = requests.includes("/first.webm");
        if (!process.argv.includes("--baseline")) assert.equal(early, hover > 0);
        await tab.evaluate(async () => {
          const video = (await import("/y/core.js")).player.video;
          const start = performance.now();
          video.requestVideoFrameCallback(() => window.frameMs = Math.round(performance.now() - start));
          document.querySelector("#sample").click();
        });
        await tab.waitForFunction(() => window.frameMs, null, { timeout: 5000 });
        samples.push(await tab.evaluate(() => window.frameMs));
        if (!i) console.log({ hover, early, requests: [...requests] });
        assert.ok(requests.includes("resume"));
        assert.equal(requests.filter(p => p === "/first.webm").length, 1);
        assert.equal(requests.filter(p => p === manifest).length, 1);
        assert.deepEqual(errors, []);
      }
      console.log({ hover, samples, median: [...samples].sort((a, b) => a - b)[3] });
    }
  } else {
    await tab.addInitScript(() => {
      Object.defineProperty(document, "hidden", { configurable: true, value: true });
      document.addEventListener("playing", e => {
        if (e.target.matches(".ytp video")) window.played = true;
      }, true);
    });
    await tab.goto(`${origin}/watch?v=${id}`);
    await tab.waitForFunction(() => document.body.dataset.route === "watch");
    await tab.waitForTimeout(16000);
    assert.deepEqual(requests, []);
    await tab.evaluate(() => {
      delete document.hidden;
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await tab.waitForFunction(() => window.played || document.querySelector(".ytp-err, #page > .empty")?.textContent,
      null, { timeout: 20000 });
    assert.deepEqual(errors, []);
    assert.equal(await tab.evaluate(() => window.played), true, await tab.locator("#page").innerText());
    assert.equal(requests.filter(path => path === manifest).length, 1);
    console.log("Background watch started once after 16 seconds hidden");
  }
} finally {
  await browser.close();
}
