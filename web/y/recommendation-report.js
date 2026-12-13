// The server groups by the first qualifying exposure, including when another device opens it.
export function recommendationSummary(records) {
  const rows = (Array.isArray(records) ? records : []).filter(r => r?.shown > 0)
    .sort((a,b) => b.shown - a.shown);
  const sum = key => rows.reduce((total, r) => total + (r[key] || 0), 0);
  return {
    rows, shown: sum("shown"), opened: sum("opened"), repeats: sum("repeat"), seconds: sum("seconds"),
    unknown: rows.reduce((n, r) => n + (r.source === "unknown" ? r.shown : 0), 0),
  };
}
