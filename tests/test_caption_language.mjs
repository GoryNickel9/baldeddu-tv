import assert from "node:assert/strict";
import test from "node:test";

const storage = new Map([["yt.settings", JSON.stringify({ capLang: "au", volume: 0.6 })]]);
globalThis.localStorage = {
  getItem: key => storage.get(key) ?? null,
  setItem: (key, value) => storage.set(key, value),
  removeItem: key => storage.delete(key),
};
globalThis.window = { requestIdleCallback() {} };
globalThis.matchMedia = () => ({ matches: false });
globalThis.addEventListener = globalThis.dispatchEvent = () => {};
globalThis.fetch = async () => Response.json({});
globalThis.document = { documentElement: { classList: { toggle() {} } } };
const { Player } = await import("../web/y/player.js");
const { settings } = await import("../web/y/util.js");
const { LANG } = await import("../web/y/i18n.js");

test("repair the old live transcript preference without losing device settings", () => {
  assert.equal(settings.capLang, LANG);
  const saved = JSON.parse(storage.get("yt.settings"));
  assert.equal(saved.capLang, LANG);
  assert.equal(saved.volume, 0.6);
});

test("live and generated transcripts preserve the preferred subtitle language", () => {
  const p = Object.assign(Object.create(Player.prototype), {
    captionList: () => [{ lang: "auto", liveCc: true }, { lang: "en", poll: true }, { lang: "fil-PH" }],
    setCaption(c) { this.selected = c; },
    closeMenu() {},
  });
  settings.capLang = "it";
  p.menuAct("cc", "0");
  assert.equal(p.selected.liveCc, true);
  assert.equal(settings.capLang, "it");
  p.menuAct("cc", "1");
  assert.equal(settings.capLang, "it");
  p.menuAct("cc", "2");
  assert.equal(settings.capLang, "fil");
  p.menuAct("cc", "");
  assert.equal(settings.captions, false);
  assert.equal(settings.capLang, "fil");
});
