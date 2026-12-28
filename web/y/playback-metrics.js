// Events join the existing consent-checked statistics batch. Never include a URL or video ID.
const MAX_MS = 3600000;

// Never pass Shaka's raw data array to logging or analytics. It can contain
// a signed URL, response text and headers. Only recognize an explicit 1xxx marker.
export function edgeCode(body) {
  if (typeof body !== "string") return;
  const match = /(?:\berror(?:\s+code)?\s*:?\s*|class=["']cf-error-code["']>\s*)(1\d{3})\b/i.exec(body.slice(0, 16384));
  return match ? Number(match[1]) : undefined;
}

export function startupDiagnostic(attempt, err) {
  const result = { phase: attempt.phase };
  if (attempt.cacheAge != null) result.cacheAge = attempt.cacheAge;
  const code = err?.code;
  if (Number.isInteger(code) && code >= 1000 && code <= 9999) result.shaka = code;
  const status = code === 1001 ? err.data?.[1] : err?.status;
  if (Number.isInteger(status) && status >= 400 && status <= 599) result.http = status;
  if (status === 530) {
    const edge = err.edge ?? edgeCode(err.data?.[2]);
    if (Number.isInteger(edge) && edge >= 1000 && edge < 2000) result.edge = edge;
  }
  // Network errors can arrive after load() resolved, while waiting for play().
  if ([1001, 1002, 1003].includes(code) && typeof err.data?.[0] === "string") {
    const path = err.data[0].split("?")[0];
    if (attempt.dashPath && path.endsWith(attempt.dashPath)) result.phase = "manifest";
    else if (/\/companion\/(videoplayback|sabr)$/.test(path)) result.phase = "segment";
  }
  return result;
}

export function diagnosticLabel(detail, lang) {
  const phases = lang === "it"
    ? { metadata: "Metadati", setup: "Preparazione", native: "Player nativo", preload: "Precaricamento",
        manifest: "Manifest", tracks: "Tracce", segment: "Segmento", play: "Riproduzione" }
    : { metadata: "Metadata", setup: "Setup", native: "Native player", preload: "Preload",
        manifest: "Manifest", tracks: "Tracks", segment: "Segment", play: "Playback" };
  const labels = [phases[detail.phase]];
  if (detail.timeout) labels.push("Timeout");
  if (detail.shaka) labels.push("Shaka " + detail.shaka);
  if (detail.http) labels.push("HTTP " + detail.http);
  if (detail.edge) labels.push("Cloudflare " + detail.edge);
  if (detail.cacheAge != null) labels.push(detail.cacheAge === "miss" ? "Cache miss" : "Cache " + detail.cacheAge + " s");
  return labels.join(" · ");
}

// Shaka passes the same context to both filters. Never retain a URI or
// attribute a prefetch, an initialization range or a previous slide to a start.
export function observeDash(engine, types, current, clock = () => performance.now()) {
  const requests = new WeakMap();
  engine.registerRequestFilter((type, req, ctx) => {
    const attempt = current();
    if (!attempt?.dashPath || !ctx || ctx.isPreload) return;
    let phase;
    if (type === types.RequestType.MANIFEST) {
      try {
        if (new URL(req.uris[0], location.href).pathname !== attempt.dashPath) return;
      } catch { return; }
      phase = "manifest";
      attempt.phase = phase;
      delete attempt.cacheAge;
      attempt.manifestRequest = (attempt.manifestRequest || 0) + 1;
    } else if (type === types.RequestType.SEGMENT && ctx.type === types.AdvancedRequestType.MEDIA_SEGMENT &&
               ctx.stream?.type === "video" && attempt.timings?.manifest != null) {
      phase = "segment";
    } else return;
    if (phase === "manifest" || attempt.timings[phase] == null)
      requests.set(ctx, { attempt, phase, start: clock(), manifest: attempt.manifestRequest });
  });
  engine.registerResponseFilter((type, response, ctx) => {
    const request = requests.get(ctx);
    if (!request || request.attempt !== current() || request.manifest !== request.attempt.manifestRequest) return;
    const { attempt, phase, start } = request;
    if (phase === "manifest") {
      const age = response.headers?.["x-video-cache-age"] ?? response.headers?.["X-Video-Cache-Age"];
      if (age === "miss") attempt.cacheAge = age;
      else if (/^\d{1,4}$/.test(age) && Number(age) < 7200) attempt.cacheAge = Number(age);
      attempt.phase = "tracks";
    }
    if (attempt.timings) attempt.timings[phase] ??= clock() - start;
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
    this.cacheAge = undefined;
    this.started = false;
  }

  clearFrame() {
    clearTimeout(this.frameTimer);
    if (this.frameHandle != null) this.video.cancelVideoFrameCallback?.(this.frameHandle);
    this.frameHandle = this.frameTimer = this.timings = null;
  }

  arm(format, method, since, timings, cacheAge) {
    this.reset();
    this.since = since;
    this.format = format;
    this.method = method;
    this.cacheAge = cacheAge;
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

  failure(format, method, since, timeout, diagnostic) {
    const ms = Math.round(this.clock() - since);
    if (!Number.isFinite(ms) || ms < 0 || ms > MAX_MS) return;
    const data = { kind: "performance", format, event: timeout ? "timeout" : "failed", ms, method };
    if (diagnostic) data.diagnostic = diagnostic;
    this.report(data);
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
    if (event === "start" && this.cacheAge != null) data.diagnostic = { cacheAge: this.cacheAge };
    this.report(data);
    if (event === "start" && this.timings) {
      if (this.frameHandle == null) this.sendTimings();
      else this.frameTimer = setTimeout(() => this.sendTimings(), 1000);
    }
  }
}
