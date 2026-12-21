// Only account preferences belong here. In particular, never copy endpoints, votes,
// private browsing choices, credentials or hardware settings from yt.settings.
const keys = `
  bellRules autoplay calm captions sponsor dislikes heatmap dearrow dearrowThumbs
  hideShorts homeShorts homeContinue homeRelated soundNorm soundVideo
  homeTrending homeFocused homeOff subsHideAll homeStart homeGreeting hideComments hideRelated hideThumbs
  resume autoTranslate breakMinutes dailyMinutes
  daTitles daCrowd daOriginal daFormatOriginal daFormatCustom daEmoji daUntranslated daAvatar
  daNoAB daHide daCasual daCasualThumb daCasualFormat daRemember daHover daAlways
  lang theme quality fpsPref speed capLang capSize capBg audioLang sponsorCats sponsorIgnore
  daFormat daLines daFallback daSaturation daService daThresholds fx
`.trim().split(/\s+/);

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
// An explicit request to reveal originals turns off DeArrow. Legacy snapshots
// have no edit intent, so preserve DeArrow and hide the originals instead.
export function enforceHiddenOriginals(values, editedKey) {
  if (values.dearrow && !values.hideThumbs) {
    if (editedKey === "hideThumbs") values.dearrow = false;
    else values.hideThumbs = true;
  }
  return values;
}

export function sharedSettings(s) {
  const values = Object.fromEntries(keys.filter(k => s[k] !== undefined).map(k => [k, s[k]]));
  if (s.lang === "auto") delete values.lang;
  if (!["light", "dark", "spatial"].includes(s.theme)) delete values.theme;
  values.daThresholds = s.daThresholds || {};
  const { eq = false, gains = Array(10).fill(0), width = 100, balance = 0, night = false } = s.fx || {};
  values.fx = { eq, gains, width, balance, night };
  return enforceHiddenOriginals(values);
}

export function preferenceRequest(account, snapshot, baseline) {
  const changes = baseline ? Object.fromEntries(Object.entries(snapshot).filter(([k, v]) => !same(v, baseline[k]))) : {};
  // New options must not overwrite an existing account value when an older device upgrades.
  if (!baseline) return { account, seed: snapshot };
  const seed = {};
  for (const k of Object.keys(changes)) {
    if (!Object.hasOwn(baseline, k)) { seed[k] = changes[k]; delete changes[k]; }
  }
  if (changes.bellRules) {
    changes.bellRules = Object.fromEntries(Object.entries(changes.bellRules)
      .filter(([id, rule]) => baseline.bellRules[id] !== rule));
  }
  return Object.keys(seed).length ? { account, seed, changes } : { account, changes };
}

export function mergePreferences(settings, sent, received) {
  const now = sharedSettings(settings);
  const editedPair = now.dearrow !== sent.dearrow || now.hideThumbs !== sent.hideThumbs;
  const baseline = { ...sent };
  const changed = [];
  for (const key of Object.keys(sent)) {
    if (!Object.hasOwn(received, key)) continue;
    baseline[key] = received[key];
    if (key === "bellRules") {
      const pending = Object.entries(now.bellRules).filter(([id, rule]) => sent.bellRules[id] !== rule);
      const merged = { ...received.bellRules, ...Object.fromEntries(pending) };
      if (!same(merged, now.bellRules)) {
        settings.bellRules = merged;
        changed.push(key);
      }
      continue;
    }
    if (editedPair && (key === "dearrow" || key === "hideThumbs")) continue;
    // dearrow is merged before hideThumbs. Preserve the actual server baseline
    // so that a legacy inconsistent pair is corrected on the next exchange.
    const value = key === "hideThumbs" && settings.dearrow ? true : received[key];
    // Keep edits made while the request was in flight for the next upload.
    if (same(now[key], sent[key]) && !same(now[key], value)) {
      settings[key] = key === "fx" ? { ...value, preset: "custom" } : value;
      changed.push(key);
    }
  }
  enforceHiddenOriginals(settings);
  return { baseline, changed };
}

// Even with sync disabled, another account must never inherit these two thresholds.
export function accountReminders(account, settings, local) {
  const key = "reminders." + account;
  const previous = local.get("settingsAccount", null);
  const own = local.get(key, null) ?? (previous === account ? settings : {});
  for (const name of ["breakMinutes", "dailyMinutes"]) {
    const value = own[name];
    settings[name] = Number.isInteger(value) && value >= 0 && value <= 1440 ? value : 0;
  }
  const save = () => local.set(key, { breakMinutes: settings.breakMinutes, dailyMinutes: settings.dailyMinutes });
  save();
  return save;
}

export function startPreferenceSync(account, settings, local, api) {
  const bellKey = account ? "bells.account." + account : "bells.guest";
  settings.bellRules = local.get(bellKey, {});
  addEventListener("settings", ({ detail }) => {
    if (detail === "bellRules") local.set(bellKey, settings.bellRules);
  });
  if (!account) return;
  const saveReminders = accountReminders(account, settings, local);
  const key = "sharedSettings." + account;
  // A different account may have used this browser since the last successful exchange.
  const previous = local.get("settingsAccount", null);
  let baseline = previous === account ? local.get(key, null) : null;
  let switched = previous && previous !== account;
  let busy = false, again = false, applying = false, timer, generation = 0;
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(sync, 700);
  }
  async function sync() {
    if (settings.syncPreferences === false || document.hidden) return;
    if (busy) { again = true; return; }
    busy = true;
    const started = generation;
    try {
      const sent = sharedSettings(settings);
      const body = preferenceRequest(account, sent, baseline);
      if (switched) delete body.seed;
      const response = await api("/api/p/yt/preferences", { method: "POST", body, quiet: true });
      if (started !== generation || response?.account !== account || !response.values) return;
      applying = true;
      const result = mergePreferences(settings, sent, response.values);
      baseline = result.baseline;
      switched = false;
      local.set("settingsAccount", account);
      local.set(key, baseline);
      if (result.changed.length) dispatchEvent(new CustomEvent("preferences-applied", { detail: result.changed }));
    } catch {
      // Offline or an older server. The last acknowledged snapshot stays on this device.
    } finally {
      applying = busy = false;
      if (again) { again = false; schedule(); }
    }
  }
  addEventListener("settings", ({ detail }) => {
    if (detail === "breakMinutes" || detail === "dailyMinutes") saveReminders();
    if (applying) return;
    if (detail === "syncPreferences") {
      generation++;
      baseline = null;
      local.set(key, null);
      if (settings.syncPreferences) sync();
    } else if (keys.includes(detail)) schedule();
  });
  addEventListener("online", sync);
  document.addEventListener("visibilitychange", sync);
  setInterval(sync, 60000);
  sync();
}
