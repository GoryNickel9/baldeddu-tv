package app.tubehaus.engine

import app.tubehaus.rec.newestUploads
import app.tubehaus.ui.subscriptionVideos
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SubscriptionFeedTest {
    @Test fun italianChannelMetadataWithDateBeforeViewCount() {
        val response = parse("""{"lockupViewModel":{"contentId":"abcdefghijk","contentType":"LOCKUP_CONTENT_TYPE_VIDEO",
            "metadata":{"lockupMetadataViewModel":{"title":{"content":"Test"},"metadata":{"contentMetadataViewModel":{
              "metadataRows":[{"metadataParts":[{"text":{"content":"23 ore fa"}},{"text":{"content":"9,3K visualizzazioni"}}]}]
            }}}}}}""")
        val upload = parseItems(response).single() as Video
        assertEquals("23 ore fa", upload.publishedText)
        assertEquals("9,3K visualizzazioni", upload.viewsText)
        assertEquals(17200L, YouTube.datedUploads(listOf(upload), "A", "A", 100000L).single().publishedAt)
    }

    @Test fun italianDatesAndPreviousFormats() {
        val ages = mapOf(
            "23 ore fa" to 82800L, "1 giorno fa" to 86400L, "2 giorni fa" to 172800L,
            "Trasmesso in streaming 1 settimana fa" to 604800L, "2 settimane fa" to 1209600L,
            "1\u00a0ora fa" to 3600L, "un’ora fa" to 3600L, "un mese fa" to 2592000L,
            "2 mesi fa" to 5184000L, "1 anno fa" to 31536000L, "2 anni fa" to 63072000L,
            "5 minuti fa" to 300L, "30 secondi fa" to 30L, "1 day ago" to 86400L,
            "23 hours ago" to 82800L, "2 hr" to 7200L, "3일 전" to 259200L, "3일전" to 259200L,
        )
        for ((label, seconds) in ages) assertEquals(label, seconds, YouTube.ago(label))
        assertNull(YouTube.ago("9,3K visualizzazioni"))
        assertNull(YouTube.ago("9999999999999999999999 anni fa"))
    }

    @Test fun missingFeedOnlyFallsBackForThatChannel() = runBlocking {
        val a = Video("a", "fallback")
        val b = Video("b", "RSS", publishedAt = 1234)
        assertEquals(listOf(a), YouTube.channelFeed({ throw HttpError(404, "gone") }, { listOf(a) }))
        assertEquals(listOf(b), YouTube.channelFeed({ listOf(b) }, { error("must use RSS") }))
        val failure = runCatching { YouTube.channelFeed({ throw HttpError(429, "busy") }, { error("rate limited") }) }
        assertTrue(failure.exceptionOrNull() is HttpError)
    }

    @Test fun fortyUploadsPerChannelAreSortedByAgeAcrossChannels() {
        val now = 1_800_000_000L
        fun page(id: String, offset: Int) = YouTube.datedUploads((0 until 40).map {
            Video("$id$it", "upload", publishedText = "${2 * it + offset} giorni fa")
        }, id, id, now)
        val a = page("A", 2)
        val b = page("B", 1)
        val exact = Video("C", "RSS", channelId = "C", publishedAt = now - 36 * 3600)
        val mixed = newestUploads(a + b + exact)
        assertEquals(listOf("B0", "C", "A0", "B1", "A1"), mixed.take(5).map { it.id })
        assertTrue(mixed.zipWithNext().all { (x, y) -> x.publishedAt > y.publishedAt })
        assertEquals(81, mixed.size)
    }

    @Test fun missingDatesAndTiesAlternateWithoutReorderingKnownDates() {
        fun page(id: String) = (0 until 40).map { Video("$id$it", "", channelId = id, publishedAt = if (it < 2) 12L else 0L) }
        val result = newestUploads(page("A") + page("B"))
        assertEquals((0 until 40).flatMap { listOf("A$it", "B$it") }, result.map { it.id })
        assertEquals(4, result.takeWhile { it.publishedAt > 0L }.size)
    }

    @Test fun subscriptionsExcludeShortsAndRetainShortRegularVideosAndLiveStreams() {
        val regular = Video("regular", "", lengthSec = 20)
        val live = Video("live", "", live = true)
        val short = Video("clip", "", short = true)
        assertEquals(listOf(regular, live), subscriptionVideos(listOf(short, regular, live)))
    }
}
