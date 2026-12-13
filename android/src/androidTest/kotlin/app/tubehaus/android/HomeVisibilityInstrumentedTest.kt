package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import app.tubehaus.engine.Video
import app.tubehaus.ui.HomeActivity
import app.tubehaus.ui.HomeChoice
import app.tubehaus.ui.homeSlot
import app.tubehaus.ui.trackHomeVisibility
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test

class HomeVisibilityInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun clippedCardMustBeHalfVisibleForOneContinuousSecond() {
        val offset = mutableStateOf(60)
        val video = Video("abcdefghijk", "Fixture", homeSource = "related")
        val activity = HomeActivity("fixture", "android")
        val events = mutableListOf<JsonObject>()
        val clock = compose.mainClock
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { host ->
                host.setContent {
                    Box(Modifier.size(100.dp).clipToBounds()) {
                        Box(Modifier.offset(x = offset.value.dp).size(100.dp).trackHomeVisibility {
                            val event = activity.show(video, homeSlot(video, HomeChoice(0), 2)!!, clock.currentTime)
                            events.add(event)
                            return@trackHomeVisibility { activity.leave(video.id, event) }
                        })
                    }
                }
            }
            compose.waitForIdle()
            clock.autoAdvance = false
            try {
                fun move(x: Int, duration: Long) {
                    compose.runOnIdle { offset.value = x }
                    clock.advanceTimeByFrame()
                    compose.waitForIdle()
                    clock.advanceTimeBy(duration)
                    compose.waitForIdle()
                }
                move(60, 1300)
                move(40, 750)
                move(60, 400)
                move(40, 750)
                compose.runOnIdle {
                    assertTrue(events.isEmpty())
                    assertNull(activity.open(video.id, true, clock.currentTime))
                }
                clock.advanceTimeBy(500)
                compose.runOnIdle {
                    val qualified = events.single()
                    assertEquals(qualified["impression"], activity.open(video.id, true, clock.currentTime)?.get("impression"))
                    assertEquals(qualified["impression"]!!.jsonPrimitive.content, activity.playback(video.id, clock.currentTime))
                }
                move(60, 100)
                move(40, 1300)
                move(60, 100)
                compose.runOnIdle {
                    assertEquals(2, events.size)
                    assertNull(activity.open(video.id, true, clock.currentTime))
                }
            } finally {
                clock.autoAdvance = true
            }
        }
    }
}
