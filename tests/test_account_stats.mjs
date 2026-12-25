import assert from "node:assert/strict";
import test from "node:test";

globalThis.document = { documentElement: {} };
globalThis.localStorage = { getItem: key => key === "yt.settings" ? '{"lang":"it"}' : null };
globalThis.fetch = async () => Response.json({});
const { accountStatsReport } = await import("../web/y/account-stats.js");

function habits(hours, days) {
  const weekdays = [hours.reduce((sum, value) => sum + value, 0), 0, 0, 0, 0, 0, 0];
  return accountStatsReport({ totals: {}, hours, weekdays, days }, 1);
}

test("four-hour blocks average over all selected days, while weekday bars keep totals", () => {
  const hours = Array(24).fill(0);
  hours[0] = 1800;
  hours[3] = 2400;
  hours[4] = 1050;
  hours[23] = 420;
  const html = habits(hours, 7);
  assert.match(html, /Media giornaliera per fascia oraria/);
  const values = [...html.matchAll(/<meter [^>]*value="([^"]+)"><\/meter><b>([^<]+)<\/b>/g)];
  assert.deepEqual(values.slice(0, 6).map(m => Number(m[1])), [600, 150, 0, 0, 0, 60]);
  assert.equal(values[0][2], "10 min 0 s");
  assert.equal(values[1][2], "2 min 30 s");
  assert.equal(Number(values[6][1]), 5670);
});

test("today preserves the full duration and longer periods use their own day count", () => {
  const hours = Array(24).fill(0);
  hours[12] = 2700;
  assert.match(habits(hours, 1), /12–16.*?value="2700"><\/meter><b>45 min 0 s/);
  assert.match(habits(hours, 30), /12–16.*?value="90"><\/meter><b>1 min 30 s/);
  assert.doesNotMatch(habits(Array(24).fill(0), 0), /NaN|Infinity/);
});
