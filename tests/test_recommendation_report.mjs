import assert from "node:assert/strict";
import { recommendationSummary } from "../web/y/recommendation-report.js";

assert.equal(recommendationSummary(undefined).shown, 0);
const records = [
  {platform:"android", surface:"group", source:"unknown", shown:2, opened:1, repeat:1, seconds:31},
  {platform:"web", surface:"all", source:"subscriptions", shown:8, opened:2, repeat:4, seconds:90},
];
const report = recommendationSummary(records);
assert.deepEqual(report, {rows:[records[1], records[0]], shown:10, opened:3, repeats:5, unknown:2, seconds:121});
assert.equal(records[0].platform, "android");
