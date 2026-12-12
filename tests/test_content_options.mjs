import assert from "node:assert/strict";
import { acceptsVideo, homeView, homeSelection, words, parseIds, tickViewing, loadChannelLists } from "../web/y/content-options.js";
import { sharedSettings, preferenceRequest } from "../web/y/preferences.js";

for (const key of ["all", "recent", "new", "discover"]) assert.equal(homeView(null, { homeStart: key }), key);
assert.equal(homeView("watched", { homeStart: "recent" }), "all");
assert.equal(homeView("watched", { calm: true }), "recent");
for (const old of ["live", "music", "news", "game", "sports", "learn", "fashion", "movie", "cook"])
  assert.equal(homeView(old, {}), "all");
const special = 'Sport & caffè + «🎥» #1 "><img src=x>';
const subscribed = "UC" + "s".repeat(22), removed = "UC" + "x".repeat(22);
const choices = { groups: [
  {name: "all", channels:[subscribed]},
  {name: special, channels:[subscribed, removed, subscribed, "&g=test"]},
  {name: "Vuoto", channels:[]},
], subs:{[subscribed]:{}, "&g=test":{}} };
const selected = homeSelection(new URLSearchParams({g:special}), {homeStart:"new"}, choices);
assert.equal(selected.chip, "group");
assert.equal(selected.group.name, special);
assert.deepEqual([...selected.channels], [subscribed]);
assert.equal(homeSelection("?g=all", {}, choices).chip, "group");
assert.equal(homeSelection("?g=Vuoto", {}, choices).channels.size, 0);
assert.equal(homeSelection("?g=deleted", {homeStart:"new"}, choices).chip, "all");
assert.equal(homeSelection("?chip=all", {homeStart:"recent"}, choices).chip, "all");
assert.equal(homeSelection("?g=all", {calm:true}, choices).chip, "recent");
assert.equal(homeSelection("", {homeStart:"discover"}, choices).chip, "discover");
const v = { authorId: "UC" + "a".repeat(22), author: "Zoo", title: "Test Video" };
const blocked = new Set([v.authorId]);
assert.deepEqual(parseIds("! header\n" + v.authorId + " ! channel\n" + v.authorId + "\nfoo"), [v.authorId]);
const blockWords = words(" TEST ,foo\ntest");
assert.deepEqual(blockWords, ["test", "foo"]);
for (const scope of ["home", "search", "subs", "related"]) {
  assert(!acceptsVideo(v, { blockWords }, scope, {}, blocked));
  assert(!acceptsVideo(v, { blockWords: ["zoo"] }, scope, {}, blocked));
}
assert(acceptsVideo(v, { blockWords }, "history", {}, blocked));
assert(!acceptsVideo(v, { aiSlop: true }, "related", {}, blocked));
assert(acceptsVideo(v, { aiSlop: true }, "home", { [v.authorId]: {} }, blocked));
const data = {};
const local = { get: (k,d) => data[k] ?? d, set: (k,v) => data[k] = v };
let requests = 0;
const originalFetch = globalThis.fetch;
try {
  globalThis.fetch = () => { requests++; throw Error("offline"); };
  await loadChannelLists({aiSlop:false},local,false);
  await loadChannelLists({aiSlop:true},local,true);
  assert.equal(requests, 0);
} finally { globalThis.fetch = originalFetch; }
const s = { speed: 1, dailyMinutes: 1 };
const today = tickViewing("day", null, 60, s);
assert(today.remind);
assert(!tickViewing("day", today.record, 60, s).remind);
assert.equal(tickViewing("next", today.record, 2, s).record.seconds, 2);
const prefs = sharedSettings({ ...s, blockWords, watchedHome:true, hideLogo:true, speedPerChannel:true, smart:true, watchedLists:"hide" });
for (const k of ["blockWords","watchedHome","hideLogo","speedPerChannel","smart","watchedLists"]) assert(!(k in prefs));
assert.deepEqual(preferenceRequest("a", { homeStart:"recent", speed:2 }, { speed:1 }), {
  account:"a", changes:{ speed:2 }, seed:{ homeStart:"recent" }
});
