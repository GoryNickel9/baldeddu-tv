package app.tubehaus.ui

import app.tubehaus.data.Meta
import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class DownloadQueueTest {
    @Test fun interruptedDownloadRetainsTrackAndCaptionChoice() {
        val video = Meta("abcdefghijk")
        val item = QueuedDownload(video, 1080, "it.1", h264 = true, kbps = 128,
            captionLang = "it", captionName = "Italiano")
        val queue = DownloadQueue(mapOf(video.id to item))
        val encoded = Json.encodeToString(DownloadQueue.serializer(), queue)
        assertEquals(queue, Json.decodeFromString(DownloadQueue.serializer(), encoded))
        assertFalse(item.allowMetered)
    }

    @Test fun missingNetworkAndCaptionFieldsUseSafeDefaults() {
        val item = Json.decodeFromString(QueuedDownload.serializer(),
            """{"v":{"id":"abcdefghijk"},"height":720}""")
        assertNull(item.captionLang)
        assertFalse(item.allowMetered)
    }
}
