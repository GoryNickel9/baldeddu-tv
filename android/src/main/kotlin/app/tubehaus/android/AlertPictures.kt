package app.tubehaus.android

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import android.os.SystemClock
import androidx.compose.ui.graphics.asAndroidBitmap
import app.tubehaus.data.Settings
import app.tubehaus.engine.*
import app.tubehaus.rec.Lengths
import app.tubehaus.ui.isReplacement
import coil3.ImageLoader
import coil3.request.ImageRequest
import coil3.request.allowHardware
import coil3.toBitmap
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.withTimeoutOrNull

/** A background job can start before Compose configures the app's image loader. */
internal class AlertPictures(private val ctx: Context, private val fetch: (suspend (String) -> Bitmap?)? = null) : java.io.Closeable {
    private val app = ctx.tube.state
    private val loader = lazy {
        ImageLoader.Builder(ctx.applicationContext).components { Sys.imageNetwork(this) }
            .memoryCache(null).diskCache(null).build()
    }
    private val deadline = SystemClock.elapsedRealtime() + 15_000L

    override fun close() {
        if (loader.isInitialized()) loader.value.shutdown()
    }

    private suspend fun download(url: String): Bitmap? {
        if (!url.startsWith("https://") && !url.startsWith("http://")) return null
        if (fetch != null) return fetch.invoke(url)
        val request = ImageRequest.Builder(ctx).data(url).size(640, 360).allowHardware(false).build()
        return loader.value.execute(request).image?.toBitmap()
    }

    suspend fun load(v: Video, s: Settings): Bitmap? = try {
        // Never hold the entire notification batch up for a slow image service.
        withTimeoutOrNull(minOf(5000L, deadline - SystemClock.elapsedRealtime())) {
            if (!s.hideThumbs) return@withTimeoutOrNull download(v.thumb)
            val a = s.arrow
            if (!s.dearrow || !s.dearrowThumbs || a.original || v.short ||
                a.channels[v.channelId] in listOf("off", "titles")) return@withTimeoutOrNull null
            val host = a.host()
            val store = app.store
            val vote = store.arrowVotes.value["$host/${v.id}"].takeIf { a.keepVotes(store.incognito.value) }
            val data = withTimeoutOrNull(2000L) { DeArrow.suggestions(v.id, host) }
            var display = ArrowPolicy.resolve(v.copy(lengthSec = Lengths.of(v)), data, a, vote)
            // RSS often lacks a duration. Only request the channel when a random frame needs it.
            if (a.fallback == "random" && !v.live && !v.upcoming && Lengths.of(v) <= 0 &&
                v.channelId.isNotBlank() && !display.isReplacement() &&
                ArrowPolicy.resolve(v, data, a.copy(fallback = "middle"), vote).kind == "middle") {
                val duration = YouTube.channel(v.channelId, YouTube.Tab.VIDEOS).items.items
                    .filterIsInstance<Video>().firstOrNull { it.id == v.id }?.lengthSec ?: return@withTimeoutOrNull null
                display = ArrowPolicy.resolve(v.copy(lengthSec = duration), data, a, vote)
            }
            if (!display.isReplacement()) return@withTimeoutOrNull null
            val bitmap = when (display.kind) {
                "avatar" -> download(v.avatar.ifBlank {
                    store.avatars.value[v.channelId] ?: store.lib.value.subs[v.channelId]?.thumb.orEmpty()
                })
                "start", "middle", "end" -> {
                    val n = when (display.kind) { "start" -> 1; "end" -> 3; else -> 2 }
                    download("https://i.ytimg.com/vi/${v.id}/hq$n.jpg")
                }
                else -> {
                    val time = display.time ?: return@withTimeoutOrNull null
                    if (!a.remote(watch = false)) app.platform.localThumbnail(v.id, time)?.asAndroidBitmap()
                    else {
                        val server = ArrowPolicy.server(a.thumbServer) ?: ArrowOptions().thumbServer
                        withTimeoutOrNull(2000L) { download(DeArrow.thumbUrl(v.id, time, server)) }
                            ?: DeArrow.frameUrl(app.sync.endpoint()?.first, v.id, time)?.let { download(it) }
                    }
                }
            } ?: return@withTimeoutOrNull null
            if (a.saturation >= 100) bitmap else {
                val paint = Paint().apply {
                    colorFilter = ColorMatrixColorFilter(ColorMatrix().apply { setSaturation(a.saturation.coerceAtLeast(0) / 100f) })
                }
                Bitmap.createBitmap(bitmap.width, bitmap.height, Bitmap.Config.ARGB_8888).also {
                    Canvas(it).drawBitmap(bitmap, 0f, 0f, paint)
                }
            }
        }
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        null // The notification remains useful without artwork.
    }
}
