// node --test tests/test_personal.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { observeHome, trackHints } from "../web/y/personal.js";

test("Keep the original track first and discard description or stale tracks", () => {
  const player = {
    info: { videoId: "aaaaaaaaaaa" },
    audioOpts: () => [
      { lang: "it", orig: false, url: "unused" },
      { lang: "de", orig: false, desc: true },
      { lang: "fr", orig: true },
    ],
  };
  assert.deepEqual(trackHints(player, "aaaaaaaaaaa"), [
    { lang: "fr", orig: true },
    { lang: "it", orig: false },
  ]);
  assert.deepEqual(trackHints(player, "bbbbbbbbbbb"), []);
  assert.deepEqual(trackHints({ info: player.info }, "aaaaaaaaaaa"), []);
});

test("Skip observers and network calls in incognito, for Shorts or when impressions are off", () => {
  const recReason = {kind: "long", track: true};
  observeHome(null, [{music:true, recReason}, {short:true, recReason}], {
    incognito: {on:false}, cleanup: [], lib: () => assert.fail("unexpected request"),
  });
  for (const [on, kind, track] of [[true, "long", true], [false, "short", true], [false, "long", false]]) {
    const cleanup = [];
    // No browser globals here. An attempt to start an observer would fail the test.
    observeHome(null, [{ id: "aaaaaaaaaaa", recReason: { kind, track } }], {
      incognito: { on }, cleanup, lib: () => assert.fail("unexpected request"),
    });
    assert.equal(cleanup.length, 0);
  }
});
