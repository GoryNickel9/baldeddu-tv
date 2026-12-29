package app.tubehaus.android

import android.os.SystemClock
import android.util.Log
import androidx.activity.compose.setContent
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.test.click
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performTouchInput
import androidx.media3.common.Player
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.engine.ServerVideo
import app.tubehaus.engine.Video
import app.tubehaus.engine.YouTube
import app.tubehaus.ui.ItemGrid
import app.tubehaus.ui.LocalPlatform
import app.tubehaus.ui.Screen
import app.tubehaus.ui.Streams
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import java.util.concurrent.LinkedBlockingQueue

/** Opt in only on a disposable emulator with an isolated server forwarded via adb reverse. */
class VideoStartupInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun playlistTapToFirstFrame() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("startupProbe") == "isolated")
        val inst = InstrumentationRegistry.getInstrumentation()
        val tube = inst.targetContext.tube
        val app = tube.state
        val ids = listOf("ZK3O402wf1c", "QVKj3LADCnA", "FX4C-JpTFgY")
        val rows = mutableStateOf(emptyList<Video>())
        val frames = LinkedBlockingQueue<String>()
        var down = 0L
        var target = ""
        val listener = object : Player.Listener {
            override fun onRenderedFirstFrame() {
                val now = SystemClock.elapsedRealtime()
                val exo = tube.platform.androidPlayer.exo
                if (down == 0L || exo.currentMediaItem?.mediaId != target) return
                frames.add("ms=${now - down} reuse=${tube.platform.androidPlayer.usingPreload} height=${exo.videoSize.height} client=${app.playback.stream?.client}")
                down = 0
            }
        }
        inst.runOnMainSync {
            check(app.store.settings.value.server.isBlank())
            app.store.settings.update { it.copy(welcomed = true, checkUpdates = false, noIntro = true,
                resumePlayback = false, dearrow = false, autoplay = false, hideRelated = true, sponsor = false) }
            app.go(Screen.SettingsPage("about"))
        }
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                ServerVideo.set("http://127.0.0.1:19087", "", "")
                YouTube.force = "SERVER"
                val player = tube.platform.androidPlayer
                player.exo.volume = 0f
                player.exo.addListener(listener)
                activity.setContent {
                    CompositionLocalProvider(LocalPlatform provides app.platform) {
                        Box(Modifier.fillMaxSize().pointerInput(Unit) {
                            awaitEachGesture {
                                awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                                down = SystemClock.elapsedRealtime()
                            }
                        }) {
                            if (app.playback.video != null) player.View(Modifier.fillMaxSize())
                            else if (rows.value.isNotEmpty()) ItemGrid(rows.value, app, rows = true, playsOn = true)
                        }
                    }
                }
            }
            try {
                // Same rows, server and player. A route outside Home/Playlist disables prediction.
                val cases = listOf(0L to true, 1500L to false, 1500L to true, 1500L to true, 1500L to false)
                for ((wait, enabled) in cases) for (id in ids) {
                    compose.runOnIdle {
                        Streams.clear()
                        app.go(if (enabled) Screen.Playlist("PLtest") else Screen.SettingsPage("about"))
                        target = id
                        rows.value = (listOf(id) + (ids - id)).map { Video(it, it) }
                    }
                    compose.waitForIdle()
                    // Compose delays use a virtual clock. Advance it alongside the real network.
                    val visibleAt = SystemClock.elapsedRealtime()
                    var elapsed = 0L
                    while (elapsed < wait) {
                        Thread.sleep(minOf(50L, wait - elapsed))
                        val next = SystemClock.elapsedRealtime() - visibleAt
                        compose.mainClock.advanceTimeBy(next - elapsed, ignoreFrameDuration = true)
                        elapsed = next
                    }
                    compose.onNodeWithText(id).performTouchInput { click() }
                    compose.waitForIdle()
                    compose.waitUntil(30_000) { frames.isNotEmpty() || app.playback.error != null }
                    val result = frames.poll()
                    Log.i("BtvStartup", "id=$id wait=$wait enabled=$enabled metered=${app.platform.metered()} " +
                        (result ?: "timeout error=${app.playback.error}"))
                    inst.runOnMainSync {
                        down = 0
                        rows.value = emptyList()
                        app.playback.close()
                    }
                    compose.waitForIdle()
                    checkNotNull(result)
                }
            } finally {
                inst.runOnMainSync {
                    tube.platform.androidPlayer.exo.removeListener(listener)
                    app.playback.close()
                    YouTube.force = ""
                    ServerVideo.set("", "", "")
                    Streams.clear()
                }
            }
        }
    }
}
