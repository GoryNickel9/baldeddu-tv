import assert from "node:assert/strict";
import { playingIndex, removeSavedRow, savedListKey } from "../web/y/playlist-edit.js";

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
