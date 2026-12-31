package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.data.Store
import app.tubehaus.engine.Video
import app.tubehaus.ui.AppState
import app.tubehaus.ui.LocalCompact
import app.tubehaus.ui.LocalPlatform
import app.tubehaus.ui.WatchScreen
import app.tubehaus.ui.tr
import kotlinx.coroutines.cancel
import org.junit.Rule
import org.junit.Test

class TabletWatchInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun landscapeRespectsUnderVideoAndKeepsActionsReachable() {
        val platform = InstrumentationRegistry.getInstrumentation().targetContext.tube.platform
        val video = Video("abcdefghijk", "Titolo di prova", "Canale di prova", views = 123)
        val height = mutableStateOf(670.dp)
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            lateinit var app: AppState
            scenario.onActivity { activity ->
                app = AppState(platform, Store(platform.cacheDir / "tablet-watch-test"))
                // Keep the fixture local. open() sets the video synchronously before fetching it.
                app.scope.cancel()
                app.store.settings.update {
                    it.copy(underVideo = 0, hideUnder = emptyList(), hideRelated = false, dearrow = false,
                        showDislikes = false, sponsor = false, hideOriginals = true)
                }
                app.playback.open(video)
                activity.setContent {
                    BoxWithConstraints {
                        // Fit the landscape watch area on the test device, including a phone in CI.
                        val scale = minOf(constraints.maxWidth / 1280f, constraints.maxHeight / 670f)
                        CompositionLocalProvider(LocalPlatform provides platform, LocalCompact provides false,
                            LocalDensity provides Density(scale)) {
                            Box(Modifier.size(1280.dp, height.value)) { WatchScreen(app) }
                        }
                    }
                }
            }
            val title = compose.onNodeWithText(video.title)
            val channel = compose.onNodeWithText(video.author)
            val later = compose.onNodeWithText(tr("Watch later"))
            title.assertIsDisplayed()
            channel.assertIsDisplayed()
            later.assertIsDisplayed()
            compose.runOnIdle { height.value = 360.dp }
            later.performScrollTo().assertIsDisplayed()
            compose.runOnIdle {
                height.value = 670.dp
                app.store.settings.update { it.copy(hideUnder = listOf("title", "later")) }
            }
            title.assertDoesNotExist()
            later.assertDoesNotExist()
            channel.assertIsDisplayed()
            compose.runOnIdle { app.store.settings.update { it.copy(underVideo = 1) } }
            title.assertIsDisplayed()
            channel.assertDoesNotExist()
            compose.onNodeWithText(tr("Details")).assertIsDisplayed()
            compose.runOnIdle { app.store.settings.update { it.copy(underVideo = 2) } }
            title.assertDoesNotExist()
            channel.assertDoesNotExist()
            compose.onNodeWithText(tr("Details")).assertDoesNotExist()
        }
    }
}
