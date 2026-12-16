package app.tubehaus.android

import android.app.ActivityManager
import android.content.Context
import android.os.SystemClock
import androidx.media3.common.C
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.LoadControl
import androidx.media3.exoplayer.upstream.DefaultAllocator
import app.tubehaus.engine.Diag

internal const val MIB = 1024 * 1024

/** Soft read-ahead limits. Already buffered samples remain playable under pressure. */
internal class BufferBudget(heap: Long, tv: Boolean, extended: Boolean) {
    val maxBufferMs = if (extended) 1_200_000 else 300_000
    val ceiling = minOf(heap / 3, (if (tv) 150L else if (extended) 400L else 130L) * MIB)
        .coerceIn(1, Int.MAX_VALUE.toLong()).toInt()
    var pressured = false
        private set

    fun sample(headroom: Long, available: Long, threshold: Long, low: Boolean) {
        // Require extra headroom to leave the reduced mode, avoiding repeated toggles.
        val reserve = maxOf(24L * MIB, ceiling / 2L)
        val margin = if (pressured) 1.5 else 1.0
        pressured = low || headroom < reserve * margin ||
            (threshold > 0 && available < threshold * margin)
    }

    fun pauseAhead(allocated: Int, bufferedUs: Long, speed: Float, height: Int): Boolean {
        if (!pressured || bufferedUs < 6_000_000L * maxOf(1f, speed)) return false
        val target = when {
            height > 1080 -> 48
            height > 720 -> 32
            else -> 20
        } * MIB
        return allocated >= minOf(ceiling / 2, target)
    }
}

/** Media3 owns this instance. Never stop loading close to the rebuffer threshold. */
internal class MemoryLoadControl(
    context: Context, heap: Long, tv: Boolean, weak: Boolean, extended: Boolean,
    private val budget: BufferBudget = BufferBudget(heap, tv, extended),
    private val bufferAllocator: DefaultAllocator = DefaultAllocator(true, C.DEFAULT_BUFFER_SEGMENT_SIZE),
) : DefaultLoadControl(
    bufferAllocator,
    // Media3 takes a streaming and a local value for each duration. Keep the same policy for both.
    60_000, 60_000,
    budget.maxBufferMs, budget.maxBufferMs,
    250, 250,
    3_000, 3_000,
    budget.ceiling, false, false, if (weak) 5_000 else 30_000, true, emptyMap(),
) {
    private val manager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
    private val memory = ActivityManager.MemoryInfo()
    private var nextSample = 0L
    @Volatile var videoHeight = 0

    override fun shouldContinueLoading(parameters: LoadControl.Parameters): Boolean {
        val now = SystemClock.elapsedRealtime()
        if (now >= nextSample) {
            nextSample = now + 5_000
            val runtime = Runtime.getRuntime()
            val room = runtime.maxMemory() - runtime.totalMemory() + runtime.freeMemory()
            val previous = budget.pressured
            val ok = runCatching { manager.getMemoryInfo(memory) }.isSuccess
            budget.sample(room, if (ok) memory.availMem else 0, if (ok) memory.threshold else 0, ok && memory.lowMemory)
            if (previous != budget.pressured) {
                Diag.note("playback memory", "reduced=${budget.pressured} heapFreeMiB=${room / MIB} bufferMiB=${bufferAllocator.totalBytesAllocated / MIB}")
            }
        }
        return super.shouldContinueLoading(parameters) && !budget.pauseAhead(
            bufferAllocator.totalBytesAllocated, parameters.bufferedDurationUs, parameters.playbackSpeed, videoHeight,
        )
    }
}
