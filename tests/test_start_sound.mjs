import assert from "node:assert/strict";
import test from "node:test";

globalThis.window = { requestIdleCallback() {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.addEventListener = () => {};
globalThis.dispatchEvent = () => {};
globalThis.fetch = async () => Response.json({});
globalThis.document = { documentElement: { classList: { toggle() {} } } };
const { Player } = await import("../web/y/player.js");

const track = (id, audioCodec, bandwidth, extra = {}) => ({
  id, audioCodec, bandwidth, videoCodec: "vp9", width: 1920, height: 1080,
  frameRate: 30, language: "it", audioRoles: ["main"], ...extra,
});
const makePlayer = () => Object.assign(Object.create(Player.prototype), {
  badCodec: new Set(), smooth: new Map(), syncQualityLabel() {},
});

test("Shaka startup and manual quality selection prefer the same audio codecs", async () => {
  const config = {};
  class Shaka {
    attach() {}
    getConfiguration() {
      return { adaptationSetCriteriaFactory: () => ({
        configure(options) { this.options = options; },
      }) };
    }
    getNetworkingEngine() { return { registerRequestFilter() {}, registerResponseFilter() {} }; }
    configure(key, value) {
      if (typeof key === "string") config[key] = value;
      else Object.assign(config, key);
    }
    addEventListener() {}
  }
  globalThis.shaka = window.shaka = { Player: Shaka, polyfill: { installAll() {} }, net: {} };
  const p = makePlayer();
  await p.init();
  assert.equal(config.preferredAudioCodecs, undefined, "a global filter would discard AAC-only languages");
  const criteria = config.adaptationSetCriteriaFactory();
  criteria.configure({ language: "it", role: "description", preferredAudioCodecs: [] });
  assert.deepEqual(criteria.options, {
    language: "it", role: "description", preferredAudioCodecs: ["ec-3", "ac-3", "opus"],
  });
  const variants = [...criteria.options.preferredAudioCodecs, "mp4a.40.2"].map((codec, id) => track(id, codec, 5000 + id));
  p.sp.getVariantTracks = () => variants;
  while (variants.length) {
    assert.equal(p.pickHeight(1080).id, variants[0].id);
    variants.shift();
  }
});

test("video decoding and frame rate take priority, then bitrate for equal audio", () => {
  const p = makePlayer();
  const pick = (...tracks) => {
    p.sp = { getVariantTracks: () => tracks };
    return p.pickHeight(1080).id;
  };
  assert.equal(pick(track(1, "opus", 5000), track(2, "opus", 5200)), 2);
  assert.equal(pick(track(1, "mp4a.40.5", 5000), track(2, "mp4a.40.2", 5100)), 2);
  const aac = track(1, "mp4a.40.2", 5100, { videoCodec: "avc1" });
  const opus = track(2, "opus", 5000);
  assert.equal(pick(aac, opus), 2);
  assert.equal(pick({ ...aac, frameRate: 60 }, opus), 1);
  p.badCodec.add("vp9");
  assert.equal(pick(aac, opus), 1);
  p.badCodec.clear();
  p.smooth = new Map([[1, 4], [2, 1]]);
  assert.equal(pick(aac, opus), 1);
});

test("quality respects the active language and role, including portrait Shorts", () => {
  for (const mode of ["video", "shorts"]) {
    const p = makePlayer();
    p.mode = mode;
    const size = mode === "shorts" ? { width: 1080, height: 1920 } : {};
    const variants = [
      track(1, "mp4a.40.2", 5100, { ...size, active: true }),
      track(2, "ec-3", 5300, { ...size, language: "en" }),
      track(3, "ec-3", 5400, { ...size, audioRoles: ["description"] }),
      track(4, "opus", 5000, { ...size, language: "en", audioRoles: ["description"] }),
      track(5, "mp4a.40.2", 5500, { ...size, language: "en", audioRoles: ["description"] }),
    ];
    let selected;
    p.sp = { getVariantTracks: () => variants, selectVariantTrack: (...args) => { selected = args; } };
    assert.equal(p.pickHeight(1080).id, 1);
    p.pickAudio("en|description");
    assert.deepEqual(selected, [variants[3], true, mode === "shorts" ? 0 : 4]);
    assert.equal(p.audioPref(), mode === "shorts" ? "shortsAudioLang" : "audioLang");
  }
});
