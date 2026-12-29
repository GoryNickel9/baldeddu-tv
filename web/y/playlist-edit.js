// Only lists owned by this library have a writable /yt/list key.
export function savedListKey(pl) {
  if (!pl?.mine) return null;
  if (pl.id === "WL") return "wl";
  if (pl.id === "LL") return "likes";
  return /^HP/.test(pl.id) ? pl.id : null;
}

export function playingIndex(state) {
  if (state.plWait) return -1;
  const { pl, plIndex, id } = state;
  return pl?.mine && pl.videos[plIndex]?.id !== id ? -1 : plIndex;
}

// Keep the playing video by ID. If it disappeared, the gap before the next
// surviving video is still the right place for Next and Previous.
export function updateSavedList(pl, change, playing) {
  const before = pl.videos;
  let rows = change.videos || before;
  if (change.video) {
    rows = before.filter(v => v.id !== change.video.id);
    if (change.on) {
      if (pl.id === "WL" || pl.id === "LL") rows.unshift(change.video);
      else rows.push(change.video);
    }
  }
  const title = change.title || pl.title;
  if (title === pl.title && rows.length === before.length && rows.every((v, i) => before[i].id === v.id)) return false;
  if (playing) {
    const positions = new Map(rows.map((v, i) => [v.id, i]));
    let at = positions.get(playing.id);
    if (at == null) {
      const gap = playing.plIndex;
      const next = before.slice(gap).find(v => positions.has(v.id));
      const prev = !next && before.slice(0, gap).reverse().find(v => positions.has(v.id));
      at = next ? positions.get(next.id) : prev ? positions.get(prev.id) + 1 : Math.min(gap, rows.length);
    }
    playing.plIndex = at;
  }
  pl.videos = rows;
  pl.title = title;
  pl.updated = change.updated ?? pl.updated;
  return true;
}

// One read per active list, even when both the mini player and its page are
// visible. A late read must never undo a confirmed edit or a route change.
export function playlistSync(read, cache) {
  const open = new Map();
  // Keep writes ordered across route changes, even without an active observer.
  const pending = new Map();
  function write(key, save) {
    const previous = pending.get(key) || Promise.resolve();
    const result = previous.then(save);
    const done = () => { if (pending.get(key) === tail) pending.delete(key); };
    const tail = result.then(done, done);
    pending.set(key, tail);
    return result;
  }
  async function settled(key) {
    if (key == null) await Promise.all(pending.values());
    else while (pending.has(key)) await pending.get(key);
  }
  async function poll(key, entry) {
    if (entry.busy || pending.has(key)) return;
    entry.busy = true;
    const version = entry.version;
    let result;
    try { result = await read(key, entry.revision); }
    catch { return; } // keep the last good rows and retry on the next tick
    finally { entry.busy = false; }
    if (open.get(key) !== entry || entry.version !== version || result?.unchanged || !Array.isArray(result?.items)) return;
    const change = cache(key, result);
    entry.revision = result.revision || "0";
    for (const apply of entry.listeners) apply(change);
  }
  return {
    write, settled,
    observe(key, apply) {
      const entry = open.get(key) || { listeners: new Set(), version: 0 };
      open.set(key, entry);
      entry.listeners.add(apply);
      entry.revision = "0";
      poll(key, entry);
      return () => {
        entry.listeners.delete(apply);
        if (!entry.listeners.size) open.delete(key);
      };
    },
    edit(key, change) {
      const entry = open.get(key);
      if (!entry) return;
      entry.version++;
      entry.revision = "0";
      for (const apply of entry.listeners) apply(change);
    },
    refresh() { return Promise.all([...open].map(([key, entry]) => poll(key, entry))); },
  };
}
