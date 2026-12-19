import { APP_VERSION } from "./app-version.js";

// The private ID is local to this browser. Generate it only after the user confirms.
export function contributorId(storage) {
  const key = "yt.sponsor.identity";
  let id = storage.getItem(key);
  if (!/^[a-f0-9]{64}$/.test(id)) {
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    id = Array.from(bytes, b => b.toString(16).padStart(2, "0")).join("");
    storage.setItem(key, id);
  }
  return id;
}

export function sponsorReport(videoID, duration, draft, categories) {
  const seconds = value => /^\d+(?:[.,]\d+)?$/.test(value.trim()) ? Number(value.replace(",", ".")) : NaN;
  const start = seconds(draft.start), end = seconds(draft.end);
  if (!/^[\w-]{11}$/.test(videoID) || !Object.hasOwn(categories, draft.category) ||
      !Number.isFinite(duration) || !(start >= 0 && start < end && end <= duration)) return null;
  return { videoID, videoDuration: duration, userAgent: `BaldedduTV/${APP_VERSION}`,
    segments: [{ category: draft.category, actionType: "skip", segment: [start, end] }] };
}
