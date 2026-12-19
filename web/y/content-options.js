import { isShortVideo } from "./media-kind.js";

export function recentSubscriptions(subs, items, lang) {
  const latest = new Map();
  for (const { authorId, published } of items) {
    if (published > (latest.get(authorId) || 0)) latest.set(authorId, Number(published));
  }
  return Object.entries(subs).sort(([a, x], [b, y]) =>
    (latest.get(b) || 0) - (latest.get(a) || 0) || x.name.localeCompare(y.name, lang));
}

export function words(input) {
  return [...new Set(input.split(/[,\n]/).map(s => s.trim().toLowerCase()).filter(Boolean))];
}

export function acceptsVideo(v, settings, scope, subscriptions, blocked) {
  if (scope === "subs" && isShortVideo(v)) return false;
  if (!["home", "subs", "search", "related"].includes(scope)) return true;
  if (settings.aiSlop && scope !== "subs" && blocked.has(v.authorId) && !Object.hasOwn(subscriptions, v.authorId)) return false;
  const title = (v.title || "").toLowerCase(), author = (v.author || "").toLowerCase();
  return !settings.blockWords?.some(word => title.includes(word) || author.includes(word));
}

export function homeView(query, s) {
  if (s.calm) return "recent";
  const key = query || s.homeStart;
  return ["all","new","discover","recent"].includes(key) ? key : "all";
}

// Group names live in their own query parameter. A group called "new" or
// "all" must never change the selected view or collide with a built-in filter.
export function homeSelection(search, settings, library) {
  const query = new URLSearchParams(search);
  const groups = (library.groups || []).filter(g => typeof g?.name === "string" && g.name && Array.isArray(g.channels));
  const name = query.get("g");
  const group = !settings.calm && name ? groups.find(g => g.name === name) : null;
  const chip = group ? "group" : homeView(name != null ? "all" : query.get("chip"), settings);
  return { chip, groups, group, channels: subscriptionChannels(group, library.subs) };
}

export function subscriptionView(groups, wanted, settings, subs = {}) {
  const groupsOnly = !!settings.subsHideAll && groups.length > 0;
  if (wanted === "\0" && groups.length) {
    const grouped = new Set(groups.flatMap(g => g.channels));
    return { groupsOnly, group: { name: wanted, ungrouped: true, channels: Object.keys(subs).filter(id => !grouped.has(id)) } };
  }
  const group = groups.find(g => g.name === wanted) || (groupsOnly ? groups[0] : null);
  return { group, groupsOnly };
}

export function subscriptionChannels(group, subs) {
  if (!group) return null;
  return new Set(group.channels.filter(id => /^UC[\w-]{22}$/.test(id) && Object.hasOwn(subs, id)));
}

// Match the Android client's AiSList source. Fetch the lists only on opt-in, never send a video ID.
const ai = { block: new Set(), warn: new Set() };
let pending, retryAfter = 0;
export function channelLists() { return ai; }
export function parseIds(text) {
  return [...new Set(text.split("\n").map(line => line.split("!")[0].trim().split(/\s/)[0]).filter(id => /^UC[\w-]{22}$/.test(id)))];
}
export async function loadChannelLists(settings, local, privateTab) {
  if (!settings.aiSlop || Date.now() < retryAfter) return;
  if (!pending) pending = Promise.all(["block","warn"].map(async key => {
    const cache = local.get("aislist." + key, null);
    if (cache?.ids?.length) ai[key] = new Set(cache.ids);
    if (privateTab || Date.now() - cache?.at < 86400000) return;
    try {
      const url = "https://raw.githubusercontent.com/theSiegs/aislist-channel-ids/main/lists/aislist_" + key + "list_ids.txt";
      const r = await fetch(url, { credentials: "omit", referrerPolicy: "no-referrer", signal: AbortSignal.timeout(3000) });
      if (!r.ok) return;
      const ids = parseIds(await r.text());
      if (!ids.length) return;
      ai[key] = new Set(ids);
      local.set("aislist." + key, { ids, at: Date.now() });
    } catch { /* Keep the last valid list while offline. */ }
  })).finally(() => {
    if (!privateTab) retryAfter = Date.now() + 300000;
    pending = null;
  });
  return pending;
}

export function startViewingClock(player, settings, local, incognito, account, statsToday, notify) {
  if (!account) return;
  const key = "dailyNotice." + account;
  let continuous = 0, last = 0, idle = 0, reminded;
  setInterval(() => {
    const now = Date.now(), video = player.video;
    if (!settings.breakMinutes) continuous = 0;
    const active = video && !video.paused && !video.ended && !video.seeking && video.readyState >= 2 && !incognito.on;
    if (!active || !(settings.breakMinutes || settings.dailyMinutes)) {
      if (!idle) idle = now;
      if (incognito.on || now - idle > 300000) continuous = 0;
      last = 0;
      return;
    }
    const seconds = last ? Math.min(15, Math.max(0, Math.round((now - last) / 1000))) : 0;
    last = now;
    idle = 0;
    if (!seconds) return;
    if (settings.breakMinutes > 0) continuous += seconds;
    const pause = settings.breakMinutes > 0 && continuous >= settings.breakMinutes * 60;
    if (pause) continuous = 0;
    const today = settings.dailyMinutes > 0 && statsToday();
    if (today && today.seconds >= settings.dailyMinutes * 60
        && reminded !== today.day && local.get(key, "") !== today.day) {
      // Suppress a duplicate notification after a reload without keeping any watch history.
      reminded = today.day;
      local.set(key, reminded);
      notify(true);
    } else if (pause) notify(false);
  }, 5000);
}
