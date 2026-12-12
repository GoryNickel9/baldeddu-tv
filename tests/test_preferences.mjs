import assert from "node:assert/strict";
import { mergePreferences, preferenceRequest, sharedSettings } from "../web/y/preferences.js";

const s = {
  lang: "auto", ambient: false, theme: "spatial", quality: "auto", speed: 1, dearrow: true, daService: "off",
  daPrivateVotes: true, daDataServer: "https://private.example", deviceName: "phone",
  serverPass: "secret", fx: { preset: "flat", night: true },
};
const sent = sharedSettings(s);
for (const k of ["ambient", "lang", "deviceName", "daDataServer", "daPrivateVotes", "serverPass"])
  assert(!Object.hasOwn(sent, k));
assert.equal(sent.fx.gains.length, 10);
assert.equal(sent.theme, "spatial");
assert(!Object.hasOwn(sharedSettings({theme: "system"}), "theme"));
assert.deepEqual(preferenceRequest("alice", sent, null), { account: "alice", seed: sent });

s.speed = 2; // local edit while the first request is in flight
const { baseline, changed } = mergePreferences(s, sent, {
  ...sent, quality: "720", dearrow: false, speed: 1.5, theme: "dark", serverPass: "other",
});
assert.equal(s.quality, "720");
assert(!s.dearrow);
assert.equal(s.speed, 2);
assert.equal(s.theme, "dark");
assert.equal(s.serverPass, "secret");
assert.deepEqual(changed.sort(), ["dearrow", "quality", "theme"]);
assert.deepEqual(preferenceRequest("alice", sharedSettings(s), baseline).changes, { speed: 2 });
