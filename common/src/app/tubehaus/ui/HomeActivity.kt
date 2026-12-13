package app.tubehaus.ui

import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalWindowInfo
import app.tubehaus.engine.Video
import app.tubehaus.engine.hex
import app.tubehaus.engine.sha256
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.delay
import kotlinx.serialization.json.*
import kotlin.random.Random

internal const val HOME_DWELL_MS = 1000L
private const val OPEN_WINDOW_MS = 20 * 60_000L

internal data class HomeSlot(val surface: String, val position: Int, val source: String)
internal val LocalHomePosition = compositionLocalOf { 0 }
internal val LocalHomeSource = compositionLocalOf { "" }

internal fun homeSlot(v: Video, choice: HomeChoice, position: Int, lane: String = ""): HomeSlot? {
    if (v.music || position !in 1..100_000) return null
    val surface = when {
        v.short -> "shorts"
        choice.group != null -> "group"
        choice.mode == 3 -> "recent"
        choice.mode == 2 -> "new"
        choice.mode == 1 -> "discover"
        else -> "all"
    }
    val source = when {
        lane.isNotEmpty() -> lane
        surface == "group" || surface == "recent" -> "subscriptions"
        else -> when (v.homeSource) {
            "subscriptions", "sub", "old" -> "subscriptions"
            "related", "rel", "reel" -> "related"
            "interests", "kw", "chan" -> "interests"
            "discovery", "near" -> "discovery"
            "explore", "new" -> "explore"
            "trending", "trend", "pop" -> "trending"
            else -> if (v.short) "shorts" else "unknown"
        }
    }
    return HomeSlot(surface, position, source)
}

/** The server deduplicates across devices. Keep a token only for a currently visible, qualified card. */
internal class HomeActivity(private val account: String, private val platform: String) {
    private data class Exposure(val id: String, val token: String, val time: Long)
    private val visible = mutableMapOf<String, Exposure>()
    private var next: Exposure? = null

    fun show(v: Video, slot: HomeSlot, now: Long): JsonObject {
        val token = Random.nextBytes(16).hex()
        visible[v.id] = Exposure(v.id, token, now)
        return buildJsonObject {
            put("kind", "home")
            put("shown", 1)
            put("impression", token)
            put("item", sha256("$account:${v.id}".encodeToByteArray()).hex())
            put("surface", slot.surface)
            put("platform", platform)
            put("source", slot.source)
            put("position", slot.position)
            put("format", if (v.short) "shorts" else if (v.live) "live" else "video")
            put("algorithm", "v1")
        }
    }

    fun leave(id: String, event: JsonObject) {
        if (visible[id]?.token == event["impression"]?.jsonPrimitive?.content) visible.remove(id)
    }

    fun open(id: String, fromHome: Boolean, now: Long): JsonObject? {
        next = null
        if (!fromHome) return null
        val impression = visible.remove(id) ?: return null
        if (now - impression.time !in 0 until OPEN_WINDOW_MS) return null
        next = impression.copy(time = now)
        return buildJsonObject {
            put("kind", "home")
            put("opened", 1)
            put("impression", impression.token)
        }
    }

    /** Consume once. A failed launch, another video or autoplay must not inherit a stale click. */
    fun playback(id: String, now: Long): String? {
        val clicked = next ?: return null
        next = null
        return clicked.token.takeIf { id == clicked.id && now - clicked.time in 0 until 60_000L }
    }
}

internal fun halfVisible(width: Int, height: Int, visibleWidth: Float, visibleHeight: Float) =
    width > 0 && height > 0 && visibleWidth > 0 && visibleHeight > 0 &&
        visibleWidth * visibleHeight >= 0.5f * width * height

@Composable
internal fun Modifier.homeImpression(
    app: AppState, video: Video,
    position: Int = LocalHomePosition.current,
    source: String = LocalHomeSource.current,
): Modifier {
    if (app.current != Screen.Home || !LocalWindowInfo.current.isWindowFocused) return this
    val slot = homeSlot(video, app.homeChoice, position, source) ?: return this
    val settings by app.store.settings.state.collectAsState()
    val incognito by app.store.incognito.collectAsState()
    if (!activityAllowed(settings, incognito)) return this
    return key(video.id, slot, StatsConsent.account(settings)) {
        trackHomeVisibility {
            if (app.current == Screen.Home) app.accountActivity.visible(video, slot) else null
        }
    }
}

@Composable
internal fun Modifier.trackHomeVisibility(qualified: () -> (() -> Unit)?): Modifier {
    // A scroll out and back within one frame must restart the timer as well.
    var shown by remember { mutableStateOf<Any?>(null) }
    val started = shown
    if (started != null) LaunchedEffect(started) {
        delay(HOME_DWELL_MS)
        if (shown !== started) return@LaunchedEffect
        val leave = qualified() ?: return@LaunchedEffect
        try { awaitCancellation() } finally { leave() }
    }
    return onGloballyPositioned { layout ->
        val bounds = if (layout.isAttached) layout.boundsInWindow() else null
        if (bounds == null || !halfVisible(layout.size.width, layout.size.height, bounds.width, bounds.height)) shown = null
        else if (shown == null) shown = Any()
    }
}
