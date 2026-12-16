package app.tubehaus.android

import android.app.ActivityManager
import android.content.Intent
import androidx.core.content.ContextCompat
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.UUID

class PlaybackServiceInstrumentedTest {
    @Test fun staleForegroundStartStopsWithoutPlayback() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val manager = context.getSystemService(ActivityManager::class.java)!!
        // Recreate Media3's internal start command arriving after its original service was destroyed.
        val stale = Intent(context, PlaybackService::class.java)
            .putExtra("androidx.media3.session.intent.uid", UUID.randomUUID().toString())

        @Suppress("DEPRECATION") // Android still reports this app's own services.
        fun started() = manager.getRunningServices(Int.MAX_VALUE).any {
            it.service == stale.component && it.started
        }

        instrumentation.runOnMainSync {
            assertFalse(started())
            ContextCompat.startForegroundService(context, stale)
            // onStartCommand cannot run until this main-thread block returns.
            assertTrue(started())
        }
        runBlocking {
            withTimeout(5_000) {
                while (started()) delay(50)
            }
        }
        instrumentation.runOnMainSync {
            assertFalse(context.tube.platform.androidPlayer.exo.isPlaying)
        }
    }
}
