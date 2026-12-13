package app.tubehaus.ui

import app.tubehaus.engine.str
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlin.time.TimeMark

/** One local playback attempt. Media3 events run on the main thread, including short stalls
 * that a sampled PlayerState can miss. The clock starts before the stream is resolved. */
class PlaybackDiagnostics internal constructor(
    private val format: String,
    private val since: TimeMark,
    private var send: ((JsonObject) -> Unit)?,
) {
    private var started = false
    private var startupAllowed = true
    private var waiting: Long? = null
    private var interrupted = false

    internal fun close() { send = null }

    internal fun interrupt() {
        waiting = null
        interrupted = true
        if (!started) startupAllowed = false
    }

    internal fun state(playing: Boolean, buffering: Boolean, method: String) {
        if (send == null) return
        val now = since.elapsedNow().inWholeMilliseconds
        if (!playing) {
            if (buffering && started && !interrupted && waiting == null) waiting = now
            return
        }
        val first = !started
        val from = if (first && startupAllowed) 0L else waiting
        started = true
        interrupted = false
        waiting = null
        val ms = now - (from ?: return)
        if (ms !in 0..3_600_000L || (!first && ms == 0L)) return
        send?.invoke(buildJsonObject {
            put("kind", "performance")
            put("client", "android")
            put("format", format)
            put("event", if (first) "start" else "stall")
            put("ms", ms)
            put("method", method)
        })
    }
}

internal fun shortPreloadEvent(used: Boolean) = buildJsonObject {
    put("kind", "performance")
    put("client", "android")
    put("format", "shorts")
    put("event", if (used) "used" else "discarded")
}

// Old servers reject an entire batch if even one event has an unknown field.
internal fun compatibleEvents(events: List<JsonObject>, supported: Boolean) =
    if (supported) events else events.filterNot { it["kind"].str == "performance" }
