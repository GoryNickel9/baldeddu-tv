// node tests/test_settings_nav.mjs
import assert from "node:assert/strict";
import { setupSettingsNav, setupSubnav } from "../web/y/settings-nav.js";

const ids = ["look", "play", "dearrow"];
const cards = ids.map((sx) => ({ dataset: { sx } }));
const nav = {
  children: ids.map((go) => ({
    dataset: { go },
    classList: { toggle(name, value) { this[name] = value; } },
    setAttribute(name, value) { this[name] = value; },
    scrollIntoView() {},
    closest() { return this; },
  })),
};
const page = { querySelector: () => nav, querySelectorAll: () => cards };
const history = { state: { k: "route" }, replaceState(state) { this.state = state; } };
globalThis.window = { history, location: { hash: "" }, scrollTo() {} };

function assertOnly(id) {
  assert.deepEqual(cards.filter((card) => !card.hidden).map((card) => card.dataset.sx), [id]);
  for (const button of nav.children) {
    assert.equal(button.classList.on, button.dataset.go === id);
    assert.equal(button["aria-pressed"], String(button.dataset.go === id));
  }
}

setupSettingsNav(page);
assertOnly("look");
for (const target of nav.children) {
  nav.onclick({ target });
  assertOnly(target.dataset.go);
}
assert.deepEqual(history.state, { k: "route", settingsCategory: "dearrow" });
setupSettingsNav(page);
assertOnly("dearrow");
// A previously available category (e.g. Cast on a private server) can disappear.
history.state.settingsCategory = "cast";
setupSettingsNav(page);
assertOnly("look");
history.state = null;
window.location.hash = "#sx-play";
setupSettingsNav(page);
assertOnly("play");

const tabs = ["home", "content"].map((category,i) => ({
  closest: () => ({dataset:{sx:category}}),
  buttons: (i ? ["filters","time"] : ["look","sources","personal"]).map(part => ({
    dataset:{part}, getAttribute: () => part, setAttribute(name, value) { this[name]=value; },
  })),
  querySelectorAll() { return this.buttons; },
}));
const panels = {};
const groups = {querySelectorAll:()=>tabs, querySelector:id=>panels[id] ??= {}};
setupSubnav(groups);
tabs[0].buttons[2].onclick();
tabs[1].buttons[1].onclick();
setupSubnav(groups);
for (const group of tabs) {
  const active = group.buttons.filter(b => b["aria-pressed"] === "true");
  assert.deepEqual(active, [group.buttons.at(-1)]);
  assert.deepEqual(group.buttons.filter(b => !panels["#"+b.dataset.part].hidden), active);
}

const locked = tabs[0].buttons[2];
locked.disabled = true;
setupSubnav(groups);
assert.equal(tabs[0].buttons[0]["aria-pressed"], "true");
locked.onclick();
assert.equal(locked["aria-pressed"], "false");
assert.equal(panels["#personal"].hidden, true);
history.state = null;
window.location.hash = "#sx-dearrow-advanced";
setupSettingsNav(page);
assertOnly("dearrow");

// An admin link or saved state must not expose a panel absent for this account.
window.location.hash = "#sx-admin";
setupSettingsNav(page);
assertOnly("look");
history.state = { settingsCategory: "admin" };
setupSettingsNav(page);
assertOnly("look");
