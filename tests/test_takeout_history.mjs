import assert from "node:assert/strict";
import { takeoutPayload } from "../web/y/takeout-history.js";

const a = "aaaaaaaaaaa", b = "bbbbbbbbbbb";
const url = (id) => "https://www.youtube.com/watch?v=" + id;
const cell = (href) => `<div class="content-cell body-1"><a href="${href}">Video</a></div>`;
const links = "# " + cell(url(b)) + "\n" + url(a);
assert.deepEqual(takeoutPayload(links, true), { text: links });
const text = cell(url(a)).repeat(20000) + cell("https://www.youtube.com/post/" + b) + cell(url(b));
const data = takeoutPayload(text, true);
assert.equal(data.takeoutIds, a + b);
assert.ok(!data.text.includes(b));
assert.equal(takeoutPayload(text, false).takeoutIds, undefined);
const json = JSON.stringify([...Array(20000).fill({ titleUrl: url(a) }), { titleUrl: url(b) }]);
const result = takeoutPayload(json, true);
assert.equal(result.takeoutIds, a + b);
assert.equal(JSON.parse(result.text).length, 20000);
assert.deepEqual(takeoutPayload("subscriptions", true), { text: "subscriptions" });
assert.equal(takeoutPayload(cell("https://example.org/watch?v=" + b), true).takeoutIds, undefined);
const track = "mmmmmmmmmmm", short = "sssssssssss";
const music = '<div class="header-cell"><strong>YouTube Music</strong></div>' + cell(url(track));
const shortCell = cell("https://www.youtube.com/shorts/" + short);
const mixed = takeoutPayload(music + shortCell + text, true);
assert.equal(mixed.takeoutIds, track + short + a + b);
assert(mixed.text.includes(short) && !mixed.text.includes(track));
assert.equal(mixed.text.split("content-cell").length - 1, 20000);
const allMusic = takeoutPayload(music + cell("https://music.youtube.com/watch?v=" + b), true);
assert.equal(allMusic.takeoutIds, track + b);
assert.equal(JSON.parse(allMusic.text)[0].titleUrl, "https://music.youtube.com/watch?v=" + track);
const mixedJson = takeoutPayload(JSON.stringify([
  {header:"YouTube Music", titleUrl:url(track)}, {titleUrl:url(b), products:["YouTube Music"]},
  {titleUrl:"https://www.youtube.com/shorts/" + short}, {titleUrl:"https://youtu.be/" + a},
]), true);
assert.equal(mixedJson.takeoutIds, track + b + short + a);
assert.equal(JSON.parse(mixedJson.text).length, 2);
console.log("Takeout Home ID import: ok");
