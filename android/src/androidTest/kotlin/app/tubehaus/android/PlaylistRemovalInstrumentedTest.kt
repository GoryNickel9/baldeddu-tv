package app.tubehaus.android

import androidx.activity.compose.setContent
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.performClick
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.data.Library
import app.tubehaus.data.PlaylistData
import app.tubehaus.data.meta
import app.tubehaus.engine.Video
import app.tubehaus.ui.L
import app.tubehaus.ui.ListBox
import app.tubehaus.ui.LocalCompact
import app.tubehaus.ui.LocalPlatform
import app.tubehaus.ui.Screen
import org.junit.Rule
import org.junit.Test

class PlaylistRemovalInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun removePlayedCurrentAndUpcomingFromOnlyTheSelectedList() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.tube.state
        val store = app.store
        val original = store.lib.value
        val prefs = store.settings.value
        val videos = ('A'..'D').map { Video(it.toString().repeat(11), "Video $it", lengthSec = 120) }
        val items = videos.map { it.meta() }
        val pb = app.playback
        try {
            instrumentation.runOnMainSync {
                store.settings.update { it.copy(lang = "it", server = "", welcomed = true, checkUpdates = false,
                    noIntro = true, kids = false, dearrow = false, autoplay = false, hideRelated = true) }
                store.lib.update { Library(wl = items, likes = items, playlists = mapOf("HP1" to PlaylistData("Test", items))) }
                app.go(Screen.SettingsPage("about"))
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    L.lang = "it"
                    pb.selectSavedList("wl", "Test", videos.take(1), videos[1], videos.drop(2))
                    pb.open(videos[1], videos.drop(2), keepList = true)
                    pb.loopList = true
                    activity.setContent {
                        CompositionLocalProvider(LocalPlatform provides app.platform, LocalCompact provides true) {
                            if (pb.hasListPanel) ListBox(app, 80.dp, 520.dp)
                        }
                    }
                }
                fun remove(letter: Char) = compose.onNodeWithContentDescription("Rimuovi da Guarda più tardi · Video $letter").performClick()
                remove('A')
                remove('C')
                remove('B')
                compose.runOnIdle {
                    check(pb.video?.id == videos[1].id)
                    check(pb.next?.id == videos[3].id)
                    check(pb.list == videos.takeLast(1))
                    check(store.lib.value.wl == items.takeLast(1))
                    check(store.lib.value.likes == items)
                }
                remove('D')
                compose.runOnIdle {
                    check(!pb.hasListPanel && !pb.loopList && store.lib.value.wl.isEmpty())
                    pb.selectSavedList("HP1", "Test", emptyList(), videos.first(), videos.drop(1))
                    pb.removeSavedVideo("wl", videos[1])
                    check(pb.queue.size == 3)
                    pb.removeSavedVideo("HP1", videos[1])
                    check(!store.inList("HP1", videos[1].id) && store.inList("likes", videos[1].id))
                    pb.selectSavedList("likes", "Test", emptyList(), videos.first(), videos.drop(1))
                    pb.removeSavedVideo("likes", videos[2])
                    check(!store.inList("likes", videos[2].id) && store.inList("HP1", videos[2].id))
                }
            }
        } finally {
            instrumentation.runOnMainSync {
                pb.close()
                store.lib.update { original }
                store.settings.update { prefs }
            }
        }
    }
}
