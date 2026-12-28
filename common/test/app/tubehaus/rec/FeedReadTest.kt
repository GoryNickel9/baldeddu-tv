package app.tubehaus.rec

import app.tubehaus.data.Store
import app.tubehaus.data.Sub
import app.tubehaus.engine.ChannelPage
import app.tubehaus.engine.Page
import app.tubehaus.engine.Video
import app.tubehaus.engine.parseItem
import app.tubehaus.ui.L
import app.tubehaus.ui.broadcastLabel
import app.tubehaus.ui.isNewAlert
import kotlinx.serialization.json.Json
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.withTimeoutOrNull
import okio.Path.Companion.toOkioPath
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

/** The subscriptions' feeds read once for everyone asking at the same time, and gently on a weak device (#626). */
class FeedReadTest {
    @get:Rule val tmp = TemporaryFolder()

    private val reads = ConcurrentHashMap<String, AtomicInteger>()
    private val liveTabs = AtomicInteger()
    private val now = AtomicInteger()
    private val most = AtomicInteger()

    private fun store(n: Int) = Store(tmp.newFolder().toOkioPath()).also { s ->
        s.lib.update { it.copy(subs = (1..n).associate { i -> "UC$i" to Sub("Channel $i") }) }
    }

    @Test fun genericBadgesAndBellLabelsDistinguishTheStartFromAnUpload() {
        fun video(label: String) = parseItem("lockupViewModel", Json.parseToJsonElement("""
            {"contentId":"live0000001","contentType":"LOCKUP_CONTENT_TYPE_VIDEO",
             "metadata":{"lockupMetadataViewModel":{"title":{"content":"LIVE Upcoming"}}},
             "contentImage":{"thumbnailViewModel":{"overlays":[{"thumbnailBadgeViewModel":{
                 "badgeStyle":"THUMBNAIL_OVERLAY_BADGE_STYLE_DEFAULT","text":"$label"}}]}}}
        """)) as Video
        val before = L.lang
        try {
            L.lang = "it"
            assertEquals(null, video("12:30").broadcastLabel())
            assertEquals("Diretta programmata", video("Upcoming").broadcastLabel())
            assertEquals("Diretta programmata", video("In programma").broadcastLabel())
            assertEquals("In diretta", video("LIVE").copy(upcoming = true).broadcastLabel())
            assertEquals("In diretta", video("In diretta").broadcastLabel())
        } finally {
            L.lang = before
        }
    }

    @Test fun forcedBellReadFindsAnnouncementThenStartAndReplayEvenOnWeakDevices() = runBlocking {
        var time = 1_800_000_000L
        val rss = Video("event", "Announcement", channelId = "UC50", publishedAt = time - 3600)
        var stream = rss.copy(upcoming = true)
        val feed = Feed(store(50), weak = true, clock = { time },
            readFeed = { cid, _ -> if (cid == rss.channelId) listOf(rss) else emptyList() },
            readLiveTab = { cid ->
                liveTabs.incrementAndGet()
                val videos = if (cid == rss.channelId) listOf(stream) else emptyList()
                ChannelPage(cid, "Channel", "", "", "", "", "", Page(videos))
            })
        val announcement = feed.all(force = true).single()
        assertTrue(announcement.upcoming && !announcement.live)
        assertEquals(20, liveTabs.get())
        assertEquals(announcement, feed.cached().single())
        val readAt = time
        stream = stream.copy(live = true)
        time += 90
        val live = feed.all(force = true).single()
        assertTrue(live.live && !live.upcoming && live.isNewAlert(readAt, emptyList()))
        assertEquals(time, live.publishedAt)
        assertEquals(live, feed.cached().single())
        assertTrue(!live.isNewAlert(readAt, listOf(live.id)))
        time += 90
        assertEquals(live, feed.all(force = true).single())
        time += 90
        stream = rss
        assertEquals(rss, feed.all(force = true).single())
        assertEquals(rss, feed.cached().single())
    }

    private fun feed(store: Store, weak: Boolean, go: CompletableDeferred<Unit>? = null) = Feed(store, weak,
        readFeed = { cid, _ ->
            reads.getOrPut(cid) { AtomicInteger() }.incrementAndGet()
            most.accumulateAndGet(now.incrementAndGet(), ::maxOf)
            try { go?.await(); delay(5) } finally { now.decrementAndGet() }
            listOf(Video("$cid-v", "upload", channelId = cid, publishedAt = 1))
        },
        readLiveTab = { liveTabs.incrementAndGet(); throw IllegalStateException("no live tab here") },
    )

    @Test fun readsAtTheSameTimeShareOne() = runBlocking {
        val go = CompletableDeferred<Unit>()
        val feed = feed(store(50), weak = false, go = go)
        // all four have asked before any feed is in
        val asks = (1..4).map { async(start = CoroutineStart.UNDISPATCHED) { feed.all() } }
        go.complete(Unit)
        val lists = withTimeout(10_000) { asks.awaitAll() }
        assertEquals(50, reads.size)
        assertTrue("each feed once: $reads", reads.values.all { it.get() == 1 })
        assertEquals(20, liveTabs.get())
        assertTrue("the same list for all", lists.all { it == lists[0] } && lists[0].size == 50)
    }

    @Test fun aWeakDeviceReadsThreeAtATimeAndTheLiveTabsLater() = runBlocking {
        val feed = feed(store(30), weak = true)
        assertEquals(30, withTimeout(10_000) { feed.all() }.size)
        assertEquals(3, most.get())
        assertEquals(0, liveTabs.get())
        // the next read asks the live tabs; the feeds read a moment ago aren't asked again
        withTimeout(10_000) { feed.all() }
        assertEquals(20, liveTabs.get())
        assertEquals(3, most.get())
        assertTrue("each feed once: $reads", reads.values.all { it.get() == 1 })
    }

    @Test fun aForcedReadOrAnotherPersonsDoesNotJoin() = runBlocking {
        val go = CompletableDeferred<Unit>()
        val feed = feed(store(2), weak = false, go = go)
        val asks = listOf(
            async(start = CoroutineStart.UNDISPATCHED) { feed.all() },
            // pull to refresh doesn't take up a read that may use older feeds
            async(start = CoroutineStart.UNDISPATCHED) { feed.all(force = true) },
            // but a normal read takes up a forced one
            async(start = CoroutineStart.UNDISPATCHED) { feed.all() },
        ) + run {
            feed.startOver()
            // another person's read doesn't hand over the previous one's feed
            listOf(async(start = CoroutineStart.UNDISPATCHED) { feed.all() })
        }
        // every read asks both channels at once and waits; then none of them can take another's feeds
        withTimeoutOrNull(10_000) { while (reads.values.sumOf { it.get() } < 6) delay(1) }
        go.complete(Unit)
        withTimeout(10_000) { asks.awaitAll() }
        assertTrue("three reads of each feed: $reads", reads.size == 2 && reads.values.all { it.get() == 3 })
    }

    @Test fun otherDevicesReadEightAtATimeWithTheLiveTabs() = runBlocking {
        val feed = feed(store(30), weak = false)
        withTimeout(10_000) { feed.all() }
        assertEquals(8, most.get())
        assertEquals(20, liveTabs.get())
    }

    @Test fun filteredAlertsDoNotCompleteTheFullFeed() = runBlocking {
        val feed = feed(store(3), weak = true)
        assertEquals("UC2", feed.all(channels = setOf("UC2")).single().channelId)
        assertEquals(0L, feed.updated)
        assertTrue(feed.cached().isEmpty())
        assertEquals(3, feed.all().size)
        assertEquals(3, feed.cached().size)
        assertEquals(0, liveTabs.get())
    }

    @Test fun cancellingOneScreenLeavesTheOtherReadRunning() = runBlocking {
        val go = CompletableDeferred<Unit>()
        val feed = feed(store(2), weak = true, go = go)
        val first = async(start = CoroutineStart.UNDISPATCHED) { feed.all(force = true) }
        val second = async(start = CoroutineStart.UNDISPATCHED) { feed.all() }
        first.cancel()
        go.complete(Unit)
        assertEquals(2, withTimeout(10_000) { second.await() }.size)
        assertTrue(reads.values.all { it.get() == 1 })
    }
}
