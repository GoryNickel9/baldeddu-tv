// Only the first block is rotated. Keep the ranking within each freshness tier.
const SIZE = 20;
const TARGET = 16;
const KEEP = 5 * SIZE;
const valid = id => typeof id === "string" && /^[\w-]{11}$/.test(id);

export function homeRotation(account, privateMode, chip) {
  const key = "home-rotation:" + JSON.stringify([account, chip]);
  let state;
  try { if (!privateMode) state = JSON.parse(sessionStorage.getItem(key)); } catch {}
  const previous = Array.isArray(state?.front) ? state.front.filter(valid).slice(0, SIZE) : [];
  const recent = Array.isArray(state?.recent) ? state.recent.filter(valid).slice(0, KEEP) : [];
  const reserve = [1, 2, 3, 4].includes(state?.reserve) ? state.reserve : 1;
  return {
    reserve,
    previous,
    recent,
    save(items, expanded) {
      if (privateMode || !items.length) return;
      const front = items.slice(0, SIZE).map(v => v.id);
      const next = { front, recent: [...new Set([...front, ...recent])].slice(0, KEEP),
        reserve: expanded ? reserve % 4 + 1 : reserve };
      try { sessionStorage.setItem(key, JSON.stringify(next)); } catch {}
    },
  };
}

export function needsReserve(items, rotation) {
  const stale = new Set(rotation.recent);
  return items.length < SIZE || new Set(items.filter(v => !stale.has(v.id)).map(v => v.id)).size < TARGET;
}

export function rotateHome(items, rotation) {
  const last = new Set(rotation.previous), recent = new Set(rotation.recent);
  const fresh = [], older = [], repeats = [], unique = new Map();
  for (const v of items) {
    if (!v.id || unique.has(v.id)) continue;
    unique.set(v.id, v);
    (last.has(v.id) ? repeats : recent.has(v.id) ? older : fresh).push(v);
  }
  // If only repeated items remain, avoid returning an identical first row.
  if (repeats.length > 1 && repeats[0].id === rotation.previous[0])
    repeats.push(...repeats.splice(0, Math.ceil(repeats.length / 2)));
  const front = [...fresh, ...older, ...repeats].slice(0, SIZE);
  for (const v of front) unique.delete(v.id);
  return front.concat([...unique.values()]);
}
