package app.tubehaus.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.ColorMatrix
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.tubehaus.engine.*
import app.tubehaus.rec.Lengths
import coil3.compose.AsyncImage
import coil3.compose.AsyncImagePainter
import coil3.compose.rememberAsyncImagePainter
import coil3.compose.LocalPlatformContext
import coil3.request.ImageRequest
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit

private val hdFrameGate = Semaphore(2)
private val deviceFrameGate = Semaphore(1)
private val titleGate = Semaphore(3)
private val uploadedTitles = Sys.concurrentMap<String, String>()

internal fun AppState.flipArrow(id: String) {
    if (arrowFlips.remove(id) == null) arrowFlips[id] = true
}

@Composable
internal fun arrowLines(app: AppState): Int {
    val s by app.store.settings.state.collectAsState()
    return if (s.dearrow && s.arrow.titles) s.arrow.lines.coerceIn(1, 6) else 2
}

@Composable
private fun resolveArrow(v: Video, app: AppState, image: Boolean): ArrowPolicy.Display? {
    val s by app.store.settings.state.collectAsState()
    val a = s.arrow
    val rule = a.channels[v.channelId]
    if (!s.dearrow || rule == "off" || (a.original xor (app.arrowFlips[v.id] == true))) return null
    if (image && (!s.dearrowThumbs || rule == "titles" || v.short)) return null
    if (!image && (!a.titles || rule == "thumbs")) return null
    val host = a.host()
    val rev = app.arrowRevision[v.id]
    val fetch = image || a.crowd || a.casual
    val votes by app.store.arrowVotes.state.collectAsState()
    val incognito by app.store.incognito.collectAsState()
    val saved = votes["$host/${v.id}"].takeIf { a.keepVotes(incognito) }
    var data by remember(v.id, host, rev) { mutableStateOf(DeArrow.cached(v.id, host)) }
    var loading by remember(v.id, host, rev, fetch) { mutableStateOf(fetch && data == null) }
    LaunchedEffect(v.id, host, rev, fetch) {
        if (fetch) data = DeArrow.suggestions(v.id, host)
        loading = false
    }
    if (loading && a.hide) {
        LaunchedEffect(v.id, host, rev, fetch) { delay(1600); loading = false }
        return ArrowPolicy.Display(" ", "pending")
    }
    if (image && loading) return null
    val video = if (image && v.lengthSec <= 0) v.copy(lengthSec = Lengths.of(v)) else v
    val result = remember(video, data, a, saved) { ArrowPolicy.resolve(video, data, a, saved) }
    if (image || !a.untranslated || result.custom || loading) return result
    var uploaded by remember(v.id) { mutableStateOf(uploadedTitles[v.id]) }
    LaunchedEffect(v.id) {
        if (uploaded == null) try {
            val value = titleGate.withPermit {
                parse(Net.get("https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=${v.id}")).at("title").str
            }
            if (!value.isNullOrBlank()) {
                if (uploadedTitles.size >= 1000) uploadedTitles.clear()
                uploadedTitles[v.id] = value
                uploaded = value
            }
        } catch (e: CancellationException) { throw e } catch (_: Exception) { /* keep list title */ }
    }
    return uploaded?.let { ArrowPolicy.resolve(v, data, a, saved, it) } ?: result
}

@Composable
fun titleOf(v: Video, app: AppState): String {
    val title = resolveArrow(v, app, false)?.title ?: v.title
    if (title.isNotBlank() && title != v.title) LaunchedEffect(v.id) { app.accountActivity.arrow(v.id, "titles") }
    return translatedTitle(app, title)
}

/** A hidden original never becomes the fallback, including channel rules, manual flips and A/B thumbnails. */
internal fun ArrowPolicy.Display.isReplacement(): Boolean = when (kind) {
    "avatar", "start", "middle", "end" -> true
    "community", "random" -> time != null && time.isFinite() && time >= 0
    else -> false
}

@Composable
internal fun ArrowOnlyThumb(v: Video, app: AppState, modifier: Modifier) {
    val s by app.store.settings.state.collectAsState()
    if (!s.hideThumbs) return
    val d = resolveArrow(v, app, true)?.takeIf { it.isReplacement() } ?: return
    ArrowContent(v, app, s, d, modifier)
}

@Composable
internal fun BoxScope.DeArrowFrame(v: Video, app: AppState, hovered: Boolean = false) {
    val s by app.store.settings.state.collectAsState()
    val a = s.arrow
    if (!s.dearrow || a.channels[v.channelId] == "off" || v.short) return
    if (s.hideThumbs) {
        ArrowOnlyThumb(v, app, Modifier.fillMaxSize())
        return
    }
    val original = a.original xor (app.arrowFlips[v.id] == true)
    val d = resolveArrow(v, app, true)
    if (d != null && !(a.hover && hovered)) ArrowContent(v, app, s, d, Modifier.fillMaxSize())
    if (!app.platform.tv && (a.always || original || hovered || a.original) && !(hovered && a.hover)) {
        Text(if (original) "DeArrow" else daText("Originale", "Original"),
            color = Color.White, fontSize = 12.sp,
            modifier = Modifier.align(Alignment.TopEnd).padding(6.dp).clip(Round(14.dp)).background(Color(0xD0000000))
                .clickable { app.flipArrow(v.id) }.padding(horizontal = 10.dp, vertical = 6.dp))
    }
}

@Composable
private fun ArrowContent(v: Video, app: AppState, s: app.tubehaus.data.Settings, d: ArrowPolicy.Display, modifier: Modifier) {
    val a = s.arrow
    if (d.isReplacement()) LaunchedEffect(v.id) { app.accountActivity.arrow(v.id, "attempts") }
    val shown = { app.accountActivity.arrow(v.id, "images") }
    val sat = a.saturation.coerceIn(0, 100)
    val filter = remember(sat) {
        if (sat == 100) null else ColorFilter.colorMatrix(ColorMatrix().apply { setToSaturation(sat / 100f) })
    }
    val root = "https://i.ytimg.com/vi/${v.id}/"
    when (d.kind) {
        "pending", "blank" -> Box(modifier.background(MaterialTheme.colorScheme.surfaceVariant))
        "avatar" -> {
            val url = channelAvatar(app, v.channelId, v.avatar)
            if (url.isNotEmpty()) FrameImage(url, modifier.background(MaterialTheme.colorScheme.surfaceVariant),
                filter, s.hideThumbs, ContentScale.Fit, onSuccess = shown)
        }
        "start", "middle", "end" -> {
            val n = when (d.kind) { "start" -> 1; "end" -> 3; else -> 2 }
            FrameImage(root + "hq$n.jpg", modifier, filter, s.hideThumbs, onSuccess = shown)
        }
        "original" -> if (!s.hideThumbs) {
            val variant = v.experimentThumb.takeIf { !a.noAB && it.isNotBlank() }
            if (variant != null || filter != null) AsyncImage(variant?.let { root + it + ".jpg" } ?: v.thumb,
                null, modifier, contentScale = ContentScale.Crop, colorFilter = filter)
        }
        else -> if (d.time != null) {
            val host = ArrowPolicy.server(a.thumbServer) ?: ArrowOptions().thumbServer
            val remote = a.remote(app.current is Screen.Watch || app.playback.video?.id == v.id)
            val url = DeArrow.thumbUrl(v.id, d.time, host)
            key(url, remote, s.server, s.serverUser, s.serverToken) {
                if (remote) {
                    val server = remember { DeArrow.frameUrl(app.sync.endpoint()?.first, v.id, d.time) }
                    var failed by remember { mutableStateOf(false) }
                    val context = LocalPlatformContext.current
                    val request = remember(context, failed) {
                        ImageRequest.Builder(context).arrowFrame(url, server, failed).build()
                    }
                    if (!failed) FrameImage(request, modifier, filter, s.hideThumbs, onSuccess = shown, onError = { failed = true })
                    else if (server != null) ServerFrame(request, modifier, filter, s.hideThumbs, shown)
                } else DeviceFrame(app, v.id, d.time, modifier, filter, shown)
            }
        }
    }
}

/** With hidden originals, compose no image slot until Coil has actually decoded the replacement. */
@Composable
internal fun FrameImage(
    model: Any, modifier: Modifier, filter: ColorFilter?, hideOriginal: Boolean,
    scale: ContentScale = ContentScale.Crop, onSuccess: () -> Unit = {}, onError: () -> Unit = {},
) {
    if (!hideOriginal) {
        AsyncImage(model, null, modifier, contentScale = scale, colorFilter = filter,
            onSuccess = { onSuccess() }, onError = { onError() })
        return
    }
    key(model) {
        // No layout exists yet to constrain Coil's decode. Keep the 720p source, bounded on small TV sticks.
        val context = LocalPlatformContext.current
        val weak = LocalPlatform.current.weak
        val request = remember(context, weak) {
            val builder = if (model is ImageRequest) model.newBuilder() else ImageRequest.Builder(context).data(model)
            if (weak) builder.size(480, 270).build() else builder.size(1280, 720).build()
        }
        val painter = rememberAsyncImagePainter(request)
        val state by painter.state.collectAsState()
        LaunchedEffect(state) {
            when (state) {
                is AsyncImagePainter.State.Success -> onSuccess()
                is AsyncImagePainter.State.Error -> onError()
                else -> Unit
            }
        }
        if (state is AsyncImagePainter.State.Success) Image(painter, null, modifier, contentScale = scale, colorFilter = filter)
    }
}

// A successful fallback is the same frame. Reuse its decoded pixels on the next visit
// without sharing HTTP responses, credentials or failure entries between the two URLs.
internal fun ImageRequest.Builder.arrowFrame(primary: String, server: String?, fallback: Boolean): ImageRequest.Builder {
    if (server != null) memoryCacheKey("dearrow:$primary|$server")
    return data(if (fallback && server != null) server else primary)
}

@Composable
private fun ServerFrame(request: ImageRequest, modifier: Modifier, filter: ColorFilter?, hideOriginal: Boolean, shown: () -> Unit) {
    // Coil uses Net.client, which adds the connected server's login only for its own URLs.
    var started by remember(request) { mutableStateOf(false) }
    val complete = remember(request) { CompletableDeferred<Unit>() }
    LaunchedEffect(request) {
        delay(350)
        hdFrameGate.withPermit {
            started = true
            complete.await()
        }
    }
    if (started) FrameImage(request, modifier, filter, hideOriginal,
        onSuccess = { complete.complete(Unit); shown() }, onError = { complete.complete(Unit) })
}

@Composable
private fun DeviceFrame(app: AppState, id: String, seconds: Double, modifier: Modifier, filter: ColorFilter?, shown: () -> Unit) {
    var frame by remember(id, seconds) { mutableStateOf<androidx.compose.ui.graphics.ImageBitmap?>(null) }
    LaunchedEffect(id, seconds) {
        delay(500)
        frame = deviceFrameGate.withPermit { app.platform.localThumbnail(id, seconds) }
    }
    frame?.let {
        LaunchedEffect(id, seconds) { shown() }
        Image(it, null, modifier, contentScale = ContentScale.Crop, colorFilter = filter)
    }
}
