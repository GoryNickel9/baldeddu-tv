package app.tubehaus.ui

import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.snapshotFlow
import app.tubehaus.engine.Item
import app.tubehaus.engine.Video
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

internal const val PRELOAD_COUNT = 2

internal fun preloadCandidates(keys: List<Any>, videos: Map<String, Video>, offline: (String) -> Boolean) =
    keys.asSequence().filterIsInstance<String>().distinct().mapNotNull { videos[it] }
        .filter { it.id.isNotBlank() && !it.live && !it.short && !it.upcoming && !offline(it.id) }
        .take(PRELOAD_COUNT).toList()

@Composable
internal fun PreloadVisible(app: AppState, items: List<Item>, state: LazyListState) {
    PreloadVisible(app, items) {
        if (state.isScrollInProgress) emptyList() else with(state.layoutInfo) {
            visibleItemsInfo.filter { it.offset + it.size / 2 in viewportStartOffset until viewportEndOffset }.map { it.key }
        }
    }
}

@Composable
internal fun PreloadVisible(app: AppState, items: List<Item>, visible: () -> List<Any>) {
    if (!app.platform.preloadVisibleVideos || app.playback.video != null || app.playback.soundOnly) return
    val settleMs = when (app.current) {
        Screen.Home -> 220L
        is Screen.Local, is Screen.Playlist -> 500L
        else -> return
    }
    if (app.store.incognito.collectAsState().value || app.store.settings.state.collectAsState().value.kids) return
    val videos = remember(items) { items.filterIsInstance<Video>().associateBy { it.id } }
    val keys = rememberUpdatedState(visible)
    LaunchedEffect(app, videos, settleMs) {
        fun allowed() = app.platform.preloadVisibleVideos && app.playback.video == null &&
            !app.store.incognito.value && !app.store.settings.value.kids && !app.platform.metered()
        snapshotFlow { preloadCandidates(keys.value(), videos) { app.offline.has(it) } }.collectLatest { candidates ->
            if (candidates.isEmpty()) return@collectLatest
            delay(settleMs)
            if (!allowed()) return@collectLatest
            try {
                withTimeoutOrNull(30_000L) {
                    candidates.forEachIndexed { rank, v ->
                        launch {
                            try {
                                // A tap joins the same request even if this list leaves composition.
                                val s = Streams.speculative(app.scope, v.id) ?: return@launch
                                if (allowed() && !s.live) app.playback.preload(s, v, rank)
                            } catch (e: CancellationException) {
                                throw e
                            } catch (_: Exception) {
                                // Optional preparation. Opening the video still uses the normal retry path.
                            }
                        }
                    }
                    kotlinx.coroutines.awaitCancellation()
                }
            } finally {
                // Playback takes ownership on tap, before the screen changes.
                if (app.playback.video == null) app.platform.player.cancelPreloads()
            }
        }
    }
}
