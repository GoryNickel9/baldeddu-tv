import assert from "node:assert/strict";
import test from "node:test";

globalThis.document = { documentElement: {} };
globalThis.localStorage = { getItem: key => key === "yt.settings" ? '{"lang":"it"}' : null };
globalThis.fetch = async () => Response.json({});
const { accountStatsReport } = await import("../web/y/account-stats.js");

function habits(hours, days, weekdayCounts, weekdays) {
  weekdays ??= [hours.reduce((sum, value) => sum + value, 0), 0, 0, 0, 0, 0, 0];
  return accountStatsReport({ totals: {}, hours, weekdays, days, weekdayCounts }, 1);
}

function meters(html) {
  return [...html.matchAll(/<meter [^>]*value="([^"]+)"><\/meter><b>([^<]+)<\/b>/g)];
}

test("seven days yield daily four-hour averages and one occurrence of each weekday", () => {
  const hours = Array(24).fill(0);
  hours[0] = 1800;
  hours[3] = 2400;
  hours[4] = 1050;
  hours[23] = 420;
  const html = habits(hours, 7, Array(7).fill(1));
  assert.match(html, /Media giornaliera per fascia oraria/);
  const values = meters(html);
  assert.deepEqual(values.slice(0, 6).map(m => Number(m[1])), [600, 150, 0, 0, 0, 60]);
  assert.equal(values[0][2], "10 min 0 s");
  assert.equal(values[1][2], "2 min 30 s");
  assert.equal(Number(values[6][1]), 5670);
});

test("weekday averages use each calendar count even when the week wraps", () => {
  const hours = Array(24).fill(0);
  const totals = [54000, 3600, 0, 0, 0, 0, 3600];
  hours[12] = 61200;
  const html = habits(hours, 30, [5, 4, 4, 4, 4, 4, 5], totals);
  assert.match(html, /Media per giorno della settimana/);
  const weekdays = meters(html).slice(6);
  assert.deepEqual(weekdays.map(m => Number(m[1])), [10800, 900, 0, 0, 0, 0, 720]);
  assert.equal(weekdays[0][2], "3 h 0 min");
  assert.equal(weekdays[1][2], "15 min 0 s");
  assert.equal(weekdays[6][2], "12 min 0 s");
});

test("a missing weekday differs from one with no playback", () => {
  const html = habits(Array(24).fill(0), 1, [0, 0, 1, 0, 0, 0, 0]);
  assert.deepEqual(meters(html).slice(6).map(m => m[2]), ["—", "—", "0 s", "—", "—", "—", "—"]);
  assert.doesNotMatch(html, /NaN|Infinity/);
});

test("older servers without occurrence counts label weekday totals explicitly", () => {
  const hours = Array(24).fill(0);
  hours[12] = 1800;
  const html = habits(hours, 30);
  assert.match(html, /Totale per giorno della settimana/);
  assert.equal(meters(html)[6][2], "30 min 0 s");
});

test("today preserves the full duration and longer periods use their own day count", () => {
  const hours = Array(24).fill(0);
  hours[12] = 2700;
  assert.match(habits(hours, 1), /12–16.*?value="2700"><\/meter><b>45 min 0 s/);
  assert.match(habits(hours, 30), /12–16.*?value="90"><\/meter><b>1 min 30 s/);
  assert.doesNotMatch(habits(Array(24).fill(0), 0), /NaN|Infinity/);
});
