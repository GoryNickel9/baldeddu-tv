package app.tubehaus.ui

import app.tubehaus.engine.Video
import org.junit.Assert.assertEquals
import org.junit.Test

class VideoPreloadTest {
    private val first = Video("one", "First")
    private val second = Video("two", "Second")
    private val videos = listOf(
        first, second, Video("three", "Third"), Video("", ""), Video("offline", ""),
        Video("now", "", live = true), Video("later", "", upcoming = true), Video("clip", "", short = true),
    ).associateBy { it.id }

    @Test fun followsVisibleOrderAndLimitsUniqueCandidates() {
        val keys = listOf(0, "header", "two", "two", "one", "three")
        assertEquals(listOf(second, first), preloadCandidates(keys, videos) { false })
    }

    @Test fun skipsUnavailableAndOfflineVideosWithoutFillingFromOffscreen() {
        val keys = listOf("", "now", "later", "clip", "offline", "one")
        assertEquals(listOf(first), preloadCandidates(keys, videos) { it == "offline" })
        assertEquals(emptyList<Video>(), preloadCandidates(emptyList(), videos) { false })
    }
}
