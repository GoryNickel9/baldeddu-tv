package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.data.Library
import app.tubehaus.data.Watched
import app.tubehaus.data.meta
import app.tubehaus.engine.Video
import app.tubehaus.ui.L
import app.tubehaus.ui.LocalCompact
import app.tubehaus.ui.LocalPlatform
import app.tubehaus.ui.ResumeCard
import app.tubehaus.ui.Screen
import app.tubehaus.ui.relatedHeading
import app.tubehaus.ui.LocalWatchedIds
import app.tubehaus.ui.rememberWatchUi
import app.tubehaus.ui.homeVisibility
import app.tubehaus.ui.unseenShorts
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class WatchedHomeInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun resumeOnSmallPhonesKeepsItalianActionOnOneLineAndDismisses() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val state = instrumentation.targetContext.tube.state
        val before = state.store.lib.value
        val prefs = state.store.settings.value
        val lang = L.lang
        val video = Video("abcdefghijk", "Il primo giorno della nuova stagione", lengthSec = 3600)
        val scale = mutableStateOf(1f)
        try {
            instrumentation.runOnMainSync {
                state.store.settings.update { it.copy(lang = "it", server = "", welcomed = true, checkUpdates = false,
                    noIntro = true, kids = false, dearrow = false, hideOriginals = true, continueHome = true,
                    aiSlop = false, blockWords = emptyList(), homeMusic = true, resumeHidden = "") }
                state.store.lib.update { Library(hist = listOf(video.meta()), pos = mapOf(video.id to listOf(900L, 3600L))) }
                state.go(Screen.SettingsPage("quality"))
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    L.lang = "it"
                    activity.setContent {
                        CompositionLocalProvider(
                            LocalPlatform provides state.platform, LocalCompact provides true,
                            LocalDensity provides Density(LocalDensity.current.density, scale.value),
                        ) {
                            Box(Modifier.width(320.dp)) { ResumeCard(state) }
                        }
                    }
                }
                for (fontScale in listOf(1f, 1.5f)) {
                    compose.runOnIdle { scale.value = fontScale }
                    compose.onNodeWithText(video.title, useUnmergedTree = true).assertIsDisplayed()
                    val layouts = mutableListOf<TextLayoutResult>()
                    compose.onNodeWithText("Continua", useUnmergedTree = true).assertIsDisplayed()
                        .performSemanticsAction(SemanticsActions.GetTextLayoutResult) { it(layouts) }
                    assertEquals(1, layouts.single().lineCount)
                    val layout = layouts.single()
                    // With softWrap=false Compose can report the entire available width as the
                    // paragraph width. Check the actual line edges against the rendered text box.
                    val box = layout.size
                    val left = layout.getLineLeft(0)
                    val right = layout.getLineRight(0)
                    val label = layout.layoutInput.text.text
                    assertEquals("Continua", label)
                    assertEquals(label.length, layout.getLineEnd(0, visibleEnd = true))
                    assertFalse(layout.didOverflowHeight || layout.isLineEllipsized(0))
                    assertTrue("Scale $fontScale line=[$left, $right] box=$box",
                        left >= -0.5f && right <= box.width + 0.5f)
                }
                compose.onNodeWithContentDescription("Chiudi").performClick()
                compose.onNodeWithText("Continua", useUnmergedTree = true).assertDoesNotExist()
                compose.runOnIdle {
                    assertEquals(video.id, state.store.settings.value.resumeHidden)
                    assertEquals(listOf(900L, 3600L), state.store.lib.value.pos[video.id])
                    assertEquals("Correlati", relatedHeading(state))
                }
            }
        } finally {
            state.store.lib.update { before }
            state.store.settings.update { prefs }
            L.lang = lang
        }
    }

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
