import assert from "node:assert/strict";

globalThis.window = {requestIdleCallback() {}};
globalThis.matchMedia = () => ({matches: false});
globalThis.addEventListener = () => {};
globalThis.fetch = async () => Response.json({});
globalThis.document = {documentElement: {classList: {toggle() {}}}};
const { sponsorSeconds } = await import("../web/y/player.js");
const segment = {cat: "sponsor", start: 10, end: 30};
assert.equal(sponsorSeconds(segment, 10, 30), 20);
assert.equal(sponsorSeconds(segment, 12, 35), 18);
assert.equal(sponsorSeconds(segment, 12, 25), 13);
assert.equal(sponsorSeconds(segment, 16, 16), 0);
assert.equal(sponsorSeconds(segment, 16, 12), 0);
assert.equal(sponsorSeconds(segment, 7, 30), 0);
assert.equal(sponsorSeconds(segment, 12, NaN), 0);
assert.equal(sponsorSeconds({...segment, cat: "poi_highlight"}, 12, 30), 0);
