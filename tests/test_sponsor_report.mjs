import assert from "node:assert/strict";
import { test } from "node:test";
import { contributorId, sponsorReport } from "../web/y/sponsor-report.js";

const draft = { start: "1,125", end: "10.5", category: "intro" };
const video = "abcdefg-123";
const report = (change, duration = 10.5, id = video) => sponsorReport(id, duration, { ...draft, ...change }, { intro: true });

test("SponsorBlock reports use seconds and only the selected skip category", () => {
  const body = report({});
  assert.equal(body.videoID, video);
  assert.equal(body.videoDuration, 10.5);
  assert.deepEqual(body.segments, [{ category: "intro", actionType: "skip", segment: [1.125, 10.5] }]);
  assert.ok(!("userID" in body));
});

test("reject missing, reversed, non-finite and out-of-range boundaries", () => {
  for (const start of ["", "-1", "10.5", "11", "NaN", "1:30", "1e2"]) assert.equal(report({ start }), null);
  for (const end of ["", "0", "11", "Infinity"]) assert.equal(report({ end }), null);
  for (const category of ["poi_highlight", "constructor"]) assert.equal(report({ category }), null);
  assert.equal(report({}, Infinity), null);
  assert.equal(report({}, 10.5, "invalid"), null);
});

test("local contributor identity persists for subsequent reports", () => {
  const data = new Map();
  const storage = { getItem: key => data.get(key), setItem: (key, value) => data.set(key, value) };
  const id = contributorId(storage);
  assert.match(id, /^[a-f0-9]{64}$/);
  assert.equal(contributorId(storage), id);
});
