package app.tubehaus.android

import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.engine.Stream
import app.tubehaus.ui.PlayOptions
import app.tubehaus.ui.PlaybackDiagnostics
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.time.TimeSource

class PlaybackDiagnosticsInstrumentedTest {
    @Test fun media3ReportsEachFormatOnceWithoutNetwork() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        val file = File.createTempFile("diagnostics", ".wav", ctx.cacheDir)
        // Two seconds of silent 8 kHz 16-bit mono PCM, with a standard WAV header.
        val size = 32000
        file.writeBytes(ByteBuffer.allocate(44 + size).order(ByteOrder.LITTLE_ENDIAN)
            .put("RIFF".toByteArray()).putInt(36 + size).put("WAVEfmt ".toByteArray())
            .putInt(16).putShort(1).putShort(1).putInt(8000).putInt(16000).putShort(2).putShort(16)
            .put("data".toByteArray()).putInt(size).array())
        val events = LinkedBlockingQueue<JsonObject>()
        lateinit var player: AndroidPlayer
        instrumentation.runOnMainSync {
            player = AndroidPlayer(ctx)
            // This headless test has no foreground activity to acquire audio focus.
            player.exo.setAudioAttributes(player.exo.audioAttributes, false)
        }
        try {
            for (format in listOf("video", "shorts")) {
                val stream = Stream(format, "", "", "", 2, 0, "", emptyList(), false,
                    file.toURI().toString(), emptyList(), emptyList(), emptyList(), 0, "offline")
                val metrics = PlaybackDiagnostics(format, TimeSource.Monotonic.markNow()) { events.add(it) }
                instrumentation.runOnMainSync { player.load(stream, PlayOptions(diagnostics = metrics)) }
                val start = events.poll(12, TimeUnit.SECONDS) ?: error("No start for $format: ${player.state.value}")
                assertEquals("start", start.getValue("event").jsonPrimitive.content)
                assertEquals("android", start.getValue("client").jsonPrimitive.content)
                assertEquals(format, start.getValue("format").jsonPrimitive.content)
                assertEquals("local", start.getValue("method").jsonPrimitive.content)
                instrumentation.runOnMainSync { player.pause(); player.seekTo(500); player.play() }
                assertNull(events.poll(500, TimeUnit.MILLISECONDS))
                instrumentation.runOnMainSync { metrics.close(); player.stop() }
            }
        } finally {
            instrumentation.runOnMainSync { player.stop(); player.exo.release() }
            file.delete()
        }
    }
}
