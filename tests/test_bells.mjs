import assert from "node:assert/strict";
import { bellItems } from "../web/y/bells.js";
import { sharedSettings, mergePreferences, preferenceRequest } from "../web/y/preferences.js";

const history = [{ id: "1", title: "Poker poker" }, { id: "2", title: "Poker news" }];
const rules = { a: "none", b: "auto:|", c: "auto:deck, chips|live" };
const items = ["a", "b", "c", "d"].map(authorId => ({ authorId, title: "Poker Deck" }));
assert.deepEqual(bellItems(items, rules, history), items.slice(1));
assert.deepEqual(bellItems(items, rules, history.slice(0, 1)), items.slice(2));
assert.deepEqual(bellItems([{ authorId: "c", title: "LIVE chips" }, { short: true }], rules, []), []);
const s = { bellRules: rules };
const sent = sharedSettings(s);
s.bellRules = { ...rules, a: "all" };
const { baseline } = mergePreferences(s, sent, { bellRules: { ...rules, b: "none" } });
assert.equal(s.bellRules.b, "none");
assert.equal(s.bellRules.a, "all");
assert.deepEqual(preferenceRequest("alice", sharedSettings(s), baseline).changes.bellRules, { a: "all" });
