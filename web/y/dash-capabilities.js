// Firefox checks clear audio and video independently, then ANDs their results:
// dom/media/mediacapabilities/MediaCapabilities.cpp, CreateNonWebRTCDecodingInfo.
// Shaka asks about every audio/video pairing. Reuse each exact track's result
// instead of constructing the same video decoder for every dubbed audio track.
// Keep all formats/languages. DRM, file playback and other browsers are untouched.

export function createDecodingInfo(query, limit = 256) {
  const cache = new Map();
  function track(config) {
    const key = JSON.stringify(config);
    if (cache.has(key)) return cache.get(key);
    const pending = Promise.resolve().then(() => query(config));
    cache.set(key, pending);
    if (cache.size > limit) cache.delete(cache.keys().next().value);
    pending.catch(() => { if (cache.get(key) === pending) cache.delete(key); });
    return pending;
  }
  return async (config) => {
    // Only the documented clear MediaSource audio/video configurations. Unknown
    // top-level options must go to Firefox together, without guessing semantics.
    if (!config || config.type !== "media-source" || !config.audio || !config.video ||
        Object.keys(config).some((k) => !["type", "audio", "video"].includes(k))) return query(config);
    const { audio, video, ...common } = config;
    const [a, v] = await Promise.all([
      track({ ...common, audio }), track({ ...common, video }),
    ]);
    const supported = a.supported && v.supported;
    return {
      supported,
      smooth: supported && a.smooth && v.smooth,
      powerEfficient: supported && a.powerEfficient && v.powerEfficient,
      keySystemAccess: null,
      configuration: config,
    };
  };
}

// This hint applies to one request only. The server verifies that the same
// indexed track is still present before omitting optional AVC probes.
export function dashSource(id, info, limit) {
  const url = `/api/p/dash/${id}.mpd`;
  const mse = globalThis.window?.MediaSource || globalThis.window?.ManagedMediaSource;
  if (!mse?.isTypeSupported) return url;
  for (const f of info.adaptiveFormats || []) {
    if (!f?.url || !f.init || !f.index || !/^\d+$/.test(f.itag)) continue;
    if (!/^video\/(mp4|webm);\s*codecs="(?:av01|vp09|vp9)(?:\.[\w.]+)?"/i.test(f.type)) continue;
    if (f.type.includes("vp9.2") || JSON.stringify(f.colorInfo || {}).includes("BT2020")) continue;
    const [w, h] = (f.size || "").split("x").map(Number);
    if (Number.isFinite(limit) && !(w > 0 && h > 0 && Math.min(w, h) <= limit)) continue;
    try {
      if (mse.isTypeSupported(f.type)) return `${url}?ready=${f.itag}`;
    } catch { /* No reliable support signal for this track. */ }
  }
  return url;
}

export function needsCodecRetry(error) {
  // Shaka RESTRICTIONS_CANNOT_BE_MET, CONTENT_UNSUPPORTED_BY_BROWSER, NO_VARIANTS.
  return [4012, 4032, 4036].includes(error?.code);
}

let installed = false;
export function installDashCapabilities() {
  if (installed || !/Firefox\//.test(navigator.userAgent) || /Android/.test(navigator.userAgent) ||
      !navigator.mediaCapabilities?.decodingInfo) return;
  const capabilities = navigator.mediaCapabilities;
  const query = capabilities.decodingInfo.bind(capabilities);
  try {
    capabilities.decodingInfo = createDecodingInfo(query);
    installed = true;
  } catch { /* A browser that forbids wrapping the method keeps its own path. */ }
}
