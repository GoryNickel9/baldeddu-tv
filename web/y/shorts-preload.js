import { dashSource } from "./dash-capabilities.js";

// Match Shaka's maxHeight rule for portrait video. Track.height itself isn't rotated.
export const shortResolution = (track) => Math.min(track.width || Infinity, track.height);

// The largest bitrate can belong to a lower resolution (e.g. H.264 vs AV1).
// Work on the playable variants Shaka has already filtered for this browser.
// Leave audio and codec selection at the chosen resolution to its ABR manager.
export function shortVariants(variants, limit) {
  const size = (v) => v.video ? shortResolution(v.video) : 0;
  let best = 0;
  for (const v of variants) {
    const n = size(v);
    if (n > best && n <= limit) best = n;
  }
  return best ? variants.filter((v) => size(v) === best) : variants;
}

function preloadFactory(factory, limit) {
  return () => {
    const abr = factory();
    const set = abr.setVariants.bind(abr);
    abr.setVariants = (variants) => set(shortVariants(variants, limit));
    return abr;
  };
}

// Time in milliseconds. Use observed media readiness even when the browser
// doesn't expose a Network Information API (including some Brave profiles).
const QUICK_SWIPE = 2500;
const IDLE = 4500;
const FAST_PRELOAD = 1800;
const SLOW_PRELOAD = 3200;
const RECOVERY = 15000;
const MAX_PENDING = 2;
export const MAX_SHORTS_AHEAD = 10;

export class ShortLookahead {
  constructor() {
    this.index = -1;
    this.last = -Infinity;
    this.streak = 0;
    this.fastUntil = 0;
    this.slowUntil = 0;
  }

  visit(index, now) {
    // Do not fetch the same slow Short every 15 seconds while the viewer is idle.
    if (now >= this.slowUntil) this.slowUntil = 0;
    const forward = this.index >= 0 && index > this.index;
    this.streak = forward && now - this.last <= QUICK_SWIPE && now >= this.slowUntil
      ? Math.min(MAX_SHORTS_AHEAD - 1, this.streak + 1) : 0;
    this.last = now;
    this.index = index;
  }

  slow(now) {
    this.streak = 0;
    this.fastUntil = 0;
    this.slowUntil = now + RECOVERY;
  }

  sample(ms, now) {
    if (ms >= SLOW_PRELOAD) this.slow(now);
    else this.fastUntil = ms <= FAST_PRELOAD ? now + RECOVERY : 0;
  }

  depth(now, connection, disabled = false) {
    if (disabled || connection?.saveData) return 0;
    if (this.slowUntil || ["slow-2g", "2g", "3g"].includes(connection?.effectiveType) ||
        (connection?.downlink > 0 && connection.downlink < 2)) return 1;
    if (now >= this.fastUntil || now - this.last >= IDLE || this.streak < 2) return 2;
    // Grow one slot at a time, keeping burst concurrency independent of depth.
    return Math.min(MAX_SHORTS_AHEAD, this.streak + 1);
  }
}

const release = (manager) => { if (manager) manager.destroy().catch(() => {}); };

// Each PreloadManager belongs to the existing Shaka player. Once handed to load(), Shaka
// takes ownership. Never start a second player or record a view for an upcoming Short.
export class ShortPreloads {
  constructor(videoInfo, sample, outcome) {
    this.outcome = outcome;
    this.videoInfo = videoInfo;
    this.sample = sample;
    this.entries = new Map();
    this.running = false;
  }

  retain(ids, sp, limit) {
    this.running = false;   // resume queued requests only once the visible Short is playing
    for (const [id, entry] of this.entries) {
      if (!ids.includes(id) || (sp && (entry.sp !== sp || entry.limit !== limit))) {
        this.entries.delete(id);
        clearTimeout(entry.timer);
        if (entry.manager) this.outcome?.(false);
        release(entry.manager);
      }
    }
  }

  clear() { this.retain([]); }

  take(id, sp, limit, allowPending = false) {
    const entry = this.entries.get(id);
    if (!entry) return null;
    this.entries.delete(id);
    clearTimeout(entry.timer);
    // Shorts skip unfinished swipes. A regular video may adopt the handle
    // created on pointerdown instead of starting the same manifest twice.
    const pending = allowPending && entry.state === "loading" && entry.manager;
    if ((!pending && entry.state !== "ready") || entry.sp !== sp || entry.limit !== limit) {
      if (entry.manager) this.outcome?.(false);
      release(entry.manager);
      return null;
    }
    if (pending) entry.manager.configure?.("abrFactory", entry.baseFactory);
    return entry.manager || null;
  }

  warm(sp, ids, limit, depth = 2, language = "") {
    const next = [...new Set(ids)].slice(0, Math.max(0, Math.min(depth, MAX_SHORTS_AHEAD)));
    if (language !== this.language) {
      this.clear();
      this.language = language;
    }
    this.retain(next, sp, limit);
    if (!sp?.preload) return;
    this.running = true;
    for (const id of next) {
      if (this.entries.has(id)) continue;
      this.entries.set(id, { sp, limit, language, state: "queued" });
    }
    this.pump();
  }

  // Even a full ten-item queue should use at most two preparations at once.
  pump() {
    if (!this.running) return;
    let available = MAX_PENDING;
    for (const entry of this.entries.values()) if (entry.state === "loading") available--;
    for (const [id, entry] of this.entries) {
      if (available < 1) return;
      if (entry.state !== "queued") continue;
      entry.state = "loading";
      available--;
      this.prepare(id, entry);
    }
  }

  async prepare(id, entry) {
    const current = () => this.entries.get(id) === entry;
    const began = performance.now();
    entry.timer = setTimeout(() => {
      if (!current()) return;
      // Keep a marker until the next swipe. A depth change can call warm()
      // synchronously and would otherwise restart the same timed-out request.
      this.entries.set(id, { sp: entry.sp, limit: entry.limit, state: "expired" });
      if (entry.manager) this.outcome?.(false);
      release(entry.manager);
      this.sample?.(SLOW_PRELOAD);
      this.pump();
    }, SLOW_PRELOAD);
    try {
      const info = await this.videoInfo(id);
      if (!current()) return;
      if (!info?.adaptiveFormats?.length || info.liveNow) {
        this.entries.delete(id);
        return;
      }
      const cfg = entry.sp.getConfiguration();
      // Keep TubeHaus's high initial estimate even on browsers that provide a low
      // rounded network estimate. A lower preload would be discarded at playback.
      cfg.preferredAudioLanguage = entry.language;
      cfg.abr.useNetworkInformation = false;
      cfg.abr.restrictions.maxHeight = entry.limit;
      const baseFactory = cfg.abrFactory;
      cfg.abrFactory = preloadFactory(baseFactory, entry.limit);
      // A single media segment per track plus initialization. Do not copy the full
      // playback buffer or the player's six-segment lookahead for each upcoming video.
      cfg.streaming.segmentPrefetchLimit = 1;
      const manager = await entry.sp.preload(dashSource(id, info, entry.limit), 0, "application/dash+xml", cfg);
      if (!manager) {
        if (current()) this.entries.delete(id);
        return;
      }
      if (!current()) {
        this.outcome?.(false);
        release(manager);
        return;
      }
      entry.manager = manager;
      entry.baseFactory = baseFactory;
      await manager.waitForFinish();
      if (!current()) return;
      // load() inherits this config. Use the normal ABR factory once selection is complete.
      manager.configure?.("abrFactory", baseFactory);
      entry.state = "ready";
      this.sample?.(performance.now() - began);
    } catch {
      // A skipped or unavailable video must not disrupt the playing one.
      if (current()) {
        this.entries.delete(id);
        if (entry.manager) this.outcome?.(false);
        release(entry.manager);
      }
    } finally {
      clearTimeout(entry.timer);
      this.pump();
    }
  }
}
