package app.tubehaus.ui

import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import kotlin.time.Duration.Companion.milliseconds
import kotlin.time.TestTimeSource

class PlaybackDiagnosticsTest {
    private val clock = TestTimeSource()
    private val events = mutableListOf<JsonObject>()
    private val metrics = PlaybackDiagnostics("shorts", clock.markNow()) { events.add(it) }

    @Test fun startupAndCompletedStallOnly() {
        clock += 850.milliseconds
        metrics.state(false, true, "sabr")
        clock += 50.milliseconds
        metrics.state(true, false, "sabr")
        metrics.state(true, false, "sabr")
        metrics.state(false, true, "sabr")
        clock += 120.milliseconds
        metrics.state(false, true, "sabr")
        clock += 80.milliseconds
        metrics.state(true, false, "sabr")
        assertEquals(listOf(
            Json.parseToJsonElement("""{"kind":"performance","format":"shorts","client":"android","event":"start","ms":900,"method":"sabr"}"""),
            Json.parseToJsonElement("""{"kind":"performance","format":"shorts","client":"android","event":"stall","ms":200,"method":"sabr"}"""),
        ), events)
    }

    @Test fun noPauseSeekOrStalePlayback() {
        metrics.interrupt()
        metrics.state(true, false, "direct")
        metrics.state(false, true, "direct")
        metrics.interrupt()
        metrics.state(false, true, "direct")
        clock += 500.milliseconds
        metrics.state(true, false, "direct")
        metrics.close()
        metrics.state(false, true, "direct")
        clock += 500.milliseconds
        metrics.state(true, false, "direct")
        assertTrue(events.isEmpty())
    }

    @Test fun legacyServerStillReceivesViewingStats() {
        val view = buildJsonObject { put("kind", "video"); put("views", 1) }
        val batch = listOf(view, shortPreloadEvent(true), shortPreloadEvent(false))
        assertEquals(listOf(view), compatibleEvents(batch, false))
        assertEquals(batch, compatibleEvents(batch, true))
        assertEquals(listOf("used", "discarded"), batch.drop(1).map { it.getValue("event").jsonPrimitive.content })
    }
}
