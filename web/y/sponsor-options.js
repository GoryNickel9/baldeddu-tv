// Keep existing auto-skip choices, including accounts created before the hidden list was added.
export function sponsorMode(settings, category) {
  if (settings.sponsorCats.includes(category)) return "auto";
  return settings.sponsorIgnore?.includes(category) ? "off" : "ask";
}

export function sponsorChange(settings, category, mode) {
  const auto = new Set(settings.sponsorCats), ignored = new Set(settings.sponsorIgnore);
  auto.delete(category);
  ignored.delete(category);
  if (mode === "auto") auto.add(category);
  if (mode === "off") ignored.add(category);
  return { sponsorCats: [...auto], sponsorIgnore: [...ignored] };
}
