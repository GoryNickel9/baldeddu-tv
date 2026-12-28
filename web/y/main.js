// Entry point: header (search, notifications, account), side menu, routes, global shortcuts
import { bellItems } from "./bells.js";
import { retryThumbnail } from "./thumbnail-retry.js";
import { ACCOUNT, $, $$, esc, icon, api, lib, settings, local, toast, thumb, normVideo, ago, modeReady, siteName, pickName, LINKS, LOGO, SERVER_VERSION, releaseUrl, GUEST, toGate, incognito } from "./util.js";
import { subscriptionMenu, dialog, inList, savedLists, setList } from "./core.js";
import { initAccountStats, statsToday, trackMedia } from "./stats-events.js";
import { startViewingClock } from "./content-options.js";
import { player, routes, state, loadLib, navigate, render, renderGuideSubs, popup, mi, keysDialog, initCardHover, markRestore, saveScroll, known, videoMenu, pageCleanup } from "./core.js";
import * as P from "./pages.js";
import { watch, shorts, initMini, dockMini, stopPlayer, watchState } from "./watch.js";
import { mediaKind, isShortVideo } from "./media-kind.js";
import { initTV } from "./tv.js";
import { initDeArrow, thumbSlot } from "./dearrow.js";
import { initAvatars } from "./avatars.js";
import { startReceiver, deviceName } from "./cast.js";
import { $t, LANG, LANGS, LOCALE, REGION, FIRST_VISIT, translateDom, langLabel } from "./i18n.js";

// static text of index.html in the interface language
translateDom(document.body);
const regionBadge = document.getElementById("region");
if (regionBadge) regionBadge.textContent = REGION;
document.title = $t("튜브하우스");
// the instance's own name and menu links (HT_NAME, HT_LINKS), once the server has said them
modeReady.then(() => {
  if (document.title === $t("튜브하우스")) document.title = siteName();
  for (const a of document.querySelectorAll(".logo[aria-label]")) a.setAttribute("aria-label", siteName());
  // the header logo shows the instance's name too (HT_NAME, or the name set in Server settings)
  for (const s of document.querySelectorAll(".logo > span")) s.textContent = siteName();
  // and its own picture (HT_LOGO) in place of the house
  if (LOGO) for (const ic of document.querySelectorAll(".logo > .logo-ic")) {
    const img = document.createElement("img");
    img.className = "logo-ic logo-own";
    img.alt = "";
    img.src = LOGO;
    ic.replaceWith(img);
  }
  // and as the tab's icon (the home-screen icon stays: iOS wants a square PNG there)
  if (LOGO) for (const l of document.querySelectorAll('link[rel="icon"]')) {
    l.removeAttribute("type");   // the picture may be a PNG or anything else, not the house's SVG
    l.href = LOGO;
  }
  if (SERVER_VERSION && !document.querySelector("#guide .g-ver")) {
    const v = document.createElement("a");
    v.className = "g-ver";
    v.href = releaseUrl(SERVER_VERSION);
    v.target = "_blank";
    v.rel = "noopener";
    v.textContent = "Baldeddu TV v" + SERVER_VERSION;
    document.getElementById("guide")?.append(v);
  }
  if (!LINKS.length) return;
  const sec = document.createElement("div");
  sec.className = "g-sec g-links";
  sec.innerHTML = LINKS.map((l) => `<a href="${esc(l.url)}" class="gi"${/\.apk$/i.test(l.url) ? " download" : ""}>${icon(/\.apk$/i.test(l.url) ? "download" : "open", "duo")}<span>${esc(pickName(l.name))}</span></a>`).join("");
  const set = document.querySelector('#guide [data-r="settings"]')?.closest(".g-sec");
  if (set) set.before(sec);
});

// ---------------------------------------------------------------- routes (same URLs as YouTube)
routes.push(
  [/^\/$/, P.home, { name: "home" }],
  [/^\/watch$/, watch, { name: "watch" }],
  [/^\/shorts\/([\w-]{11})$/, (page, m, alive) => {
    if (!settings.calm && !settings.hideShorts) return shorts(page, m, alive);
    known.set(m[1], { ...known.get(m[1]), id: m[1], short: true });
    return navigate(`/watch?v=${m[1]}`, { replace: true });
  }, { name: "shorts" }],
  [/^\/shorts\/?$/, async (page, m, alive) => {
    if (settings.calm || settings.hideShorts) return navigate("/", { replace: true });
    // Shorts tab: recommendations learned on this server -> Shorts from the subscription feed -> popular Shorts
    await state.libReady;
    const filter = P.unseenFilter("related");
    const unseen = async items => (await filter(items.map(normVideo)))
      .filter(v => !state.blockedCh[v.authorId]).map(v => v.id);
    sessionStorage.removeItem("yt.shortsCh");
    let id = null;
    try {
      const r = await lib(`shorts/next?n=10&region=${REGION}`, { quiet: true });
      const s = await unseen(r.items);
      if (!alive()) return;
      if (s.length) { sessionStorage.setItem("yt.shortsCtx", JSON.stringify(s)); id = s[0]; }
    } catch { }
    if (!id) try {
      const f = await lib("feed", { ttl: 120000 });
      const s = await unseen(f.items.filter(isShortVideo));
      if (!alive()) return;
      if (s.length) { sessionStorage.setItem("yt.shortsCtx", JSON.stringify(s)); id = s[0]; }
    } catch { }
    if (!id) {
      const r = await api(`/api/v1/search?q=%23shorts&type=video&duration=short&region=${REGION}&sort=views&date=week`, { ttl: 600000 });
      const s = await unseen(r.filter(x => x.videoId && isShortVideo(x)));
      if (!alive()) return;
      sessionStorage.setItem("yt.shortsCtx", JSON.stringify(s));
      id = s[0];
    }
    if (id) navigate(`/shorts/${id}`, { replace: true });
    else page.innerHTML = `<div class="empty"><p>${$t("Shorts 를 찾지 못했어요")}</p></div>`;
  }, { name: "shorts" }],
  [/^\/results$/, P.search, { name: "search" }],
  [/^\/(channel\/UC[\w-]{22}|@[^/]+|c\/[^/]+|user\/[^/]+)(\/(videos|shorts|streams|playlists|community|search|featured))?\/?$/, P.channel, { name: "channel" }],
  [/^\/playlist$/, P.playlist, { name: "playlist" }],
  [/^\/feed\/subscriptions$/, P.subscriptions, { name: "subs" }],
  [/^\/feed\/history$/, P.history, { name: "history" }],
  [/^\/feed\/(you|library)$/, P.you, { name: "you" }],
  [/^\/feed\/playlists$/, P.playlists, { name: "playlists" }],
  [/^\/feed\/saved$/, P.saved, { name: "saved" }],
  [/^\/feed\/channels$/, P.channelsMgr, { name: "channels" }],
  [/^\/feed\/trending$/, P.trending, { name: "trending" }],
  [/^\/hashtag\/([^/]+)$/, P.hashtag, { name: "search" }],
  [/^\/settings$/, P.settingsPage, { name: "settings" }],
);

// ---------------------------------------------------------------- theme
function applyTheme() {
  const glass = settings.theme === "spatial";
  const light = settings.theme === "light";
  document.documentElement.classList.toggle("spatial", glass);
  document.documentElement.dataset.theme = light ? "light" : "dark";
  document.documentElement.dataset.look = "2";
  player.ambientTo($("#ambient"));
  $('meta[name="theme-color"]').content = light ? "#f7f8fc" : "#0b0d16";
}
applyTheme();
addEventListener("settings", (e) => { if (e.detail === "theme") applyTheme(); });

// ---------------------------------------------------------------- link interception (no page reloads)
document.addEventListener("click", (e) => {
  const menu = e.target.closest("[data-menu]");
  if (menu) {
    e.preventDefault();
    e.stopPropagation();
    const ctx = menu.closest("[data-ctx]")?.dataset || {};
    const v = known.get(menu.dataset.menu);
    if (v) videoMenu(menu, v, { home: ctx.ctx === "home", hist: ctx.ctx === "hist", pl: ctx.pl || null });
    return;
  }
  const sb = e.target.closest("[data-subbtn]");
  if (sb) {
    e.preventDefault();
    import("./core.js").then(({ setSub, isSub }) => {
      const cid = sb.dataset.subbtn;
      if (isSub(cid)) {
        subscriptionMenu(sb);
      } else setSub(cid, sb.dataset.name, sb.dataset.thumb, true);
    });
    return;
  }
  const a = e.target.closest("a[href]");
  if (!a || a.target === "_blank" || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0 || a.hasAttribute("download")) return;
  const u = new URL(a.href, location.href);
  if (u.origin !== location.origin) return;
  if (!routes.some(([re]) => re.test(u.pathname))) return;   // leave Invidious' own pages (/login etc.) alone
  e.preventDefault();
  if (u.pathname + u.search === location.pathname + location.search && state.route !== "watch") {
    scrollTo({ top: 0, behavior: "smooth" });
    if (a.classList.contains("logo") && state.route === "home") P.refreshHome();   // the logo on Home loads it again
    return;
  }
  navigate(u.pathname + u.search + u.hash);
});
addEventListener("popstate", () => { markRestore(); render(); });
history.scrollRestoration = "manual";
addEventListener("beforeunload", saveScroll);

// A new background tab may stay hidden longer than the metadata deadline
// or the lifetime of a stream URL. Keep an existing playlist running.
routes.forEach((r) => {
  const name = r[2]?.name;
  if (name !== "watch" && name !== "shorts") return;
  const fn = r[1];
  r[1] = async (page, m, alive) => {
    if (document.hidden && !player.info) {
      await new Promise(resolve => {
        const done = () => {
          document.removeEventListener("visibilitychange", changed);
          resolve();
        };
        const changed = () => { if (!document.hidden) done(); };
        document.addEventListener("visibilitychange", changed);
        pageCleanup.push(done);
      });
      if (!alive()) return;
    }
    if (name === "watch") pageCleanup.push(() => dockMini());
    return fn(page, m, alive);
  };
});

// ---------------------------------------------------------------- header: search
const q = $("#q"), sugg = $("#sugg"), form = $("#sform");
let sTimer, sIdx = -1, sItems = [];
function showSugg(items, hist = false) {
  sItems = items;
  sIdx = -1;
  if (!items.length) { sugg.hidden = true; return; }
  sugg.innerHTML = items.map((s, i) => `<div class="sg" data-i="${i}">${icon(hist ? "history" : "search")}<span dir="auto">${esc(s)}</span>${hist ? `<button class="sg-x" data-x="${esc(s)}">${$t("삭제")}</button>` : ""}</div>`).join("");
  sugg.hidden = false;
}
q.addEventListener("input", () => {
  clearTimeout(sTimer);
  const v = q.value.trim();
  $(".sclear").hidden = !q.value;
  if (!v) return showSugg(local.get("sh", []).slice(0, 12), true);
  sTimer = setTimeout(async () => {
    try {
      const r = await api(`/api/v1/search/suggestions?q=${encodeURIComponent(v)}&region=${REGION}`, { ttl: 300000 });
      // a late answer must not reopen the list after Enter or after leaving the box
      if (q.value.trim() === v && document.activeElement === q) showSugg(r.suggestions || []);
    } catch { }
  }, 120);
});
q.addEventListener("focus", () => { document.body.classList.add("searching"); if (!q.value.trim()) showSugg(local.get("sh", []).slice(0, 12), true); else q.dispatchEvent(new Event("input")); });
q.addEventListener("blur", () => setTimeout(() => { sugg.hidden = true; document.body.classList.remove("searching"); }, 150));
q.addEventListener("keydown", (e) => {
  if (sugg.hidden || !sItems.length) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    sIdx = (sIdx + (e.key === "ArrowDown" ? 1 : -1) + sItems.length + 1) % (sItems.length + 1) - (0);
    if (sIdx >= sItems.length) sIdx = -1;
    $$(".sg", sugg).forEach((x, i) => x.classList.toggle("on", i === sIdx));
    if (sIdx >= 0) q.value = sItems[sIdx];
  }
  if (e.key === "Escape") { sugg.hidden = true; q.blur(); }
});
sugg.addEventListener("mousedown", (e) => {
  e.preventDefault();
  const x = e.target.closest("[data-x]");
  if (x) { local.set("sh", local.get("sh", []).filter((s) => s !== x.dataset.x)); showSugg(local.get("sh", []).slice(0, 12), true); return; }
  const it = e.target.closest(".sg");
  if (!it) return;
  q.value = sItems[+it.dataset.i];
  doSearch();
});
form.addEventListener("submit", (e) => { e.preventDefault(); doSearch(); });
$(".sclear").onclick = () => { q.value = ""; q.focus(); $(".sclear").hidden = true; };
function doSearch() {
  const v = q.value.trim();
  if (!v) return;
  clearTimeout(sTimer);
  sugg.hidden = true;
  q.blur();
  document.body.classList.remove("msearch");
  // pasting a YouTube link opens that video directly
  const m = v.match(/(?:youtu\.be\/|v=|shorts\/|live\/)([\w-]{11})/);
  if (m) return navigate(`/watch?v=${m[1]}`);
  const pl = v.match(/[?&]list=([\w-]+)/);
  if (pl) return navigate(`/playlist?list=${pl[1]}`);
  navigate(`/results?search_query=${encodeURIComponent(v)}`);
}
// voice search (Chrome / Edge / Safari)
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SR) $("#voice").hidden = true;
$("#voice").onclick = () => {
  const r = new SR();
  r.lang = LOCALE.split("-u-")[0];   // without the Arabic -u-ca-…-nu-latn: speech recognition wants a plain tag
  r.interimResults = true;
  const { box, close } = (() => { const m = $("#modal"); m.innerHTML = `<div class="dlg voice"><div class="v-text">${$t("듣고 있어요...")}</div><div class="v-mic">${icon("mic")}</div></div>`; m.className = "show"; m.onclick = () => { r.abort(); m.className = ""; }; return { box: m.firstElementChild, close: () => (m.className = "") }; })();
  r.onresult = (e) => {
    const t = [...e.results].map((x) => x[0].transcript).join("");
    box.querySelector(".v-text").textContent = t;
    if (e.results[e.results.length - 1].isFinal) { close(); q.value = t; doSearch(); }
  };
  r.onerror = () => { box.querySelector(".v-text").textContent = $t("다시 말씀해 주세요"); setTimeout(close, 1200); };
  r.onend = () => setTimeout(close, 800);
  r.start();
};
$("#msearch").onclick = () => { document.body.classList.add("msearch"); q.focus(); };
$("#mback").onclick = () => { document.body.classList.remove("msearch"); q.blur(); };

// ---------------------------------------------------------------- things switched off in Settings, titles in your language
const applyHidden = () => {
  document.documentElement.classList.toggle("no-shorts", !!settings.hideShorts);
};
applyHidden();
addEventListener("settings", (e) => { if (e.detail === "hideShorts") applyHidden(); });
// its own file: it needs regular expressions older TV browsers don't have, and those just go without it
modeReady.then((pub) => { if (!pub) import("./titletr.js").then((m) => m.startTitleTr()).catch(() => { }); });

// ---------------------------------------------------------------- side menu
// installed as an app there is no browser bar: back and forward sit at the top of the side menu
if (navigator.standalone || ["standalone", "minimal-ui", "window-controls-overlay"].some((m) => matchMedia(`(display-mode: ${m})`).matches)) document.documentElement.classList.add("installed");
$("#gback").onclick = () => history.back();
$("#gfwd").onclick = () => history.forward();
if (window.navigation && "canGoForward" in navigation) {
  // dimmed when there is nowhere to go (browsers without the Navigation API leave both lit)
  const lit = () => { $("#gback").disabled = !navigation.canGoBack; $("#gfwd").disabled = !navigation.canGoForward; };
  navigation.addEventListener("currententrychange", lit);
  lit();
}
// Wide list pages can keep the guide beside the content. Playback and small
// screens use the drawer only when requested, independently of this preference.
const guideWidth = matchMedia("(min-width: 1200px)");
const guideButton = $("#guideBtn");
let guideCollapsed = local.get("guideCollapsed", false);
const canPinGuide = () => guideWidth.matches && !document.documentElement.classList.contains("tv") &&
  !["watch", "shorts"].includes(document.body.dataset.route);
function updateGuide(drawer = false) {
  const wide = canPinGuide();
  const pinned = wide && !guideCollapsed;
  const open = drawer && !wide;
  document.body.classList.toggle("guide-pinned", pinned);
  document.body.classList.toggle("guide-open", open);
  guideButton.setAttribute("aria-expanded", String(pinned || open));
  $("#guide").toggleAttribute("inert", !pinned && !open);
}
guideButton.onclick = () => {
  if (canPinGuide()) {
    guideCollapsed = !guideCollapsed;
    local.set("guideCollapsed", guideCollapsed);
  }
  updateGuide(!document.body.classList.contains("guide-open"));
  if (document.body.classList.contains("guide-open")) $("#guideClose").focus();
};
function dismissGuide() {
  updateGuide();
  guideButton.focus();
}
$("#guideClose").onclick = $("#scrim").onclick = dismissGuide;
addEventListener("click", e => { if (e.target.closest("#guide a[data-nav]")) updateGuide(); });
addEventListener("keydown", e => {
  if (e.key === "Escape" && document.body.classList.contains("guide-open")) dismissGuide();
});
if (guideWidth.addEventListener) guideWidth.addEventListener("change", () => updateGuide());
else guideWidth.addListener(() => updateGuide());
const guideObserver = new MutationObserver(() => updateGuide());
guideObserver.observe(document.body, { attributes: true, attributeFilter: ["data-route"] });
guideObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
updateGuide();

// ---------------------------------------------------------------- notifications (new videos from subscriptions)
function applyBell() {
  $("#bell").hidden = !!settings.bellOff;
}
applyBell();
addEventListener("settings", e => {
  if (e.detail === "bellRules") { if (!settings.bellOff) bell(); return; }
  if (e.detail !== "bellOff") return;
  applyBell();
  if (!settings.bellOff) bell();
});
let bellRequest = 0;
async function bell(refresh = false) {
  const request = ++bellRequest;
  if (settings.bellOff && !Object.keys(state.lib.subs).length) return [];
  try {
    const f = await lib("feed", { ttl: refresh ? 0 : 120000, quiet: true });
    renderGuideSubs(f.items);
    if (settings.bellOff) return [];
    const seen = local.get("bellSeen", 0);
    const rules = settings.bellRules;
    const auto = Object.values(rules).some(rule => rule.startsWith("auto:|"));
    const history = auto ? await lib("hist?n=100", { ttl: 60000, quiet: true }).catch(() => null) : null;
    const items = bellItems(f.items, rules, history?.items || []);
    if (request !== bellRequest) return items.slice(0, 25);
    const fresh = items.filter(x => x.published > seen);
    const b = $("#bell .badge");
    b.textContent = fresh.length > 9 ? "9+" : fresh.length;
    b.hidden = !fresh.length;
    return items.slice(0, 25);
  } catch { return []; }
}
function notificationTitle(x) {
  const author = `<bdi>${esc(x.author || state.lib.subs[x.authorId]?.name || "")}</bdi>`;
  const title = `<bdi>${esc(x.title)}</bdi>`;
  const live = x.live || x.liveNow;
  if (!live && !x.upcoming && !x.isUpcoming) return $t("{0}에서 업로드한 동영상: {1}", author, title);
  const label = live ? (LANG === "it" ? "In diretta" : $t("실시간"))
    : (LANG === "it" ? "Diretta programmata" : $t("예정"));
  return `<span class="nt-status ${live ? "live" : "upcoming"}">${esc(label)}</span> ${author}<br>${title}`;
}
$("#bell").onclick = async (e) => {
  const anchor = e.currentTarget;
  // An announced stream may have gone live since the badge was refreshed.
  const [items] = await Promise.all([bell(true), state.libReady]);
  const seen = local.get("bellSeen", 0);
  local.set("bellSeen", Math.floor(Date.now() / 1000));
  $("#bell .badge").hidden = true;
  let stopWatching;
  popup(anchor, `<div class="notif"><div class="nt-h"><b>${$t("알림")}</b><a href="/settings" data-nav>${icon("gear")}</a></div>` +
    (items.length ? items.map((x) => `<div class="nt ${x.published > seen ? "new" : ""}" data-da-thumb="${esc(x.id)}" data-da-channel="${esc(x.authorId || "")}" data-da-length="${+x.len || 0}">
      <span class="nt-av"><img src="${esc(state.lib.subs[x.authorId]?.thumb || "")}" alt=""></span>
      <div class="nt-tx"><a class="nt-open" href="/watch?v=${esc(x.id)}" data-nav>${notificationTitle(x)}</a>
        <div class="nt-meta"><em>${ago(x.published)}</em><button type="button" class="nt-later" data-tvfocus>${icon("later")}${esc($t("나중에 볼 동영상"))}</button></div>
      </div>
      ${thumbSlot(thumb(x.id, "mqdefault"), "", "", "nt-th")}</div>`).join("") : `<div class="sub" style="padding:24px">${$t("새 소식이 없어요")}</div>`) + "</div>",
    () => {}, { onClose: () => stopWatching?.() });
  if (!items.length) return;
  const buttons = $$("#popup .nt-later");
  function paint() {
    buttons.forEach((button, i) => {
      const saved = inList("wl", items[i].id);
      if (button.getAttribute("aria-pressed") === String(saved)) return;
      button.setAttribute("aria-pressed", String(saved));
      button.title = saved ? $t("나중에 볼 동영상에서 삭제") : $t("나중에 볼 동영상에 저장");
      button.setAttribute("aria-label", button.title + " · " + items[i].title);
      button.querySelector(".ic").outerHTML = icon(saved ? "check" : "later");
    });
  }
  paint();
  stopWatching = savedLists.observe("wl", paint);
  buttons.forEach((button, i) => {
    button.onclick = async () => {
      if (button.disabled) return;
      button.disabled = true;
      try { await setList("wl", normVideo(items[i]), button.getAttribute("aria-pressed") !== "true"); }
      finally { button.disabled = false; }
    };
  });
};
setInterval(bell, 10 * 60000);

// ---------------------------------------------------------------- incognito (#416): shown in the bar while on, a click ends it
incognito.set(incognito.on);
$("#incog").onclick = () => { incognito.set(false); toast($t("시크릿 모드를 껐어요")); };

// ---------------------------------------------------------------- account menu
$("#acct").onclick = (e) => {
  const link = (href, ic, label) => `<a class="mi" href="${href}" data-a="link">${icon(ic)}<span>${esc(label)}</span></a>`;
  // watching without an account (HT_GUESTS): the menu starts with Sign in
  const sign = GUEST ? mi("login", "account", $t("로그인")) + "<hr>" : "";
  const th = { light: $t("밝은 테마"), dark: $t("어두운 테마"), spatial: $t("유리 테마") };
  popup(e.currentTarget, `<div class="acct-h">${icon("account")}<div><b>${esc(siteName())}</b><span>${$t(GUEST ? "이 브라우저의 라이브러리" : "내 라이브러리")}</span></div></div><hr>` + sign +
    link("/feed/history", "history", $t("시청 기록")) + link("/feed/channels", "subs", $t("구독 관리")) +
    mi("incognito", "incognito", $t(incognito.on ? "시크릿 모드 끄기" : "시크릿 모드 켜기")) + "<hr>" +
    mi("theme", "dark", $t("디자인: ") + th[settings.theme]) + mi("lang", "globe", langLabel() + ": " + LANGS.find(([c]) => c === LANG)[1]) +
    link("/settings", "gear", $t("설정")) + mi("keys", "keyboard", $t("단축키")),
    (a) => {
      if (a === "login") toGate();
      if (a === "incognito") {
        incognito.set(!incognito.on);
        toast(incognito.on ? $t("시크릿 모드: 이 탭을 닫거나 끌 때까지 보고 찾은 것이 기록되지 않아요") : $t("시크릿 모드를 껐어요"));
      }
      if (a === "keys") keysDialog();
      if (a === "lang") langPicker(false);
      if (a === "theme") {
        const order = Object.keys(th);
        settings.theme = order[(order.indexOf(settings.theme) + 1) % order.length];
        toast($t("디자인: ") + th[settings.theme]);
      }
    });
};

// ---------------------------------------------------------------- language
// asked once on the first visit (the browser's language is preselected), and from the account menu
function langPicker(first) {
  const { box, close } = dialog(`<div class="dh"><b>${icon("globe")} ${langLabel()}</b>${first ? "" : `<button data-close>${icon("close")}</button>`}</div>
    <div class="langs">${LANGS.map(([c, n]) => `<button class="lang ${c === LANG ? "on" : ""}" data-l="${c}">${n}</button>`).join("")}</div>`, { cls: "narrow" });
  box.querySelectorAll("[data-l]").forEach((b) => (b.onclick = () => {
    settings.lang = b.dataset.l;
    if (b.dataset.l === LANG) close(); else location.reload();
  }));
  setTimeout(() => box.querySelector(".lang.on")?.focus(), 50);
}
if (FIRST_VISIT) setTimeout(() => langPicker(true), 300);
import("./kofi.js").then((m) => m.kofiMaybe()).catch(() => {});

// ---------------------------------------------------------------- global shortcuts
addEventListener("keydown", (e) => {
  if (e.target.closest("input,textarea,select,[contenteditable]")) return;
  if (e.key === "/" ) { e.preventDefault(); q.focus(); return; }
  if (e.key === "?") { keysDialog(); return; }
  if (!player.info || $("#modal").className === "show") return;
  if (state.route === "watch" || player.mode === "mini" || state.route === "shorts") {
    if (state.route === "shorts" && (e.key === "ArrowUp" || e.key === "ArrowDown")) return;
    if (player.key(e)) e.preventDefault();
  }
});

// ---------------------------------------------------------------- start
// start-up steps: if one fails the page still comes up, and the failure is logged on the server
function step(name, fn) {
  window.__step = name;
  try { fn(); } catch (e) { console.error(name, e); window.__beacon?.({ ev: "initfail", step: name, msg: e && (e.stack || e.message || e) }); }
}
step("mini", initMini);
step("statistics", () => {
  trackMedia(player.video, () => ({
    id: player.info?.videoId, kind: player.mode === "shorts" ? "shorts" :
      mediaKind(watchState.v?.id === player.info?.videoId ? watchState.v : player.info),
    channel: player.info?.authorId, name: player.info?.author,
  }));
  modeReady.then(() => initAccountStats(ACCOUNT, incognito));
});
step("viewing", () => modeReady.then(() => startViewingClock(player, settings, local, incognito, ACCOUNT, statsToday, daily => toast(
  daily ? (LANG === "it" ? "Hai raggiunto il tempo di visione giornaliero." : "Daily watch time reached.")
    : (LANG === "it" ? "È il momento di fare una pausa." : "Time for a break."), null, null, 10000))));
step("hover", initCardHover);
step("tv", initTV);
step("dearrow", initDeArrow);
step("avatars", initAvatars);
// pictures fade in once loaded (app.css: Motion): mark each picture when it is there, or when it failed
step("imgfx", () => {
  const done = (e) => {
    if (!(e.target instanceof HTMLImageElement)) return;
    e.target.classList.add("ld");
    if (e.type === "error") retryThumbnail(e.target);
  };
  document.addEventListener("load", done, true);
  document.addEventListener("error", done, true);
  document.querySelectorAll("img").forEach((i) => {
    if (!i.complete) return;
    i.classList.add("ld");
    if (!i.naturalWidth) retryThumbnail(i);
  });
  document.documentElement.classList.add("imgfx");
});
step("cast", () => modeReady.then((pub) => { if (!pub) startReceiver(); }));   // no send-to-TV on public instances
addEventListener("settings", (e) => { if (e.detail === "castReceive") startReceiver(); });
loadLib().then(() => bell());
if (!history.state) history.replaceState({ k: "first" }, "");
// a server's own add-on, if it has one (web/y/local.js is not part of TubeHaus and updates leave it alone)
import("./local.js").catch(() => { });
window.__step = "render";
render().then(() => (window.__step = "rendered")).catch((e) => window.__beacon?.({ ev: "renderfail", msg: e && (e.stack || e.message) }));
if ("serviceWorker" in navigator) navigator.serviceWorker.getRegistrations().then((rs) => rs.forEach((r) => { if (r.scope === location.origin + "/") r.unregister(); })).catch(() => { });
