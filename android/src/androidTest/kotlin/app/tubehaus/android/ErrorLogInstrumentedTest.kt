package app.tubehaus.android

import android.content.ClipboardManager
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.ui.Screen
import java.io.File
import org.junit.Rule
import org.junit.Test

class ErrorLogInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun copyAfterDismissingCrash() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.tube
        val state = app.state
        val prefs = state.store.settings.value
        val pending = state.crash
        val archive = File(app.filesDir, "tubehaus/last-crash.txt")
        archive.parentFile?.mkdirs()
        val fixture = archive.createNewFile()
        try {
            if (fixture) archive.writeText("Test crash report ${System.nanoTime()}")
            val expected = archive.readText()
            check(expected.isNotBlank())
            instrumentation.runOnMainSync {
                state.store.settings.update { it.copy(lang = "it", server = "", welcomed = true, checkUpdates = false,
                    noIntro = true, kids = false) }
                state.crash = null
                state.go(Screen.SettingsPage("about"))
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                compose.onNodeWithText("Copia registro errori").performScrollTo().performClick()
                compose.waitUntil(10_000) {
                    var copied = false
                    scenario.onActivity { activity ->
                        val clip = activity.getSystemService(ClipboardManager::class.java)?.primaryClip
                        copied = clip?.getItemAt(0)?.text?.contains(expected) == true
                    }
                    copied
                }
            }
        } finally {
            if (fixture) archive.delete()
            instrumentation.runOnMainSync {
                state.crash = pending
                state.store.settings.update { prefs }
            }
        }
    }
}
