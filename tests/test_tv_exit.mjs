import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

// Exercise the actual exit handler without starting the browser player.
const source = readFileSync(new URL("../web/y/tv.js", import.meta.url), "utf8");
const exit = source.match(/function tvExit\(\) \{[\s\S]*?\n\}/)[0];
function simulate(platform, hidden = false, length = 3) {
  const events = [];
  runInNewContext(exit + "\ntvExit()", {
    window: { ...platform, close: () => events.push("close") },
    history: { length, go: delta => events.push(delta) },
    document: { hidden },
    setTimeout: fn => fn(),
  });
  return events;
}

test("Back calls Tizen exit once and stops", () => {
  let exits = 0;
  const application = { getCurrentApplication: () => ({ exit: () => exits++ }) };
  assert.deepEqual(simulate({ tizen: { application } }), []);
  assert.equal(exits, 1);
});

test("Back reaches the LG exit path without a working Tizen API", () => {
  assert.deepEqual(simulate({ webOSSystem: {} }), ["close"]);
  assert.deepEqual(simulate({ PalmSystem: {}, tizen: {} }), ["close"]);
  const application = { getCurrentApplication() { throw Error("unavailable"); } };
  assert.deepEqual(simulate({ tizen: { application }, webOSSystem: {} }), ["close"]);
});

test("only a visible browser with previous history navigates after close", () => {
  assert.deepEqual(simulate({}), ["close", -2]);
  assert.deepEqual(simulate({}, true), ["close"]);
  assert.deepEqual(simulate({}, false, 1), ["close"]);
});
