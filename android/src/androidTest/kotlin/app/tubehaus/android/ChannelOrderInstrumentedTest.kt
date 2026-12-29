package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.engine.ChannelOrder
import app.tubehaus.ui.ChannelControls
import app.tubehaus.ui.ChannelOrderBar
import app.tubehaus.ui.L
import app.tubehaus.ui.LocalPlatform
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class ChannelOrderInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun italianFiltersAndPlayAllOnCompactDisplay() {
        val app = InstrumentationRegistry.getInstrumentation().targetContext.tube.state
        val controls = ChannelControls().apply {
            tokens = mapOf(ChannelOrder.POPULAR to "popular", ChannelOrder.OLDEST to "oldest")
        }
        val original = L.lang
        var played: ChannelOrder? = null
        try {
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    L.lang = "it"
                    activity.setContent {
                        CompositionLocalProvider(LocalPlatform provides app.platform) {
                            Box(Modifier.width(300.dp)) {
                                ChannelOrderBar(controls, true) { played = controls.order }
                            }
                        }
                    }
                }
                compose.onNodeWithText("Prima i più recenti").assertIsSelected()
                for (label in listOf("Popolari", "Meno recenti")) {
                    compose.onNodeWithText(label).performScrollTo().performClick().assertIsSelected()
                }
                compose.onNodeWithText("Riproduci tutto").performScrollTo().performClick()
                compose.runOnIdle { assertEquals(ChannelOrder.OLDEST, played) }
                compose.onNodeWithText("Prima i più recenti").performScrollTo().performClick().assertIsSelected()
            }
        } finally {
            L.lang = original
        }
    }
}
