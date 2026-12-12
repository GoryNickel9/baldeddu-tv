// The same preferences and fallback order are used by DeArrowPolicy.kt.
export const options = [
  ["daTitles",true,"Sostituisci titoli","Replace titles"],
  ["daCrowd",true,"Usa i titoli della comunità","Use community titles","Se disattivato, formatta solo il titolo di YouTube.","When off, only format YouTube’s title."],
  ["daOriginal",false,"Mostra prima gli originali","Show originals first","Usa il pulsante DeArrow o il menu ⋮ per confrontarli.","Use the DeArrow button or the ⋮ menu to compare."],
  ["daFormat","sentence","Formato del titolo","Title format",null,null,[["none","Disabilitato","Disabled"],["sentence","Frase","Sentence case"],["title","Titolo","Title case"],["words","Ogni Iniziale Maiuscola","Capitalize words"],["lower","Minuscolo","Lowercase"],["first","Prima lettera maiuscola","First letter uppercase"]]],
  ["daFormatOriginal",true,"Formatta titoli originali","Format original titles"],
  ["daFormatCustom",true,"Formatta titoli della comunità","Format community titles"],
  ["daEmoji",true,"Rimuovi emoji","Remove emoji"],
  ["daUntranslated",false,"Usa il titolo non tradotto","Skip translated titles","Se manca un titolo della comunità, cerca quello dell’autore su YouTube.","Ask YouTube for the uploaded title if there is no community title."],
  ["daLines",3,"Righe massime del titolo","Maximum title lines",null,null,[[1,"1","1"],[2,"2","2"],[3,"3","3"],[4,"4","4"],[5,"5","5"],[6,"6","6"]]],
  ["daFallback","random","Senza miniatura della comunità","If no thumbnail was submitted","La scelta casuale è stabile e usa il tempo suggerito da SponsorBlock, se disponibile.","Random frames use SponsorBlock’s suggested time when available.",[["random","Fotogramma casuale","Random frame"],["original","Miniatura originale","Original thumbnail"],["blank","Vuota","Blank"],["start","YouTube · Inizio","YouTube · Start"],["middle","YouTube · Metà","YouTube · Middle"],["end","YouTube · Fine","YouTube · End"]]],
  ["daAvatar",true,"Avatar del canale per le dirette in programma","Channel avatar for upcoming streams"],
  ["daNoAB",true,"Ignora le miniature dei test A/B","Ignore A/B tested thumbnails","Usa la miniatura standard al posto della variante proposta da YouTube.","Prefer the standard image to YouTube’s experiment."],
  ["daHide",true,"Nascondi i dettagli durante il caricamento","Hide details while loading"],
  ["daSaturation",100,"Saturazione miniature","Thumbnail saturation"],
  ["daService","all","Generazione remota delle miniature","Remote thumbnail generation","Il servizio esterno riceve l’ID del video e l’istante scelto. Con «Solo locale» il tuo server cerca un fotogramma a 720p. Se manca, resta la miniatura originale.","The external service receives the video ID and timestamp. In local mode your server looks for a 720p frame or keeps the original thumbnail.",[["all","Su tutte le pagine","All pages"],["lists","Tranne le pagine video","Except watch pages"],["off","Solo locale","Local only"]]],
  ["daCasual",false,"Modalità Casual","Casual mode","Mantieni i titoli originali che la comunità ha apprezzato.","Keep original titles endorsed by the community."],
  ["daCasualThumb",false,"Mantieni anche la miniatura in modalità Casual","Keep thumbnails in casual mode"],
  ["daCasualFormat",true,"Formatta i titoli in modalità Casual","Format casual titles"],
  ["daRemember",true,"Memorizza i voti inviati","Remember submitted votes","Dai precedenza alle tue scelte su questo dispositivo.","Prefer your choices on this device."],
  ["daHover",false,"Mostra originali al passaggio del mouse","Show originals on hover"],
  ["daPrivateVotes",false,"Memorizza anche i voti in incognito","Also remember votes in incognito"],
  ["daAlways",false,"Mostra sempre il pulsante di confronto","Always show the comparison button"],
  ["daDataServer","https://sponsor.ajay.app","Server dati","Data server"],
  ["daThumbServer","https://dearrow-thumb.ajay.app","Server miniature","Thumbnail server"]
];
export const defaults = Object.fromEntries(options.map(([key, value]) => [key, value]));

export function serverAddress(input) {
  const s = String(input).trim().replace(/\/+$/, "");
  if (!/^https:\/\/[a-z0-9.-]+(?::\d{1,5})?(?:\/[\w-]+)*$/i.test(s) || s.length > 300) return null;
  try { return new URL(s).href.replace(/\/$/, ""); } catch { return null; }
}

// The first Alea draw with the video ID as seed. Keep it stable across clients and cache hits.
export function fraction(id) {
  let n = 0xefc8249d;
  const scale = 4294967296;
  function mash(s) {
    for (const c of s) {
      let x = 0.02519603282416938 * (n + c.charCodeAt(0));
      n = x >>> 0;
      x = (x - n) * n;
      n = (x >>> 0) + (x - (x >>> 0)) * scale;
    }
    return (n >>> 0) / scale;
  }
  const first = mash(" ");
  mash(" "); mash(" ");
  const r = (2091639 * ((first - mash(id) + 1) % 1) + 1 / scale) % 1;
  return r > 0.9 ? r - 0.9 : r;
}

const minor = new Set("a an and as at but by for from in of on or the to with di del da al il la le e o per un una con".split(" "));
const acronyms = new Set("AI IA API TV PC USB USA UK EU UE CPU GPU RAM HD VR URL FIFA NBA WWE GTA PS4 PS5 RTX GTA FAQ DNA PDF CEO DJ BBC F1".split(" "));
const emoji = /(?:[#*0-9]\uFE0F?\u20E3|[\u{1F000}-\u{1FAFF}\u2600-\u27BF\uFE0F\u200D])/gu;

export function formatTitle(raw, mode, cleanEmoji, custom = false) {
  const clean = s => (custom ? s.replace(/(^|\s)>(?=\S)/g, "$1") : s).trim();
  let s = raw;
  if (cleanEmoji) s = raw.replace(emoji, " ").replace(/\s+/g, " ").trim() || raw;
  if (mode === "none") return clean(s);
  let start = true;
  return s.replace(/(^|\s)(>?)(\S+)/gu, (_, space, marker, word) => {
    const first = start;
    start = /[.!?:]$/.test(word);
    if (marker && custom) return space + word;
    if (/^(?:https?:|@|#|www\.)/i.test(word)) return space + marker + word;
    const token = word.replace(/^[^\p{L}\d]+|[^\p{L}\d]+$/gu, "");
    if (!token) { start = first; return space + marker + word; }
    let out = word.toLowerCase();
    const cap = str => str.replace(/\p{L}/u, c => c.toUpperCase());
    if (mode === "first") out = first ? cap(word) : word;
    else if (mode !== "lower") {
      if (acronyms.has(token) || /\p{Ll}.*\p{Lu}/u.test(token) || /^[A-Z]+\d/.test(token)) out = word;
      else if (first || mode === "words" || (mode === "title" && !minor.has(token.toLowerCase()))) out = cap(out);
      else if (mode === "sentence" && /\p{Ll}/u.test(token)) out = word;
    }
    return space + marker + out;
  }).trim();
}

export const trusted = x => x && (x.locked === true || (Number.isFinite(x.votes) && x.votes >= 0));
export const categories = ["funny", "creative", "clever", "descriptive", "other"];
export function rememberChoice(previous, change, downvote) {
  const saved = { ...previous };
  for (const field of ["title", "thumbnail"]) {
    const value = change[field];
    if (!value) continue;
    if (!downvote) saved[field] = { ...value, votes: 1 };
    else if (saved[field]?.title === value.title && saved[field]?.timestamp === value.timestamp) delete saved[field];
  }
  return saved;
}

export function pickBranding(b) {
  const t = b?.titles?.[0], th = b?.thumbnails?.[0];
  const title = trusted(t) && !t.original && typeof t.title === "string" ? formatTitle(t.title, "none", false, true) : "";
  const time = trusted(th) && !th.original && Number.isFinite(th.timestamp) && th.timestamp >= 0 ? th.timestamp : null;
  return title || time != null ? { title, time } : null;
}

export function presentation(v, data, s, vote = {}) {
  const title = vote.title ?? data?.titles?.[0];
  const thumb = vote.thumbnail ?? data?.thumbnails?.[0];
  const casual = s.daCasual && data?.casualVotes?.some?.(c => categories.includes(c.id)
    && c.count >= (s.daThresholds?.[c.id] ?? 1) && (!c.title || c.title.toLowerCase() === v.title.trim().toLowerCase()));
  const custom = !!(s.daCrowd && !casual && trusted(title) && !title.original && typeof title.title === "string" && title.title.trim());
  const raw = custom ? title.title : v.uploaded || v.title;
  const format = custom ? s.daFormatCustom : s.daFormatOriginal && (!casual || s.daCasualFormat);
  const text = s.daTitles ? formatTitle(raw, format ? s.daFormat : "none", format && s.daEmoji, custom) || v.title : v.title;
  const result = { text, custom, kind: "original" };
  if (!s.dearrowThumbs || v.short || (casual && s.daCasualThumb)) return result;
  if (trusted(thumb)) {
    if (!thumb.original && Number.isFinite(thumb.timestamp) && thumb.timestamp >= 0 && !v.live)
      return { ...result, kind: "community", time: thumb.timestamp };
    return result;
  }
  if (s.daFallback === "blank") return { ...result, kind: "blank" };
  if (v.upcoming || v.live) return s.daAvatar && s.daFallback !== "original" && v.avatar ? { ...result, kind: "avatar" } : result;
  if (s.daFallback !== "random") return { ...result, kind: s.daFallback };
  const duration = data?.videoDuration > 0 ? data.videoDuration : v.len;
  // SponsorBlock's fraction already excludes marked segments. Unknown IDs have no segment record.
  const f = Number.isFinite(data?.randomTime) && data.randomTime >= 0 && data.randomTime < 1 ? data.randomTime : fraction(v.id);
  if (!(duration > 0 && duration < 1000000)) return result;
  return { ...result, kind: "random", time: duration * f, duration };
}
