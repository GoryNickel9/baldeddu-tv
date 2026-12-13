// The standard page is always available as a fallback. Only cache public player
// metadata, never a user's identity, cookies or the answer to a video request.
const HOUR = 3600_000;

export function playerOptions({ warm, request, clock = Date.now }) {
  let preload = false, rapid = false, metadata, next = 0, pending;
  const counts = { warmed: 0, warmErrors: 0, fast: 0, fallback: 0, standard: 0 };
  function learn(html) {
    const js = html.match(/"(?:PLAYER_JS_URL|jsUrl)":"([^"]+)"/)?.[1];
    const sts = Number(html.match(/"STS":(\d+)/)?.[1]);
    const ver = html.match(/"INNERTUBE_CLIENT_VERSION":"([^"]+)"/)?.[1];
    if (js && sts && ver) metadata = { js, sts, ver, until: clock() + HOUR };
    return js;
  }
  function configure({ warm: w, fast }) {
    preload = w === true;
    rapid = fast === true;
    if (!preload) next = 0;
    if (preload && !pending && clock() >= next) {
      next = clock() + HOUR;
      pending = Promise.resolve().then(() => warm(learn))
        .then(() => { counts.warmed++; })
        .catch(() => { counts.warmErrors++; next = clock() + 300_000; })
        .finally(() => { pending = null; });
    }
    return { ...counts, warmEnabled: preload, fastEnabled: rapid };
  }
  async function prepare(vid, hl, gl, standard) {
    const config = metadata;
    if (rapid && config && config.until > clock()) {
      try {
        const result = await request(vid, hl, gl, config);
        if (result?.formats?.size) {
          counts.fast++;
          return result;
        }
      } catch { /* A slow, invalid or incompatible response falls back once. */ }
      counts.fallback++;
      if (metadata === config) metadata = undefined;
    }
    counts.standard++;
    return standard(learn);
  }
  return { configure, prepare, settled: () => pending };
}

export async function fetchPlayer(vid, hl, gl, config, agent, fetcher = fetch) {
  const { ver, sts } = config;
  const response = await fetcher("https://www.youtube.com/youtubei/v1/player?prettyPrint=false", {
    method: "POST", signal: AbortSignal.timeout(2500),
    headers: { "User-Agent": agent, "Content-Type": "application/json", "X-Youtube-Client-Name": "1",
      "X-Youtube-Client-Version": ver, "Accept-Language": hl + ",en;q=0.8" },
    body: JSON.stringify({ videoId: vid, context: { client: {
      clientName: "WEB", clientVersion: ver, platform: "DESKTOP", userAgent: agent, hl, gl,
    } }, playbackContext: { contentPlaybackContext: { signatureTimestamp: sts } } }),
  });
  if (!response.ok) return null;
  const d = await response.json();
  const sd = d?.streamingData;
  const ustreamer = d?.playerConfig?.mediaCommonConfig?.mediaUstreamerRequestConfig?.videoPlaybackUstreamerConfig;
  if (d?.videoDetails?.videoId !== vid || d.playabilityStatus?.status !== "OK" ||
      !sd?.serverAbrStreamingUrl || !ustreamer || !Array.isArray(sd.adaptiveFormats) ||
      !["audio/", "video/"].every(type => sd.adaptiveFormats.some(f => f.itag && f.mimeType?.startsWith(type))) ||
      d.videoDetails.isLive || d.videoDetails.isUpcoming) return null;
  return { d, sd, ustreamer };
}
