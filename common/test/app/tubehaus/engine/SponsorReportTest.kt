package app.tubehaus.engine

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class SponsorReportTest {
    private val video = "abcdefg-123"
    private val user = "a".repeat(36)

    @Test fun allSkipCategoriesUseSecondsAndExplicitIdentity() {
        for (cat in SponsorBlock.CATS) {
            val body = SponsorBlock.Report(video, cat.key, 1.25, 30.0, 30.0).body(user, "test")
            assertEquals(video, body["videoID"]!!.jsonPrimitive.content)
            assertEquals(user, body["userID"]!!.jsonPrimitive.content)
            val item = body["segments"]!!.jsonArray.single().jsonObject
            assertEquals(cat.key, item["category"]!!.jsonPrimitive.content)
            assertEquals("skip", item["actionType"]!!.jsonPrimitive.content)
            assertEquals(listOf(1.25, 30.0), item["segment"]!!.jsonArray.map { it.jsonPrimitive.double })
        }
    }

    @Test fun invalidReportsCannotBeSubmitted() {
        for ((a, b) in listOf(-1.0 to 1.0, 5.0 to 5.0, 5.0 to 4.0, 0.0 to 11.0, Double.NaN to 1.0)) {
            assertThrows(IllegalArgumentException::class.java) { SponsorBlock.Report(video, "intro", a, b, 10.0) }
        }
        assertThrows(IllegalArgumentException::class.java) { SponsorBlock.Report(video, "intro", 1.0, 2.0, Double.POSITIVE_INFINITY) }
        assertThrows(IllegalArgumentException::class.java) { SponsorBlock.Report(video, "poi_highlight", 1.0, 2.0, 10.0) }
        assertThrows(IllegalArgumentException::class.java) { SponsorBlock.Report("bad", "intro", 1.0, 2.0, 10.0) }
        assertThrows(IllegalArgumentException::class.java) { SponsorBlock.Report(video, "intro", 1.0, 2.0, 10.0).body("x", "test") }
    }
}
