package app.tubehaus.engine

import app.tubehaus.data.Settings
import app.tubehaus.data.storeJson
import app.tubehaus.ui.ArrowVote
import app.tubehaus.ui.isReplacement
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test

class ArrowPolicyTest {
    private val video = Video("OFFxjNpN9aM", "HO PROVATO il GIOCO 🚀", lengthSec = 1520)
    private val opt = ArrowOptions()

    @Test fun defaultsAndSeedMatchBrowser() {
        val old = storeJson.decodeFromString(Settings.serializer(), """{"dearrowThumbs":false}""")
        assertFalse(old.dearrowThumbs)
        assertEquals(opt, old.arrow)
        val d = ArrowPolicy.resolve(video, null, opt)
        assertEquals("Ho provato il gioco", d.title)
        assertEquals("random", d.kind)
        assertEquals(155.170391, d.time!!, 0.001)
        assertEquals(0.5678500605281442, ArrowPolicy.fraction("dQw4w9WgXcQ"), 1e-10)
    }

    @Test fun trustedOriginalPreventsRandomReplacement() {
        val data = parse("""{"thumbnails":[{"original":true,"votes":1}],"titles":[{"title":"THE >iPhone","locked":true}]}""").jsonObject
        val d = ArrowPolicy.resolve(video, data, opt)
        assertEquals("The iPhone", d.title)
        assertEquals("original", d.kind)
        assertEquals("Ho provato il gioco", ArrowPolicy.resolve(video, data, opt.copy(crowd = false)).title)
        assertEquals(video.title, ArrowPolicy.resolve(video, data, opt.copy(titles = false)).title)
        assertEquals("THE iPhone", ArrowPolicy.resolve(video, data, opt.copy(formatCustom = false)).title)
    }

    @Test fun hiddenOriginalAllowsOnlyActualReplacements() {
        val original = parse("""{"thumbnails":[{"original":true,"votes":1}]}""").jsonObject
        val community = parse("""{"thumbnails":[{"timestamp":0,"votes":2}]}""").jsonObject
        assertTrue(ArrowPolicy.resolve(video, community, opt).isReplacement())
        assertFalse(ArrowPolicy.resolve(video, original, opt).isReplacement())
        for (fallback in listOf("start", "middle", "end", "random")) {
            assertTrue(ArrowPolicy.resolve(video, null, opt.copy(fallback = fallback)).isReplacement())
        }
        for (fallback in listOf("original", "blank")) {
            assertFalse(ArrowPolicy.resolve(video, null, opt.copy(fallback = fallback)).isReplacement())
        }
        assertFalse(ArrowPolicy.resolve(video.copy(short = true), null, opt).isReplacement())
        assertFalse(ArrowPolicy.resolve(video.copy(lengthSec = 0), null, opt).isReplacement())
        assertFalse(ArrowPolicy.Display("Loading", "pending").isReplacement())
        assertFalse(ArrowPolicy.Display("Broken", "community", Double.NaN).isReplacement())
        assertTrue(ArrowPolicy.resolve(video.copy(live = true), null, opt).isReplacement())
        assertFalse(ArrowPolicy.resolve(video.copy(live = true), null, opt.copy(avatar = false)).isReplacement())
    }

    @Test fun hdFrameUsesOnlyConnectedServerAndStableMilliseconds() {
        val host = "https://example.org/base/"
        val path = "https://example.org/base/api/p/yt/daframe?v=OFFxjNpN9aM&t="
        assertEquals(path + "155.170", DeArrow.frameUrl(host, video.id, 155.170391))
        assertEquals(path + "0.001", DeArrow.frameUrl(host, video.id, 0.001))
        assertEquals(path + "0.000", DeArrow.frameUrl(host, video.id, 0.0))
        assertNull(DeArrow.frameUrl(null, video.id, 0.0))
        assertNull(DeArrow.frameUrl(host, "../?bad=id", 0.0))
        for (t in listOf(-1.0, Double.NaN, Double.POSITIVE_INFINITY, 1_000_000.0)) {
            assertNull(DeArrow.frameUrl(host, video.id, t))
        }
        assertEquals("original", ArrowPolicy.resolve(video.copy(lengthSec = 0), null, opt).kind)
    }

    @Test fun prefersServerTimeAndLocalVotes() {
        val data = parse("""{"thumbnails":[{"timestamp":2,"votes":-1}],"randomTime":0.32,"videoDuration":100}""").jsonObject
        assertEquals(32.0, ArrowPolicy.resolve(video, data, opt).time!!, 0.0)
        val vote = ArrowVote("test", title = "My choice", seconds = 0.0)
        val payload = vote.payload(video, "local")
        val saved = vote.rememberChoice(null, payload)
        assertNull(saved["userID"])
        assertEquals(0.0, ArrowPolicy.resolve(video, data, opt, saved).time!!, 0.0)
        assertTrue(vote.copy(down = true).rememberChoice(saved, payload).isEmpty())
    }

    @Test fun privacyAndCasual() {
        val data = parse("""{"casualVotes":[{"id":"funny","count":1}],"titles":[{"votes":3,"title":"Other"}]}""").jsonObject
        assertFalse(ArrowPolicy.resolve(video, data, opt.copy(casual = true)).custom)
        assertTrue(ArrowPolicy.resolve(video, data, opt.copy(casual = true, thresholds = mapOf("funny" to 2))).custom)
        assertFalse(opt.copy(service = "lists").remote(true))
        assertFalse(opt.copy(service = "off").remote(false))
        assertFalse(opt.keepVotes(true))
        assertTrue(opt.copy(privateVotes = true).keepVotes(true))
        assertNull(ArrowPolicy.server("https://x@other"))
        assertNull(ArrowPolicy.server("file:///etc"))
        assertEquals("https://example.org/api", ArrowPolicy.server("https://example.org/api/"))
        assertEquals("avatar", ArrowPolicy.resolve(video.copy(upcoming = true), null, opt).kind)
        assertEquals("blank", ArrowPolicy.resolve(video, null, opt.copy(fallback = "blank")).kind)
    }
}
