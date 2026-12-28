// Only retry the standard local thumbnail. DeArrow owns its custom sources.
// The query bypasses cached failures and bounds attempts even across DOM moves.
const standard = /^\/vi\/([\w-]{11})\/(hq|mq)default\.jpg(?:\?retry=([12]))?$/;

export function retryThumbnail(img) {
  const src = img.getAttribute("src");
  const match = standard.exec(src);
  if (!match || !img.isConnected || img.hidden) return;
  const [, id, size, attempt] = match;
  if (attempt === "2") return;
  const next = attempt ? (size === "hq" ? "mq" : "hq") : size;
  // Stagger the retries when a full row failed together.
  setTimeout(() => {
    if (img.isConnected && !img.hidden && img.getAttribute("src") === src && !img.naturalWidth) {
      img.src = `/vi/${id}/${next}default.jpg?retry=${attempt ? 2 : 1}`;
    }
  }, (attempt ? 1600 : 350) + Math.random() * 300);
}
