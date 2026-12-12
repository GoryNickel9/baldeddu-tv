package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Text
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.data.Library
import app.tubehaus.data.Watched
import app.tubehaus.data.meta
import app.tubehaus.engine.Video
import app.tubehaus.ui.Screen
import app.tubehaus.ui.LocalWatchedIds
import app.tubehaus.ui.rememberWatchUi
import app.tubehaus.ui.homeVisibility
import app.tubehaus.ui.unseenShorts
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class WatchedHomeInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun cachedListReactsToSyncedHistoryWithoutHidingResume() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val state = instrumentation.targetContext.tube.state
        val before = state.store.lib.value
        val prefs = state.store.settings.value
        val past = Video("aaaaaaaaaaa", "Imported", live = true)
        val part = Video("bbbbbbbbbbb", "Partial")
        val fresh = Video("ccccccccccc", "Fresh")
        val cached = listOf(past, part, fresh)
        try {
            instrumentation.runOnMainSync {
                state.store.settings.update { it.copy(server = "", welcomed = true, checkUpdates = false,
                    noIntro = true) }
                state.store.lib.update { Library(hist = listOf(past.meta(), part.meta()), pos = mapOf(part.id to listOf(50L,100L))) }
                state.go(Screen.SettingsPage("quality"))
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    activity.setContent {
                        val allowed = homeVisibility(state, cached)
                        val lib = state.store.lib.state.collectAsState().value
                        Column {
                            androidx.compose.runtime.CompositionLocalProvider(LocalWatchedIds provides setOf("indexed0001")) {
                                for (id in listOf(past.id, part.id, fresh.id, "indexed0001")) {
                                    if (rememberWatchUi(state, id).second) Text("Badge " + id)
                                }
                            }
                            for (v in cached.filter(allowed)) Text("Home " + v.title)
                            for (v in cached.filter { Watched.showRelated(lib, it, null) }) Text("Next " + v.title)
                        }
                    }
                }
                fun verify(freshVisible: Boolean) {
                    compose.onNodeWithText("Badge indexed0001").assertExists()
                    compose.onNodeWithText("Badge " + past.id).assertExists()
                    compose.onNodeWithText("Badge " + part.id).assertDoesNotExist()
                    val badge = compose.onNodeWithText("Badge " + fresh.id)
                    if (freshVisible) badge.assertDoesNotExist() else badge.assertExists()
                    for (label in listOf("Home ", "Next ")) {
                        compose.onNodeWithText(label + past.title).assertDoesNotExist()
                        compose.onNodeWithText(label + part.title).assertExists()
                        val node = compose.onNodeWithText(label + fresh.title)
                        if (freshVisible) node.assertExists() else node.assertDoesNotExist()
                    }
                }
                verify(true)
                compose.runOnIdle { state.store.lib.update { it.copy(pos = it.pos + (fresh.id to listOf(93L, 100L))) } }
                verify(false)
                assertEquals(listOf(part), runBlocking { state.unseenShorts(cached) })
                compose.runOnIdle { state.store.lib.update { Watched.applyWatched(it, fresh, false, 10L) } }
                verify(true)
            }
        } finally {
            state.store.lib.update { before }
            state.store.settings.update { prefs }
        }
    }
}
