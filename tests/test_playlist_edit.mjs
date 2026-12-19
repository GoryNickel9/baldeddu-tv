import assert from "node:assert/strict";
import { playingIndex, updateSavedList, savedListKey, playlistSync } from "../web/y/playlist-edit.js";
import { recentSubscriptions } from "../web/y/content-options.js";
import { libQuery } from "../web/y/locallib.js";

const removeSavedRow = (state, list, id) => savedListKey(state.pl) === list &&
  updateSavedList(state.pl, { video: {id}, on: false }, state);

for (const [id, key] of [["WL", "wl"], ["LL", "likes"], ["HPabc", "HPabc"]]) {
  const state = { pl: {id, mine: true, videos: ["a", "b", "c", "d"].map(id => ({id}))}, id: "b", plIndex: 1 };
  assert.equal(savedListKey(state.pl), key);
  assert.equal(removeSavedRow(state, "HPother", "a"), false);
  assert.equal(removeSavedRow(state, key, "a"), true);
  assert.equal(playingIndex(state), 0);
  assert.equal(removeSavedRow(state, key, "d"), true);
  assert.equal(removeSavedRow(state, key, "b"), true);
  assert.equal(playingIndex(state), -1);
  assert.equal(state.pl.videos[state.plIndex].id, "c");
  assert.equal(removeSavedRow(state, key, "b"), false);
  assert.equal(removeSavedRow(state, key, "c"), true);
  assert.equal(state.pl.videos.length, 0);
}
for (const pl of [null, {id:"PLexternal"}, {id:"HPabc"}, {id:"QUEUE",mine:true}, {id:"RDmix",mine:true}]) {
  assert.equal(savedListKey(pl), null);
}
const last = {pl:{id:"WL",mine:true,videos:[{id:"a"},{id:"b"}]},id:"b",plIndex:1};
removeSavedRow(last,"wl","b");
assert.equal(playingIndex(last), -1);
assert.equal(last.plIndex, last.pl.videos.length);
assert.equal(last.pl.videos[last.plIndex - 1].id, "a");

const videos = (...ids) => ids.map(id => ({id}));
for (const id of ["WL", "LL", "HPabc"]) {
  const pl = {id, mine:true, videos:videos("a", "b", "c")};
  const state = {pl, id:"b", plIndex:1};
  const add = {video:{id:"d"}, on:true};
  assert.equal(updateSavedList(pl, add, state), true);
  assert.equal(updateSavedList(pl, add, state), false);
  assert.deepEqual(pl.videos, id === "HPabc" ? videos("a", "b", "c", "d") : videos("d", "a", "b", "c"));
  assert.equal(pl.videos[playingIndex(state)].id, "b");
  assert.equal(updateSavedList(pl, {videos:videos("c", "b", "a")}, state), true);
  assert.equal(playingIndex(state), 1);
  updateSavedList(pl, {videos:videos("d", "c", "a")}, state);
  assert.equal(playingIndex(state), -1);
  assert.equal(pl.videos[state.plIndex].id, "a");
  updateSavedList(pl, {videos:videos("d", "c", "b", "a")}, state);
  assert.equal(playingIndex(state), 2);
}

// Two views of one list share reads, including the initial load. A write during
// a read invalidates its result even if the request eventually succeeds.
let respond;
const revisions = [], history = [], mini = [];
const sync = playlistSync((key, revision) => new Promise(resolve => {
  revisions.push([key, revision]);
  respond = resolve;
}), (_, data) => data.items);
const stop = sync.observe("wl", change => history.push(change));
const stopMini = sync.observe("wl", change => mini.push(change));
assert.deepEqual(revisions, [["wl", "0"]]);
sync.edit("likes", "other");
sync.edit("wl", "saved");
respond({revision:"old", items:videos("a")});
await Promise.resolve();
assert.deepEqual(history, ["saved"]);
let pending = sync.refresh();
respond({revision:"new", items:videos("b", "a")});
await pending;
assert.deepEqual(history, ["saved", videos("b", "a")]);
assert.deepEqual(mini, history);
stop();
pending = sync.refresh();
assert.deepEqual(revisions.at(-1), ["wl", "new"]);
respond({revision:"new", unchanged:true});
await pending;
assert.deepEqual(mini, history);
pending = sync.refresh();
stopMini();
respond({revision:"late", items:[]});
await pending;
await sync.refresh();
assert.deepEqual(mini, history);
assert.equal(revisions.length, 4);

const subs = { a:{name:"Alpha"}, b:{name:"Beta"}, z:{name:"Zulu"}, x:{name:"X"} };
const feed = [{authorId:"z", published:12}, {authorId:"b", published:11},
  {authorId:"z", published:2}, {authorId:"other", published:20}];
assert.deepEqual(recentSubscriptions(subs, feed, "it").map(([k]) => k), ["z","b","a","x"]);

// Guests read the browser's own current library instead of polling an account.
globalThis.localStorage = { getItem: () => JSON.stringify({ wl:videos("a"), likes:videos("b") }) };
assert.deepEqual(libQuery("pl", new URLSearchParams("id=wl&revision=0")).items, videos("a"));
assert.deepEqual(libQuery("pl", new URLSearchParams("id=likes&revision=0")).items, videos("b"));
assert.throws(() => libQuery("pl", new URLSearchParams("id=hist")), /Playlist not found/);
