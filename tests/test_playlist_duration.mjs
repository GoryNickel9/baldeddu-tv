import assert from "node:assert/strict";
import { test } from "node:test";
import { fillDurations, playlistTime, videoSeconds } from "../web/y/playlist-duration.js";

test("playlist duration keeps hours beyond a day and distinguishes incomplete totals", () => {
  assert.equal(playlistTime(0, false), "00:00:00");
  assert.equal(playlistTime(0, true), "--:--:--");
  assert.equal(playlistTime(65, false), "00:01:05");
  assert.equal(playlistTime(3661, true), "≥ 01:01:01");
  assert.equal(playlistTime(100 * 3600 + 59, false), "100:00:59");
  for (const len of [-1, 0, NaN, Infinity, "bad"]) assert.equal(videoSeconds({len}), 0);
  assert.equal(videoSeconds({len: "3600"}), 3600);
  assert.equal(videoSeconds({live: true, len: 600}), 0);
  assert.equal(videoSeconds({upcoming: true, len: 600}), 0);
});

const row = (key, fields) => ({ id: key.repeat(11), ...fields });
test("missing lengths are fetched once per ID with two workers, even after a failure", async () => {
  const rows = [row("a", {len: 1}), row("b"), row("c"), row("b"), row("d"), row("e", {live:true}),
    row("f", {upcoming:true}), {id:"bad"}, row("g")];
  const calls = [], lengths = [];
  let busy = 0, peak = 0;
  await fillDurations(rows, async id => {
    calls.push(id[0]);
    peak = Math.max(peak, ++busy);
    await Promise.resolve();
    busy--;
    if (id.startsWith("c")) throw Error("unavailable");
    return {len: 63, live: id.startsWith("g")};
  }, () => true, (indices, len) => lengths.push([indices, len]));
  assert.equal(peak, 2);
  assert.deepEqual(calls, ["b", "c", "d", "g"]);
  assert.deepEqual(lengths, [[[1, 3], 63], [[4], 63]]);
});

test("replacing a playlist stops queued work and ignores late replies", async () => {
  let active = true, calls = 0;
  await fillDurations(["a", "b", "c"].map(k => row(k)), async () => {
    calls++;
    await Promise.resolve();
    active = false;
    return {len: 12};
  }, () => active, () => assert.fail("stale panel"));
  assert.equal(calls, 2);
});
