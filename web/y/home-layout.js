// Home presentation only. The watched badge and player resume policy are separate.
export function canContinueOnHome(position) {
  if (!Array.isArray(position)) return false;
  const [elapsed, duration] = position;
  return elapsed > 30 && duration > 0 && elapsed / duration <= 0.8;
}

export const HOME_SHORTS_LIMIT = 4;

// Keep the first occurrence and its recommendation metadata across sources.
export function homeShortsPreview(items) {
  const preview = new Map();
  for (const item of items) {
    if (item?.id && !preview.has(item.id)) preview.set(item.id, item);
    if (preview.size === HOME_SHORTS_LIMIT) break;
  }
  return [...preview.values()];
}

// Keep keyboard and screen-reader order in step with the visible grid. Filtering
// a watched card or changing the sidebar width can move the second row's end.
export function placeHomeShorts(grid, shelf, cleanup) {
  if (!shelf) return;
  function place() {
    if (!shelf.parentElement) return; // the last watched Short removed this shelf
    const columns = Number(getComputedStyle(grid).getPropertyValue("--video-columns")) || 4;
    let remaining = 2 * columns, next = grid.firstElementChild;
    while (next) {
      if (next !== shelf && !next.hidden && next.classList.contains("card") && remaining-- === 0) break;
      next = next.nextElementSibling;
    }
    if (shelf.parentElement !== grid || shelf.nextElementSibling !== next) grid.insertBefore(shelf, next);
  }
  place();
  const changes = new MutationObserver(place);
  changes.observe(grid, { childList: true });
  const resize = typeof ResizeObserver === "function" ? new ResizeObserver(place) : null;
  if (resize) resize.observe(grid);
  else addEventListener("resize", place);
  cleanup.push(() => {
    changes.disconnect();
    if (resize) resize.disconnect();
    else removeEventListener("resize", place);
  });
}
