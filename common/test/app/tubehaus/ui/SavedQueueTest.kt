package app.tubehaus.ui

import app.tubehaus.data.PlaylistData
import app.tubehaus.data.meta
import app.tubehaus.engine.Video
import org.junit.Assert.assertEquals
import org.junit.Test

class SavedQueueTest {
    private val a = Video("A", "Played")
    private val b = Video("B", "Current")
    private val c = Video("C", "Next")
    private val d = Video("D", "Related")
    private fun saved(vararg videos: Video) = PlaylistData("Test", videos.map { it.meta() })

    @Test fun relatedSavedAtTheTopBecomesPlayableEvenFromLastItem() {
        val (round, queue) = updateSavedQueue(saved(a, b), saved(d, a, b, d),
            listOf(a, b), emptyList(), b.id, false)
        assertEquals(listOf(a, b, d), round)
        assertEquals(listOf(d), queue)
    }

    @Test fun removingCurrentAndNextKeepsOnlySurvivorsWithoutReplayingFilteredItems() {
        val (round, queue) = updateSavedQueue(saved(a, b, c), saved(d, a),
            listOf(b, c), listOf(c), b.id, false)
        assertEquals(listOf(d), round)
        assertEquals(listOf(d), queue)
    }

    @Test fun remoteReorderFollowsPlaylistUnlessUserReorderedQueue() {
        fun order(manual: Boolean) = updateSavedQueue(saved(a, b, c, d), saved(a, b, d, c),
            listOf(a, b, c, d), listOf(c, d), b.id, manual).second
        assertEquals(listOf(d, c), order(false))
        assertEquals(listOf(c, d), order(true))
    }

    @Test fun addingBackCurrentNeverReplaysIt() {
        val (round, queue) = updateSavedQueue(saved(a, c), saved(b, a, c),
            listOf(a, c), listOf(c), b.id, false)
        assertEquals(listOf(a, b, c), round)
        assertEquals(listOf(c), queue)
    }
}
