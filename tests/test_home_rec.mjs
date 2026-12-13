// node tests/test_home_rec.mjs
import assert from "node:assert/strict";
import { withTimeout, serverHomeUsable, recOn, recTick, recRestart, recDoneOnHide } from "../web/y/homerec.js";

// a slow or failed answer becomes null, so Home falls back to its own mix
const later = (ms, x) => new Promise((r) => setTimeout(() => r(x), ms));
assert.equal(await withTimeout(later(200, { items: [1] }), 20), null);
assert.equal(await withTimeout(Promise.reject(new Error("409")), 1000), null);
assert.deepEqual(await withTimeout(later(5, { items: [1] }), 1000), { items: [1] });
assert.equal(await withTimeout(Promise.resolve(0), 50), 0);

assert.equal(serverHomeUsable(null), false);
assert.equal(serverHomeUsable(undefined), false);
assert.equal(serverHomeUsable({}), false);
assert.equal(serverHomeUsable({ items: [] }), false);
assert.equal(serverHomeUsable({ items: "x" }), false);
assert.equal(serverHomeUsable({ error: "off" }), false);
assert.equal(serverHomeUsable({ items: [{ id: "aaaaaaaaaaa" }], personal: false }), true);

// a regular video's viewing: only time watched with both switches on counts
assert.equal(recOn(undefined), false);
assert.equal(recOn({ learn: true, home: false }), false);
assert.equal(recOn({ learn: false, home: true }), false);
assert.equal(recOn({ learn: true, home: true }), true);
const w = { sigT: 0, sigAt: 1000, sigSent: false, sigOn: false };
for (let i = 0; i < 1200; i++) recTick(w, false, 1, 2000);     // 20 minutes with "Personal recommendations" off
assert.equal(w.sigT, 0);
recTick(w, true, 1, 5000);                                     // switched on while it plays: a new viewing from now
assert.deepEqual(w, { sigT: 0, sigAt: 5000, sigSent: false, sigOn: true });
for (let i = 0; i < 60; i++) recTick(w, true, 1, 6000);
recTick(w, true, 30, 6000);                                    // a seek isn't watching
assert.equal(w.sigT, 60);
assert.equal(w.sigAt, 5000);
w.sigSent = true;
recTick(w, false, 1, 7000);                                    // switched off: nothing of it is sent any more
assert.deepEqual(w, { sigT: 0, sigAt: 7000, sigSent: false, sigOn: false });
// resetting what was learned starts it anew too: only what is watched after the reset counts
const r = { sigT: 300, sigAt: 1000, sigSent: true, sigOn: true };
recRestart(r, 9000);
assert.deepEqual(r, { sigT: 0, sigAt: 9000, sigSent: false, sigOn: true });

// hiding the tab with the video paused doesn't end the viewing: it may be watched to the end later
assert.equal(recDoneOnHide({ paused: true, ended: false }), false);
assert.equal(recDoneOnHide({ paused: false, ended: false }), false);
assert.equal(recDoneOnHide({ paused: true, ended: true }), true);
assert.equal(recDoneOnHide(null), false);

console.log("home recommendations: ok");
