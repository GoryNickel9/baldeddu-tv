// node tests/test_shell_language.mjs
// index.html's first inline script: the page states the chosen language before y/i18n.js runs, and a
// page in a language the device asked for is not offered for translation from the Korean shell.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const html = readFileSync(new URL("../web/index.html", import.meta.url), "utf8");
const src = html.match(/<script>(\/\* this page is written in Korean[\s\S]*?)<\/script>/)[1];

function run(languages, saved) {
  const meta = [], classes = [], attrs = {}, timers = [];
  const root = { lang: "ko", setAttribute: (k, v) => { attrs[k] = v; }, classList: { add: (c) => classes.push(c), remove() { } } };
  const env = {
    navigator: { languages },
    localStorage: { getItem: () => (saved ? JSON.stringify({ lang: saved }) : null) },
    document: { documentElement: root, head: { appendChild: (e) => meta.push(e) }, createElement: () => ({}) },
    setTimeout: (f, ms) => timers.push(ms),
  };
  new Function(...Object.keys(env), src)(...Object.values(env));
  return { lang: root.lang, translate: attrs.translate, meta, hidden: classes.includes("i18n-wait"), timers };
}

let r = run(["en-US", "en"]);
assert.equal(r.lang, "en");
assert.equal(r.translate, "no");
assert.deepEqual(r.meta, [{ name: "google", content: "notranslate" }]);
assert.ok(r.hidden);

r = run(["nl-NL"]); // no Dutch interface: English, and the browser may still offer to translate it
assert.equal(r.lang, "en");
assert.equal(r.translate, undefined);
assert.equal(r.meta.length, 0);

r = run(["ko-KR"]); // the shell is already Korean: nothing changes
assert.equal(r.lang, "ko");
assert.equal(r.translate, undefined);
assert.ok(!r.hidden);

r = run(["en-US"], "pl"); // a language picked in Settings wins
assert.equal(r.lang, "pl");
assert.equal(r.translate, "no");
assert.deepEqual(r.meta.filter(e => e.rel === "modulepreload").map(e => e.href), ["/y/lang/pl.js"]);
const modules = [...html.matchAll(/rel="modulepreload" href="([^"]+)"/g)].map(m => m[1]);
assert.equal(modules.length, new Set(modules).size);
for (const path of ["/y/main.js?v=__V__", "/y/i18n.js", "/y/lang/en.js", "/y/buffer.js"]) {
  assert.ok(modules.includes(path), path);
}
for (const path of modules) {
  assert.ok(readFileSync(new URL("../web" + path, import.meta.url)).length, path);
}

// a slow load is not shown in Korean after a few seconds: only a load that never finishes is
assert.deepEqual(run(["en-US"]).timers, [10000]);

// The fork has the same name before and after the locale loads.
assert.match(html, /<title>Baldeddu TV<\/title>/);
assert.equal((html.match(/class="logo-ic"/g) || []).length, 2);
const manifest = JSON.parse(readFileSync(new URL("../web/y/manifest.webmanifest", import.meta.url), "utf8"));
assert.equal(manifest.name, "Baldeddu TV");
assert.equal(manifest.short_name, manifest.name);
for (const name of ["auth", "activate", "admin", "server"]) {
  const page = readFileSync(new URL("../web/y/" + name + ".html", import.meta.url), "utf8");
  assert.match(page, /<title>Baldeddu TV/);
  assert.match(page, /\/y\/icon\.svg/);
}
const translate = readFileSync(new URL("../web/y/i18n.js", import.meta.url), "utf8")
  .match(/export function \$t\(ko, \.\.\.args\) \{([\s\S]*?)\n\}/)[1];
const t = new Function("LANG", "dict", "en", "ko", "...args", translate);
assert.equal(t("ko", {}, {}, "튜브하우스"), manifest.name);
assert.equal(t("en", {}, {}, "{0}", "TubeHaus"), "TubeHaus");
for (const f of readdirSync(new URL("../web/y/lang/", import.meta.url))) {
  const { default: dict } = await import(new URL("../web/y/lang/" + f, import.meta.url));
  assert.equal(t(f, dict, {}, "튜브하우스"), manifest.name, f);
}

// a failed load shows the page at once instead of leaving it hidden
const boot = html.match(/<script type="module">(import\("\/y\/i18n\.js"\)[\s\S]*?)<\/script>/)[1];
assert.match(boot, /\.catch\([^)]*\)\s*=>\s*\{[^}]*classList\.remove\("i18n-wait"\)/);

console.log("shell language: ok");
