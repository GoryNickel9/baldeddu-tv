// Events join the existing consent-checked statistics batch. Never include a URL or video ID.
const MAX_MS = 3600000;
export function playbackMethod(info, native, file) {
  if (file?.startsWith("/api/p/yt/saved/")) return "local";
  if (file) return "direct";
  if (native || (info.liveNow && info.hlsUrl)) return "hls";
  const urls = info.adaptiveFormats || [];
  if (info.client === "WEB_SABR" || urls.some(f => f.url?.includes("/companion/sabr"))) return "sabr";
  return info.client || urls.some(f => f.url) ? "direct" : "unknown";
}

export class PlaybackMetrics {
  constructor(video, report, clock = () => performance.now()) {
    this.report = report;
    this.clock = clock;
    this.video = video;
    this.reset();
    video.addEventListener("playing", () => this.playing());
    video.addEventListener("waiting", () => {
      if (this.started && !video.paused && !video.seeking && !video.ended && this.wait == null)
        this.wait = clock();
    });
    for (const event of ["seeking", "pause", "ended", "error", "emptied"])
      video.addEventListener(event, () => { this.wait = null; });
  }

  reset() {
    this.format = this.wait = null;
    this.started = false;
  }

  arm(format, method, since) {
    this.reset();
    this.since = since;
    this.format = format;
    this.method = method;
  }

  // A blocked autoplay may wait minutes for a manual click. Exclude that start.
  cancelStart() {
    if (!this.started) this.since = null;
  }

  playing() {
    if (!this.format || this.video.paused || this.video.seeking) return;
    const event = this.started ? "stall" : "start";
    const from = this.started ? this.wait : this.since;
    this.wait = null;
    this.started = true;
    if (from == null) return;
    const ms = Math.round(this.clock() - from);
    if (!Number.isFinite(ms) || ms < 0 || ms > MAX_MS || (event === "stall" && !ms)) return;
    const data = { kind: "performance", format: this.format, event, ms };
    if (event === "start") data.method = this.method;
    this.report(data);
  }
}
