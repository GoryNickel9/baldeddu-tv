package app.tubehaus.engine

import org.junit.Assert.assertEquals
import org.junit.Test
import kotlinx.serialization.json.Json

class PlainAudioTest {
    @Test fun shortsSearchSeparatesAgeFromCount() {
        val raw = Json.parseToJsonElement("""{"onTap":{"innertubeCommand":{"reelWatchEndpoint":{"videoId":"aaaaaaaaaaa"}}},
            "overlayMetadata":{"secondaryText":{"content":"27 views · 1 day ago"}}}""")
        val item = parseItem("shortsLockupViewModel", raw) as Video
        assertEquals("27 views", item.viewsText)
        assertEquals("1 day ago", item.publishedText)
    }

    @Test fun keepsOnlyCopyOfEachLanguageAndVideo() {
        val normal = Format(140, "a", "audio/mp4", "aac", audioTrack = "it.4")
        val enhanced = normal.copy(url = "b", drc = true)
        val dubbed = enhanced.copy(audioTrack = "en.3")
        val video = Format(137, "v", "video/mp4", "avc1")
        assertEquals(listOf(dubbed, video, normal), listOf(enhanced, dubbed, video, normal).preferPlainAudio())
        assertEquals(listOf(enhanced), listOf(enhanced).preferPlainAudio())
    }
}
