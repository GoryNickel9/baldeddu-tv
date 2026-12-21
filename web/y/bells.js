// Mirror BellFilter.kt. Only examine titles, never send history to another service.
const common = new Set("della delle degli nella nelle dalla come cosa sono questo questa anche video live with from that this".split(" "));
const words = title => new Set(((title || "").toLowerCase().match(/[\p{L}\p{N}]{4,}/gu) || []).filter(w => !common.has(w)));
const terms = value => value.toLowerCase().split(",").map(s => s.trim()).filter(Boolean);

export function bellItems(items, rules, history) {
  const counts = new Map(), seen = new Set();
  for (const h of history.slice(0, 100)) {
    if (seen.has(h.id)) continue;
    seen.add(h.id);
    for (const w of words(h.title)) counts.set(w, (counts.get(w) || 0) + 1);
  }
  return items.filter(v => {
    if (v.short) return false;
    const rule = Object.hasOwn(rules, v.authorId) ? rules[v.authorId] : "all";
    if (!rule.startsWith("auto:")) return rule === "all";
    const [include, exclude] = rule.slice(5).split("|");
    const title = (v.title || "").toLowerCase();
    if (terms(exclude).some(t => title.includes(t))) return false;
    const only = terms(include);
    return only.length ? only.some(t => title.includes(t)) : [...words(title)].some(w => counts.get(w) >= 2);
  });
}
