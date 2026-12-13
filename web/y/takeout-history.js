// Keep the newest detailed entries. Older Takeout views only need an ID for Home.
// Pack fixed-width IDs to avoid sending large HTML pages or an array of metadata.
const DETAILS = 20000;
const videoUrl = /^https?:\/\/(?:(?:www|music|m)\.)?youtube\.com\/(?:watch\?(?:[^&#]*&)*?v=([\w-]{11})(?:[&#]|$)|shorts\/([\w-]{11})(?:[/?#]|$))/i;
const compactUrl = /^https?:\/\/youtu\.be\/([\w-]{11})(?:[/?#]|$)/i;
const musicUrl = /^https?:\/\/music\.youtube\.com\//i;
const musicProduct = value => typeof value === "string" && value.trim().toLowerCase() === "youtube music";

export function takeoutPayload(text, extend) {
  const ids = new Set(), details = [];
  let firstTrack;
  const add = (url, entry, fromMusic) => {
    const match = videoUrl.exec(url) || compactUrl.exec(url);
    if (!match) return;
    const id = match[1] || match[2];
    if (extend) ids.add(id);
    if (fromMusic || musicUrl.test(url)) firstTrack ||= id;
    else if (details.length < DETAILS) details.push(entry);
  };
  const payload = html => {
    // The parser still needs one valid Takeout entry to accept an all-Music
    // index. Retain its origin even when the HTML heading was the only clue.
    let small;
    if (details.length) small = html ? "<html><body>" + details.join(" ") + "</body></html>" : JSON.stringify(details);
    else if (firstTrack) small = JSON.stringify([{titleUrl: "https://music.youtube.com/watch?v=" + firstTrack}]);
    else return { text };
    return ids.size ? { text: small, takeoutIds: [...ids].join("") } : { text: small };
  };
  if (/^\s*\[/.test(text)) {
    try {
      const a = JSON.parse(text);
      if (Array.isArray(a) && (a[0]?.titleUrl !== undefined || a[0]?.header !== undefined)) {
        for (const v of a) {
          if (!extend && details.length >= DETAILS) break;
          if (v?.titleUrl) add(v.titleUrl, v, v.music === true || v.isMusic === true || v.kind === "music" ||
            musicProduct(v.header) || (Array.isArray(v.products) && v.products.some(musicProduct)));
        }
        return payload(false);
      }
    } catch { }
    return { text };
  }
  if (!/^[\s\u0085]*</.test(text) || !text.includes('<div class="content-cell')) return { text };
  let pos = 0;
  while (extend || details.length < DETAILS) {
    const i = text.indexOf('<div class="content-cell', pos);
    if (i < 0) break;
    const k = text.indexOf("</div>", i);
    if (k < 0) break;
    const preceding = text.slice(Math.max(pos, i - 2048), i);
    const head = preceding.lastIndexOf('<div class="header-cell');
    const music = head >= 0 && /\bYouTube\s+Music\b/i.test(preceding.slice(head).split("</div>", 1)[0].replace(/<[^>]*>/g, ""));
    pos = k + 6;
    const cell = text.slice(i, pos);
    const link = cell.match(/href="([^"]+)"/)?.[1];
    if (link) add(link.replaceAll("&amp;", "&"), cell, music);
  }
  return payload(true);
}
