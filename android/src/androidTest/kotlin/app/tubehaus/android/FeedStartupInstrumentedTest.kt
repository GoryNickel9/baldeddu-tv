package app.tubehaus.android

import android.os.Debug
import android.os.SystemClock
import android.util.Log
import app.tubehaus.data.Store
import app.tubehaus.data.Sub
import app.tubehaus.engine.Video
import app.tubehaus.rec.Feed
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import okio.Path.Companion.toOkioPath
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.util.concurrent.atomic.AtomicInteger

class FeedStartupInstrumentedTest {
    @get:Rule val tmp = TemporaryFolder()

    // Measure the feed alone. No network, UI rendering or live YouTube data.
    @Test fun weakDeviceSharesFiveHundredSubscriptions() = runBlocking {
        val store = Store(tmp.newFolder().toOkioPath())
        val subs = (1..500).associate { "UC$it" to Sub("Channel $it") }
        store.lib.update { it.copy(subs = subs) }
        val calls = AtomicInteger()
        val live = AtomicInteger()
        val feed = Feed(store, weak = true, scope = this, readFeed = { id, time ->
            calls.incrementAndGet()
            delay(5)
            List(15) { Video("$id-$it", "Upload $it", channelId = id, publishedAt = time - it) }
        }, readLiveTab = { live.incrementAndGet(); error("unexpected live tab") })
        val initial = Debug.getPss()
        var peak = initial
        val sampler = launch(Dispatchers.IO) {
            while (true) {
                peak = maxOf(peak, Debug.getPss())
                delay(50)
            }
        }
        val start = SystemClock.elapsedRealtime()
        val results = try {
            withTimeout(60_000) {
                List(4) { async(start = CoroutineStart.UNDISPATCHED) { feed.all() } }.awaitAll()
            }
        } finally {
            sampler.cancelAndJoin()
        }
        val elapsed = SystemClock.elapsedRealtime() - start
        peak = maxOf(peak, Debug.getPss())
        Log.i("FeedStartup", "elapsedMs=$elapsed initialPssKiB=$initial peakSampledPssKiB=$peak")
        assertEquals(500, calls.get())
        assertEquals(0, live.get())
        assertEquals(7500, results.first().size)
        results.forEach { assertSame(results.first(), it) }
    }
}
