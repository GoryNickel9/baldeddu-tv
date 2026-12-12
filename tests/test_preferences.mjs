import assert from "node:assert/strict";
import { accountReminders, enforceHiddenOriginals, mergePreferences, preferenceRequest, sharedSettings } from "../web/y/preferences.js";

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

// An older client can upload an inconsistent pair. Keep the original hidden
// and repair the server snapshot without overwriting an unrelated change.
const legacy = { dearrow: false, hideThumbs: false };
const before = sharedSettings(legacy);
const migrated = mergePreferences(legacy, before, { dearrow: true, hideThumbs: false });
assert.deepEqual(legacy, { dearrow: true, hideThumbs: true });
assert.deepEqual(preferenceRequest("alice", sharedSettings(legacy), migrated.baseline).changes, { hideThumbs: true });
mergePreferences(legacy, sharedSettings(legacy), { dearrow: false, hideThumbs: false });
assert.deepEqual(legacy, { dearrow: false, hideThumbs: false });
mergePreferences(legacy, sharedSettings(legacy), { hideThumbs: true });
assert.deepEqual(legacy, { dearrow: false, hideThumbs: true });
const inFlight = sharedSettings(legacy);
legacy.dearrow = true;
mergePreferences(legacy, inFlight, { dearrow: false, hideThumbs: false });
assert.deepEqual(legacy, { dearrow: true, hideThumbs: true });

const enabled = sharedSettings(legacy);
legacy.hideThumbs = false;
enforceHiddenOriginals(legacy, "hideThumbs");
assert.deepEqual(legacy, { dearrow: false, hideThumbs: false });
assert.deepEqual(preferenceRequest("alice", sharedSettings(legacy), enabled).changes, legacy);

// An older response enabling DeArrow must not cancel a newer request for originals.
const hidingOnly = { dearrow: false, hideThumbs: true };
const prior = sharedSettings(hidingOnly);
hidingOnly.hideThumbs = false;
mergePreferences(hidingOnly, prior, { dearrow: true, hideThumbs: true });
assert.deepEqual(hidingOnly, { dearrow: false, hideThumbs: false });

// Old browser settings belong to the last acknowledged user only. The new
// account starts clean and can set reminders even with preference sync off.
const memory = new Map([["settingsAccount", "alice"]]);
const local = { get: (k, fallback) => memory.get(k) ?? fallback, set: (k, v) => memory.set(k, v) };
const thresholds = { breakMinutes: 45, dailyMinutes: 120 };
accountReminders("alice", thresholds, local);
const saveBob = accountReminders("bob", thresholds, local);
assert.deepEqual(thresholds, { breakMinutes: 0, dailyMinutes: 0 });
thresholds.dailyMinutes = 30;
saveBob();
accountReminders("alice", thresholds, local);
assert.deepEqual(thresholds, { breakMinutes: 45, dailyMinutes: 120 });
accountReminders("bob", thresholds, local);
assert.deepEqual(thresholds, { breakMinutes: 0, dailyMinutes: 30 });
