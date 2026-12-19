import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";
import { test } from "node:test";
import { contributorId, sponsorReport } from "../web/y/sponsor-report.js";

const draft = { start: "1,125", end: "10.5", category: "intro" };
const video = "abcdefg-123";
const report = (change, duration = 10.5, id = video) => sponsorReport(id, duration, { ...draft, ...change }, { intro: true });

test("SponsorBlock reports use seconds and only the selected skip category", () => {
  const body = report({});
  assert.equal(body.userAgent, "BaldedduTV/dev");
  assert.equal(body.videoID, video);
  assert.equal(body.videoDuration, 10.5);
  assert.deepEqual(body.segments, [{ category: "intro", actionType: "skip", segment: [1.125, 10.5] }]);
  assert.ok(!("userID" in body));
});

test("reject missing, reversed, non-finite and out-of-range boundaries", () => {
  for (const start of ["", "-1", "10.5", "11", "NaN", "1:30", "1e2"]) assert.equal(report({ start }), null);
  for (const end of ["", "0", "11", "Infinity"]) assert.equal(report({ end }), null);
  for (const category of ["poi_highlight", "constructor"]) assert.equal(report({ category }), null);
  assert.equal(report({}, Infinity), null);
  assert.equal(report({}, 10.5, "invalid"), null);
});

test("local contributor identity persists for subsequent reports", () => {
  const data = new Map();
  const storage = { getItem: key => data.get(key), setItem: (key, value) => data.set(key, value) };
  const id = contributorId(storage);
  assert.match(id, /^[a-f0-9]{64}$/);
  assert.equal(contributorId(storage), id);
});

test("the packaged SponsorBlock client follows app.version, independent of the API and revision", {
  skip: process.platform === "win32" && !process.env.BTV_SH,
}, async t => {
  const root = mkdtempSync(join(tmpdir(), "btv-sponsor-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const cwd = join(root, "web", "y");
  cpSync(new URL("../web", import.meta.url), join(root, "web"), { recursive: true });
  cpSync(new URL("../deploy/homelab/assets.sh", import.meta.url), join(root, "assets.sh"));
  writeFileSync(join(root, "package.json"), '{"type":"module"}');
  const props = join(root, "gradle.properties");
  const source = readFileSync(new URL("../gradle.properties", import.meta.url), "utf8");
  const version = /^app\.version=([\d.]+)$/m.exec(source)[1];
  const build = revision => execFileSync(process.env.BTV_SH || "sh",
    ["../../assets.sh", "2.9.0", revision, "../../gradle.properties"], { cwd, stdio: "pipe" });
  writeFileSync(props, source);
  const revision = "abcd1234".repeat(5);
  build(revision);
  const packaged = await import(pathToFileURL(join(cwd, "th-" + revision.slice(0, 20), "sponsor-report.js")));
  const agent = mod => mod.sponsorReport(video, 10.5, draft, { intro: true }).userAgent;
  assert.equal(agent(packaged), "BaldedduTV/" + version);
  writeFileSync(props, "app.version=3.12.9\r\n");
  build("");
  assert.equal(agent(await import(pathToFileURL(join(cwd, "sponsor-report.js")))), "BaldedduTV/3.12.9");
  for (const invalid of ["", "app.version=1.2", "app.version=1.2.3\napp.version=4.5.6", 'app.version=1.2.3"']) {
    writeFileSync(props, invalid);
    assert.throws(() => build(""));
  }
});
