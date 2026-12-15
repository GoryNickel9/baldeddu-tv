// Events join the existing consent-checked statistics batch. Never include a URL or video ID.
const MAX_MS = 3600000;

// Shaka passes the same context to both filters. Never retain a URI or
// attribute a prefetch, an initialization range or a previous slide to a start.
export function observeDash(engine, types, current, clock = () => performance.now()) {
  const requests = new WeakMap();
  engine.registerRequestFilter((type, req, ctx) => {
    const attempt = current();
    if (!attempt?.timings || !attempt.dashPath || !ctx || ctx.isPreload) return;
    let phase;
    if (type === types.RequestType.MANIFEST) {
      try {
        if (new URL(req.uris[0], location.href).pathname !== attempt.dashPath) return;
      } catch { return; }
      phase = "manifest";
    } else if (type === types.RequestType.SEGMENT && ctx.type === types.AdvancedRequestType.MEDIA_SEGMENT &&
               ctx.stream?.type === "video" && attempt.timings.manifest != null) {
      phase = "segment";
    } else return;
    if (attempt.timings[phase] == null) requests.set(ctx, { attempt, phase, start: clock() });
  });
  engine.registerResponseFilter((type, response, ctx) => {
    const request = requests.get(ctx);
    if (!request || request.attempt !== current()) return;
    const { attempt, phase, start } = request;
    attempt.timings[phase] ??= clock() - start;
  });
}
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
    this.clearFrame();
    this.format = this.wait = null;
    this.started = false;
  }

  clearFrame() {
    clearTimeout(this.frameTimer);
    if (this.frameHandle != null) this.video.cancelVideoFrameCallback?.(this.frameHandle);
    this.frameHandle = this.frameTimer = this.timings = null;
  }

  arm(format, method, since, timings) {
    this.reset();
    this.since = since;
    this.format = format;
    this.method = method;
    if (!timings) return;
    this.timings = timings;
    const play = this.clock();
    if (this.video.requestVideoFrameCallback) {
      this.frameHandle = this.video.requestVideoFrameCallback((now, frame) => {
        if (this.timings !== timings) return;
        this.frameHandle = null;
        const shown = frame?.presentationTime ?? now;
        if (shown >= play) {
          timings.playFrame = shown - play;
          timings.firstFrame = shown - since;
        }
        if (this.started) this.sendTimings();
      });
    }
  }

  sendTimings() {
    const timings = {};
    for (const [phase, value] of Object.entries(this.timings || {})) {
      if (Number.isFinite(value) && value >= 0 && value <= MAX_MS) timings[phase] = Math.round(value);
    }
    this.clearFrame();
    if (Object.keys(timings).length) this.report({
      kind: "performance", format: this.format, event: "timings", method: this.method, timings,
    });
  }

  // A blocked autoplay may wait minutes for a manual click. Exclude that start.
  cancelStart() {
    if (!this.started) {
      this.since = null;
      this.clearFrame();
    }
  }

  failure(format, method, since, timeout) {
    const ms = Math.round(this.clock() - since);
    if (!Number.isFinite(ms) || ms < 0 || ms > MAX_MS) return;
    this.report({ kind: "performance", format, event: timeout ? "timeout" : "failed", ms, method });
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
    const data = { kind: "performance", format: this.format, event, ms, method: this.method };
    this.report(data);
    if (event === "start" && this.timings) {
      if (this.frameHandle == null) this.sendTimings();
      else this.frameTimer = setTimeout(() => this.sendTimings(), 1000);
    }
  }
}
