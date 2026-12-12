import assert from "node:assert/strict";
import { mediaKind, mediaFlags, isRegularVideo, isShortVideo } from "../web/y/media-kind.js";
import { libAll, libMerge, libPost } from "../web/y/locallib.js";

const id = "xxxxxxxxxxx";
for (const v of [
  {short:true}, {isShort:true}, {isShorts:true}, {type:"shortVideo"}, {kind:"short"}, {kind:"shorts"},
  {url:"/shorts/" + id}, {titleUrl:"https://youtube.com/shorts/" + id + "?feature=share"},
  {title:"Un titolo #Shorts!"}, {title:"Titolo#YTShort"}, {title:"#YoutubeShorts"},
]) {
  assert.equal(isShortVideo(v), true);
  assert.equal(isRegularVideo(v), false);
  assert.deepEqual(mediaFlags(v), {short:true});
}
for (const v of [{music:true}, {isMusic:true}, {kind:"music"}, {titleUrl:"https://music.youtube.com/watch?v=" + id}]) {
  assert.equal(mediaKind(v), "music");
  assert.deepEqual(mediaFlags(v), {music:true});
}
for (const v of [
  {len:45}, {lengthSeconds:180}, {genre:"Music"}, {title:"#ShortStory"}, {url:"https://example.com/shorts/" + id},
  {short:false}, {isShorts:"false"}, {title:"Artist (Official Video)"}, {author:"Artist - Topic"},
]) {
  assert(isRegularVideo(v));
  assert.deepEqual(mediaFlags(v), {});
}

const storage = new Map();
globalThis.localStorage = {getItem: k => storage.get(k), setItem: (k,v) => storage.set(k,v)};
libPost("pos", {id, t:42, len:80, meta:{id, short:true}});
libPost("pos", {id, t:43, len:80, meta:{id, title:"Next save"}});
assert.equal(libAll().hist[0].short, true);
const other = "yyyyyyyyyyy";
libPost("pos", {id:other, t:47, len:120, meta:{id:other}});
libMerge({hist:[{id:other, music:true}]});
assert.equal(libAll().hist[0].music, true);
assert.equal(libAll().hist.length, 2);
