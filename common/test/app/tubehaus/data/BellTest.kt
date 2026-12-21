package app.tubehaus.data

import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test

class BellTest {
    @Test fun filtering() {
        val history = listOf(Meta("1", "Poker poker"), Meta("2", "Poker news"))
        val s = Settings(bellMuted = listOf("a")).withBell("b", "auto:|").withBell("c", "auto:deck, chips|live")
        val filter = BellFilter(s, history)
        fun video(id: String, title: String = "Poker Deck") = Meta("3", title, authorId = id).video()
        assertFalse(filter.accepts(video("a")))
        assertTrue(filter.accepts(video("b")))
        assertFalse(BellFilter(s, history.take(1)).accepts(video("b")))
        assertTrue(filter.accepts(video("c")))
        assertFalse(filter.accepts(video("c", "LIVE chips")))
        assertTrue(filter.accepts(video("d")))
    }

    @Test fun concurrentEdits() {
        val s = Settings(bellMuted = listOf("a"))
        val sent = AccountPreferences.snapshot(s)
        val remote = AccountPreferences.snapshot(s.withBell("b", "auto:|"))
        val merged = AccountPreferences.merge(s.withBell("a", "all"), sent, remote)
        assertEquals(mapOf("a" to "all", "b" to "auto:|"), merged.channelRules())
        val request = AccountPreferences.request("alice", AccountPreferences.snapshot(merged), merged.preferenceBaseline)
        assertEquals(setOf("a"), request.getValue("changes").jsonObject.getValue("bellRules").jsonObject.keys)
    }
}
