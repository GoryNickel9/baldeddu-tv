// Only lists owned by this library have a writable /yt/list key.
export function savedListKey(pl) {
  if (!pl?.mine) return null;
  if (pl.id === "WL") return "wl";
  if (pl.id === "LL") return "likes";
  return /^HP/.test(pl.id) ? pl.id : null;
}

// If the current video is removed, its index becomes the gap between Previous and Next.
// The gap can be at the end. Never mark the next video as already playing.
export function removeSavedRow(state, list, id) {
  if (!list || savedListKey(state.pl) !== list) return false;
  const rows = state.pl.videos;
  const index = rows.findIndex(v => v.id === id);
  if (index < 0) return false;
  rows.splice(index, 1);
  if (index < state.plIndex) state.plIndex--;
  return true;
}

export function playingIndex(state) {
  if (state.plWait) return -1;
  const { pl, plIndex, id } = state;
  return pl?.mine && pl.videos[plIndex]?.id !== id ? -1 : plIndex;
}
