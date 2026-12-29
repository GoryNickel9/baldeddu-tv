// Run only on a disposable, account-free stack exposed on loopback.
import { createRequire } from "node:module";
import { mkdirSync, openSync, writeSync, closeSync } from "node:fs";

const [origin, id, label, duration, offset, rate] = process.argv.slice(2);
const seconds = Number(duration), delay = Number(offset), speed = Number(rate);
if (!/^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(origin) || new URL(origin).origin !== origin ||
    !/^[\w-]{11}$/.test(id || "") || !/^[\w-]{1,60}$/.test(label || "") ||
    !(seconds >= 1 && seconds <= 3600 && delay > 0 && delay <= 86400 && speed >= 0.25 && speed <= 2)) {
  throw Error("Usage: measure-live.mjs http://127.0.0.1:PORT ID LABEL SECONDS DELAY_SECONDS SPEED");
}
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || "playwright-core");
const dir = "build/qa/live";
mkdirSync(dir, { recursive: true });
const fd = openSync(dir + "/" + label + ".web.jsonl", "wx", 0o600);
const log = (type, payload) => writeSync(fd, JSON.stringify({ type, payload }) + "\n");
let browser, phase = "launch";
try {
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined,
    args: ["--autoplay-policy=no-user-gesture-required", "--mute-audio"] });
  const page = await browser.newPage({ serviceWorkers: "block" });
  phase = "isolated server check";
  const get = path => page.request.get(origin + path, { maxRedirects: 0, timeout: 10000 });
  const auth = await get("/api/p/auth/me");
  if (!auth.ok() || (await auth.json()).accounts !== false) throw Error();
  const version = await get("/y/homelab-revision.txt");
  const rev = version.ok() ? (await version.text()).trim() : "";
  if (rev && !/^[a-f0-9]{20,64}$/i.test(rev)) throw Error();
  await page.route("**/*", route => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort());
  page.on("pageerror", () => log("error", "page"));
  page.on("response", r => {
    if (new URL(r.url()).pathname.includes("/live/")) log("segment", { status: r.status() });
  });
  phase = "player";
  await page.goto(origin + "/watch?v=" + id, { waitUntil: "domcontentloaded" });
  const core = rev ? "/y/th-" + rev.slice(0, 20) + "/core.js" : "/y/core.js";
  await page.evaluate(async path => { window.qa = (await import(path)).player; }, core);
  await page.waitForFunction(d => {
    const p = window.qa;
    return p?.live && p.range()[1] - p.range()[0] >= d && p.video.readyState >= 2;
  }, delay, { timeout: 65000 });
  phase = "seek";
  await page.evaluate(d => {
    const p = window.qa;
    p.video.muted = true;
    p.play();
    p.seek(p.range()[1] - d);
  }, delay);
  await page.waitForFunction(d => {
    const p = window.qa, v = p.video;
    return !v.paused && !v.seeking && v.readyState >= 3 &&
      Math.abs(p.range()[1] - v.currentTime - d) <= Math.min(5, d / 2);
  }, delay, { timeout: 45000 });
  phase = "measurement";
  log("config", { seconds, delay, speed });
  await page.evaluate(target => {
    const p = window.qa, v = p.video, start = performance.now();
    const rows = [];
    let lastSample = -1;
    function record(event) {
      const t = v.currentTime, q = v.getVideoPlaybackQuality();
      const wall = (performance.now() - start) / 1000;
      if (!event && wall <= lastSample) return;
      if (!event) lastSample = wall;
      let buf = 0;
      for (let i = 0; i < v.buffered.length; i++) {
        if (v.buffered.start(i) <= t && t <= v.buffered.end(i)) buf = v.buffered.end(i) - t;
      }
      rows.push({ event, wall, t, lag: p.range()[1] - t,
        speed: v.playbackRate, frames: q.totalVideoFrames, dropped: q.droppedVideoFrames,
        buf, paused: v.paused, seeking: v.seeking, h: v.videoHeight });
    }
    for (const e of ["waiting","stalled","pause","playing","seeking","seeked","ratechange","error","ended"]) {
      v.addEventListener(e, () => record(e));
    }
    p.menuAct("speed", String(target));
    record(null);
    const timer = setInterval(() => record(null), 250);
    window.qaFlush = done => {
      if (done) { clearInterval(timer); record(null); }
      return rows.splice(0);
    };
  }, speed);
  const end = Date.now() + seconds * 1000;
  let done = false;
  while (!done) {
    await page.waitForTimeout(Math.max(0, Math.min(2000, end - Date.now())));
    done = Date.now() >= end;
    const rows = await page.evaluate(last => window.qaFlush(last), done);
    for (const row of rows) log(row.event ? "event" : "sample", row);
  }
  log("complete", true);
} catch {
  log("error", phase);
  console.error("Live diagnostic failed during " + phase);
  process.exitCode = 1;
} finally {
  closeSync(fd);
  await browser?.close();
}
