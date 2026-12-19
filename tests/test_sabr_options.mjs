import test from "node:test";
import assert from "node:assert/strict";
import { playerOptions, fetchPlayer, MissingPlayerResponse, sessionFresh } from "../server/sabr/player-options.mjs";

test("refusals expire after two minutes, usable sessions after four hours", () => {
  for (const [failed, ttl] of [[true, 120_000], [false, 14_400_000]]) {
    const session = { at: 123, failed };
    assert.ok(sessionFresh(session, 123 + ttl - 1));
    assert.equal(sessionFresh(session, 123 + ttl), false);
  }
});

test("a confirmed rotation retries immediately and a second failure throttles tracks again", async () => {
  let now = 0, calls = 0;
  const o = playerOptions({ clock: () => now });
  const run = rotated => o.prepare("id", "it", "IT", () => {
    calls++;
    throw new MissingPlayerResponse(429);
  }, rotated);
  await assert.rejects(run(false), /429/);
  now = 100;
  await assert.rejects(run(true), /429/);
  assert.equal(calls, 2);
  now = 30_000;
  await assert.rejects(run(false), /429/);
  assert.equal(calls, 2);
  assert.equal(await o.prepare("id", "it", "IT", () => "ready", true), "ready");
});

const html = JSON.stringify({ PLAYER_JS_URL: "/player.js", STS: 45, INNERTUBE_CLIENT_VERSION: "1.0" });
const fastResult = { formats: new Map([["140", {}]]) };

test("a missing watch response backs off by video for 30 seconds, without counting retries", async () => {
  let now = 100;
  const o = playerOptions({ clock: () => now });
  const run = (vid, page) => o.prepare(vid, "it", "IT", page);
  const blocked = new MissingPlayerResponse(429);
  await assert.rejects(run("A", async () => { throw blocked; }), { code: 502, message: /429/ });
  now += 29_999;
  await assert.rejects(run("A", () => "unexpected retry"), e => e === blocked);
  assert.equal(await run("B", () => "other page"), "other page");
  assert.equal(o.configure({}).standard, 2);
  now++;
  assert.equal(await run("A", () => "ready"), "ready");
  await assert.rejects(run("A", () => { throw Error("offline"); }), /offline/);
  assert.equal(await run("A", () => "retry"), "retry");
});

test("a blocked watch page leaves fast requests available and the failure map bounded", async () => {
  const o = playerOptions({ clock: () => 1, warm: learn => learn(html), request: async () => fastResult });
  for (let i = 0; i <= 500; i++) {
    await assert.rejects(o.prepare(String(i), "it", "IT", () => { throw new MissingPlayerResponse(403); }), /403/);
  }
  assert.equal(await o.prepare("0", "it", "IT", () => "evicted"), "evicted");
  o.configure({ warm: true, fast: true });
  await o.settled();
  assert.equal(await o.prepare("500", "it", "IT", () => "page"), fastResult);
});

for (const warm of [false, true]) for (const fast of [false, true]) {
  test("SABR warm=" + warm + " fast=" + fast, async () => {
    let calls = 0, now = 0;
    const o = playerOptions({ warm: async learn => { calls++; learn(html); },
      request: async () => fastResult, clock: () => now });
    const settings = { warm, fast };
    o.configure(settings);
    await o.settled();
    const run = () => o.prepare("id", "it", "IT", learn => { learn(html); return "page"; });
    assert.equal(await run(), fast && warm ? fastResult : "page");
    assert.equal(await run(), fast ? fastResult : "page");
    const counts = o.configure(settings);
    assert.equal(counts.fast, fast ? warm ? 2 : 1 : 0);
    assert.equal(counts.standard + counts.fast, 2);
    assert.equal(calls, Number(warm));
    now += 3600_001;
    assert.equal(await run(), "page");
    o.configure(settings);
    await o.settled();
    assert.equal(calls, Number(warm) * 2);
    o.configure({ warm: false, fast: false });
    assert.equal(await run(), "page");
  });
}

test("failed or incomplete fast responses return to the standard page once", async () => {
  for (const request of [async () => null, async () => { throw Error("timeout"); }, async () => ({ formats: new Map() })]) {
    const o = playerOptions({ warm: learn => learn(html), request });
    o.configure({ warm: true, fast: true });
    await o.settled();
    assert.equal(await o.prepare("id", "it", "IT", () => "page"), "page");
    assert.equal(o.configure({}).fallback, 1);
  }
});

test("warm errors back off, without blocking ordinary requests", async () => {
  const o = playerOptions({ warm: () => { throw Error("offline"); } });
  o.configure({ warm: true });
  await o.settled();
  assert.equal(o.configure({ warm: true }).warmErrors, 1);
  assert.equal(await o.prepare("id", "it", "IT", () => "ok"), "ok");
});

test("fast requests require matching, playable video metadata", async () => {
  const d = { videoDetails: { videoId: "id" }, playabilityStatus: { status: "OK" },
    streamingData: { serverAbrStreamingUrl: "stream", adaptiveFormats: [{ itag: 140, mimeType: "audio/mp4" }, { itag: 137, mimeType: "video/mp4" }] },
    playerConfig: { mediaCommonConfig: { mediaUstreamerRequestConfig: { videoPlaybackUstreamerConfig: "config" } } } };
  const get = () => fetchPlayer("id", "it", "IT", { ver: "1.0", sts: 45 }, "test",
    async (_url, init) => { assert.equal(JSON.parse(init.body).context.client.hl, "it"); return { ok: true, json: async () => d }; });
  assert.equal((await get()).ustreamer, "config");
  const video = d.streamingData.adaptiveFormats.pop();
  assert.equal(await get(), null);
  d.streamingData.adaptiveFormats.push(video);
  d.videoDetails.isLive = true;
  assert.equal(await get(), null);
  d.videoDetails = { videoId: "other" };
  assert.equal(await get(), null);
  d.videoDetails.videoId = "id";
  d.playabilityStatus.status = "ERROR";
  assert.equal(await get(), null);
});
