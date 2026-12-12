// Home and suggestion exclusions are independent of the optional subscription/search setting.
export function words(input) {
  return [...new Set(input.split(/[,\n]/).map(s => s.trim().toLowerCase()).filter(Boolean))];
}

export function acceptsVideo(v, settings, scope, subscriptions, blocked) {
  if (!["home", "subs", "search", "related"].includes(scope)) return true;
  if (settings.aiSlop && scope !== "subs" && blocked.has(v.authorId) && !Object.hasOwn(subscriptions, v.authorId)) return false;
  const title = (v.title || "").toLowerCase(), author = (v.author || "").toLowerCase();
  return !settings.blockWords?.some(word => title.includes(word) || author.includes(word));
}

export function homeView(query, s) {
  if (s.calm) return "recent";
  // A bookmark for the former "Watched" chip must not turn off Home's filter.
  const key = query || s.homeStart;
  return ["all","new","discover","recent","music","learn","sports","game","live","movie","news","fashion","cook"].includes(key) ? key : "all";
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

export function channelRate(info, settings, local) {
  const id = info.authorId;
  const r = id && settings.speedPerChannel ? local.get("speedByChannel", {})[id] : null;
  return Number.isFinite(r) && r >= 0.1 && r <= 5 ? r : settings.speed;
}
export function keepRate(info, rate, s, local, privateTab) {
  if (privateTab) return;
  if (s.speedPerChannel && /^UC[\w-]{22}$/.test(info.authorId)) {
    const speeds = local.get("speedByChannel", {});
    delete speeds[info.authorId];
    if (rate !== s.speed) speeds[info.authorId] = rate;
    local.set("speedByChannel", Object.fromEntries(Object.entries(speeds).slice(-1000)));
  } else if (s.rememberSpeed) s.speed = rate;
}

export function tickViewing(day, previous, seconds, s) {
  const record = previous?.day === day ? previous : { day, seconds: 0, reminded: false };
  const total = record.seconds + seconds;
  const remind = !record.reminded && s.dailyMinutes > 0 && total >= s.dailyMinutes * 60;
  return { record: { day, seconds:total, reminded: !!(record.reminded || remind) }, remind };
}
export function startViewingClock(player, settings, local, incognito, notify) {
  let continuous = 0, last = 0, idle = 0;
  setInterval(() => {
    const now = Date.now(), video = player.video;
    const active = video && !video.paused && !video.ended && !video.seeking && video.readyState >= 2 && !incognito.on;
    if (!active) {
      if (!idle) idle = now;
      if (incognito.on || now - idle > 300000) continuous = 0;
      last = 0;
      return;
    }
    const seconds = last ? Math.min(15, Math.max(0, Math.round((now - last) / 1000))) : 0;
    last = now;
    idle = 0;
    if (!seconds) return;
    const result = tickViewing(new Date().toDateString(), local.get("viewDay", null), seconds, settings);
    local.set("viewDay", result.record);
    continuous += seconds;
    const pause = settings.breakMinutes > 0 && continuous >= settings.breakMinutes * 60;
    if (pause) continuous = 0;
    if (pause || result.remind) notify(result.remind);
  }, 5000);
}
