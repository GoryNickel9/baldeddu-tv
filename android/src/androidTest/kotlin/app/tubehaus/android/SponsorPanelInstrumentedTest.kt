package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.engine.SponsorBlock
import app.tubehaus.engine.Video
import app.tubehaus.ui.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Rule
import org.junit.Test

class SponsorPanelInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun onlyConfirmedReportsLeaveTheEditor() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.tube.state
        val video = Video("abcdefghijk", "Sponsor test", lengthSec = 120)
        val simulated = MutableStateFlow(PlayerState(videoId = video.id, durationMs = 120000))
        val fake = object : VideoPlayer by app.player {
            override val state = simulated
            override fun seekTo(ms: Long) { state.value = state.value.copy(positionMs = ms) }
            override fun play() { state.value = state.value.copy(playing = true) }
            override fun pause() { state.value = state.value.copy(playing = false) }
        }
        val reports = mutableListOf<SponsorBlock.Report>()
        val prefs = app.store.settings.value
        try {
            instrumentation.runOnMainSync {
                app.store.settings.update { it.copy(lang = "it", server = "", welcomed = true, checkUpdates = false,
                    noIntro = true, kids = false, dearrow = false, autoplay = false, sponsor = true) }
                app.go(Screen.SettingsPage("about"))
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    L.lang = "it"
                    app.playback.open(video)
                    app.playback.sponsorEditor.show()
                    activity.setContent {
                        if (app.playback.sponsorEditor.open) SponsorPanel(app, video, fake) { reports.add(it) }
                    }
                }
                val fields = compose.onAllNodes(hasSetTextAction())
                fields[0].performTextInput("10,25")
                fields[1].performTextInput("122")
                compose.onNodeWithText("Continua").assertIsNotEnabled()
                fields[1].performTextReplacement("20")
                compose.onNodeWithText("Anteprima").performScrollTo().performClick()
                compose.runOnIdle {
                    check(simulated.value.positionMs == 10250L && simulated.value.playing)
                    fake.seekTo(20000)
                    check(app.playback.sponsorEditor.preview(fake, simulated.value))
                    check(!simulated.value.playing)
                }
                compose.onNodeWithText("Continua").performClick()
                compose.onNodeWithText(tr("Cancel")).performClick()
                compose.runOnIdle { check(reports.isEmpty()) }
                compose.onNodeWithText("Continua").performClick()
                compose.onNodeWithText("Invia").performClick()
                compose.runOnIdle {
                    check(reports.single() == SponsorBlock.Report(video.id, "sponsor", 10.25, 20.0, 120.0))
                }
            }
        } finally {
            instrumentation.runOnMainSync {
                app.playback.close()
                app.store.settings.update { prefs }
            }
        }
    }
}
