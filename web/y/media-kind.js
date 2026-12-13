// A duration filter is a search hint, not a Shorts marker. A music video
// watched on YouTube is also distinct from a track played in YouTube Music.
const shortsUrl = /^(?:(?:https?:)?\/\/(?:[\w-]+\.)?youtube\.com)?\/shorts\/[\w-]{11}(?:[/?#]|$)/i;
const musicUrl = /^(?:https?:)?\/\/music\.youtube\.com\//i;
const taggedShort = /#(?:youtube|yt)?shorts?(?![\p{L}\p{N}_])/iu;

export function mediaKind(v) {
  if (!v) return "video";
  const url = v.titleUrl || v.url || v.webpage_url || "";
  if (v.music === true || v.isMusic === true || v.kind === "music" || musicUrl.test(url)) return "music";
  if (v.short === true || v.isShort === true || v.isShorts === true ||
      v.type === "shortVideo" || v.kind === "short" || v.kind === "shorts" ||
      shortsUrl.test(url) || taggedShort.test(v.title || "")) return "shorts";
  return "video";
}

// Only legacy library entries and imported history can carry an audio-only marker.
export const isVideoItem = v => mediaKind(v) !== "music";
export const isShortVideo = v => mediaKind(v) === "shorts";
export const isRegularVideo = v => mediaKind(v) === "video";

// Only send positive markers. Sparse responses must never clear a known format.
export function mediaFlags(v) {
  const kind = mediaKind(v);
  return kind === "shorts" ? {short: true} : kind === "music" ? {music: true} : {};
}
