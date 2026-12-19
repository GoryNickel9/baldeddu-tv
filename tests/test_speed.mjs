// node tests/test_speed.mjs
import assert from "node:assert/strict";
import { SPEEDS, startRate, isPick, caughtUpToLive } from "../web/y/speed.js";

// the player's speeds, normal among them
assert.ok(SPEEDS.includes(1) && SPEEDS.includes(2));

assert.equal(startRate(1), 1);
assert.equal(startRate(1.25), 1.25);
assert.equal(startRate("1.5"), 1.5);
for (const d of [0, -1, "", "x", null, undefined, NaN, Infinity]) assert.equal(startRate(d), 1, String(d));

// a pick: a rate the viewer changed while watching
assert.equal(isPick(1.5, 1), true);
assert.equal(isPick(1, 1.5), true);   // back to normal is a pick too
// not a pick: while loading, held down for 2x, the rate the load set (a late event), 0 (waiting for data)
assert.equal(isPick(1.5, 1, { loading: true }), false);
assert.equal(isPick(2, 1, { held: true }), false);
assert.equal(isPick(1.25, 1.25), false);
assert.equal(isPick(0, 1.5), false);
assert.equal(isPick(NaN, 1), false);

assert.equal(caughtUpToLive(3600, 2900, 1.5), false);
assert.equal(caughtUpToLive(3600, 3597, 1.5), true);
assert.equal(caughtUpToLive(3600, 3597, 0.75), false);
assert.equal(caughtUpToLive(0, 0, 1.5), false);
assert.equal(caughtUpToLive(NaN, 0, 1.5), false);

console.log("speed OK");
