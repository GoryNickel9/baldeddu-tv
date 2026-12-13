import assert from "node:assert/strict";
import { subscriptionView, acceptsVideo, homeView, homeSelection, words, parseIds, startViewingClock, loadChannelLists } from "../web/y/content-options.js";
import { sponsorMode, sponsorChange } from "../web/y/sponsor-options.js";
import { sharedSettings, preferenceRequest } from "../web/y/preferences.js";

{
  const groups = [{ name: "Team", channels: ["A", "B"] }, { name: "Other", channels: ["B", "C"] }];
  const group = subscriptionView(groups, "\0", {subsHideAll: true}, { A: {}, B: {}, D: {} });
  assert.deepEqual(group.group.channels, ["D"]);
  assert.equal(group.groupsOnly, true);
  assert.equal(subscriptionView([], "\0", {}).group, null);

  let prefs = { sponsorCats: ["intro"] };
  assert.equal(sponsorMode(prefs, "intro"), "auto");
  assert.equal(sponsorMode(prefs, "preview"), "ask");
  for (const mode of ["off", "auto", "ask"]) {
    prefs = sharedSettings(sponsorChange(prefs, "preview", mode));
    assert.equal(sponsorMode(prefs, "preview"), mode);
    assert.equal(sponsorMode(prefs, "intro"), "auto");
  }
  assert.equal(sponsorMode(sponsorChange(prefs, "poi_highlight", "off"), "poi_highlight"), "off");
}

for (const short of [{short:true}, {isShort:true}, {url:"/shorts/abcdefghijk"}, {title:"Clip #Shorts"}]) {
  assert.equal(acceptsVideo(short, {}, "subs", {}, new Set()), false);
  assert.equal(acceptsVideo(short, {}, "home", {}, new Set()), true);
}
assert.equal(acceptsVideo({lengthSeconds:45}, {}, "subs", {}, new Set()), true);

{
  const groups = [{name: "A"}, {name: "B"}];
  assert.deepEqual(subscriptionView([], "", {subsHideAll:true}), {group:null, groupsOnly:false});
  assert.equal(subscriptionView(groups, "removed", {subsHideAll:true}).group, groups[0]);
  assert.equal(subscriptionView(groups, "B", {subsHideAll:true}).group, groups[1]);
  assert.equal(subscriptionView(groups, "", {}).group, null);
  const shared = sharedSettings({homeOff:true, subsHideAll:true, bellOff:true, subsFeedOff:true});
  assert.equal(shared.homeOff, true);
  assert.equal(shared.subsHideAll, true);
  assert.equal(shared.bellOff, undefined);
  assert.equal(shared.subsFeedOff, undefined);
}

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
const realInterval = globalThis.setInterval, realNow = Date.now;
try {
  let now = 10000, tick, today = null;
  const notices = [], privacy = { on: false };
  Date.now = () => now;
  globalThis.setInterval = fn => { tick = fn; };
  const start = user => startViewingClock({ video: { readyState: 4 } }, s, local, privacy, user,
    () => today, daily => notices.push(daily));
  const advance = steps => { for (let i=0; i<steps; i++) { now += 5000; tick(); } };
  start("");
  assert.equal(tick, undefined, "no timer for a guest");
  start("alice");
  s.breakMinutes = 1;
  advance(13);
  assert.deepEqual(notices, [false], "a continuous break works without account statistics");
  assert.deepEqual(data, {});
  s.breakMinutes = 0;
  today = {day:"2026-03-01",seconds:59};
  advance(13);
  assert.deepEqual(notices, [false], "no local seconds are added to the account total");
  today.seconds = 60;
  advance(2);
  assert.deepEqual(notices, [false, true]);
  assert.deepEqual(data, {"dailyNotice.alice":"2026-03-01"});
  start("alice");
  advance(2);
  assert.equal(notices.length, 2, "one reminder per account day even after reload");
  start("bob");
  advance(2);
  assert.equal(notices.length, 3);
  privacy.on = true;
  today.day = "2026-03-02";
  advance(2);
  assert.equal(notices.length, 3);
  privacy.on = false;
  advance(2);
  assert.equal(notices.length, 4);
} finally {
  globalThis.setInterval = realInterval;
  Date.now = realNow;
}
const prefs = sharedSettings({ ...s, blockWords, watchedHome:true, hideLogo:true, speedPerChannel:true, smart:true, watchedLists:"hide" });
for (const k of ["blockWords","watchedHome","hideLogo","speedPerChannel","smart","watchedLists"]) assert(!(k in prefs));
assert.deepEqual(preferenceRequest("a", { homeStart:"recent", speed:2 }, { speed:1 }), {
  account:"a", changes:{ speed:2 }, seed:{ homeStart:"recent" }
});
