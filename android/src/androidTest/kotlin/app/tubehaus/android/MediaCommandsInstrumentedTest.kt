package app.tubehaus.android

import android.content.ComponentName
import android.os.Looper
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.TimeUnit

class MediaCommandsInstrumentedTest {
    @Test fun connectedControllerRetainsPlaybackAndLikeCommands() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val token = SessionToken(context, ComponentName(context, PlaybackService::class.java))
        val pending = MediaController.Builder(context, token)
            .setApplicationLooper(Looper.getMainLooper()).buildAsync()
        try {
            val controller = pending.get(15, TimeUnit.SECONDS)
            instrumentation.runOnMainSync {
                assertTrue(controller.isCommandAvailable(Player.COMMAND_PLAY_PAUSE))
                assertTrue(controller.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM))
                assertTrue(controller.availableSessionCommands.contains(CarLibrary.LIKE))
            }
        } finally {
            instrumentation.runOnMainSync { MediaController.releaseFuture(pending) }
        }
    }
}
