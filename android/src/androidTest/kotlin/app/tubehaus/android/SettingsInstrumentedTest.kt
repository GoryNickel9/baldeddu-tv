package app.tubehaus.android

import android.view.KeyEvent
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.OutlinedTextField
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsFocused
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.requestFocus
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasScrollAction
import androidx.compose.ui.test.hasImeAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelectable
import androidx.compose.ui.test.isToggleable
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.text.input.ImeAction
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.ui.DeviceAliasEditor
import app.tubehaus.ui.L
import app.tubehaus.ui.LocalPlatform
import app.tubehaus.ui.Platform
import app.tubehaus.ui.Screen
import app.tubehaus.ui.tvField
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test

class SettingsInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Before fun prepareSettingsActivity() {
        // The system notification prompt would cover the Compose activity on a fresh install.
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            val instrumentation = InstrumentationRegistry.getInstrumentation()
            instrumentation.uiAutomation.grantRuntimePermission(
                instrumentation.targetContext.packageName, android.Manifest.permission.POST_NOTIFICATIONS
            )
        }
    }

    @Test fun savedTvModeStillOpensTouchHomeOnPhone() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.tube
        assumeTrue(app.packageManager.hasSystemFeature(android.content.pm.PackageManager.FEATURE_TOUCHSCREEN))
        assumeTrue(app.resources.configuration.smallestScreenWidthDp in 1..599)
        val state = app.state
        val before = state.store.settings.value
        val stack = state.stack.toList()
        try {
            instrumentation.runOnMainSync {
                state.store.settings.update {
                    it.copy(tvMode = 1, lang = "it", welcomed = true, noIntro = true, server = "",
                        checkUpdates = false, homeOff = false)
                }
                state.go(Screen.Home)
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                fun assertTouchHome() {
                    compose.onNode(hasText("Home") and isSelectable()).assertIsDisplayed().assertIsSelected()
                    compose.onNode(hasText("Iscrizioni") and isSelectable()).assertIsDisplayed()
                    compose.runOnIdle {
                        check(app.platform.touch && !app.platform.tv)
                        check(state.store.settings.value.tvMode == 1)
                    }
                }
                assertTouchHome()
                scenario.onActivity {
                    it.requestedOrientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
                }
                compose.waitUntil(timeoutMillis = 10_000) {
                    app.resources.configuration.orientation == android.content.res.Configuration.ORIENTATION_LANDSCAPE
                }
                assertTouchHome()
            }
        } finally {
            instrumentation.runOnMainSync {
                state.store.settings.update { before }
                state.stack.clear()
                state.stack.addAll(stack)
            }
        }
    }

    @Test fun tvKeyboardArrowsMoveBetweenFields() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                val tv = object : Platform by activity.applicationContext.tube.platform {
                    override val tv = true
                }
                activity.setContent {
                    CompositionLocalProvider(LocalPlatform provides tv) {
                        Column {
                            for (tag in listOf("top", "middle", "bottom")) {
                                OutlinedTextField("video", {}, Modifier.tvField().testTag(tag), singleLine = true)
                            }
                        }
                    }
                }
            }
            fun checkMove(code: Int, expected: String) {
                compose.onNodeWithTag("middle").requestFocus().assertIsFocused()
                scenario.onActivity { activity ->
                    for (action in listOf(KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP)) {
                        activity.dispatchKeyEvent(KeyEvent(action, code))
                    }
                }
                compose.onNodeWithTag(expected).assertIsFocused()
            }
            checkMove(KeyEvent.KEYCODE_DPAD_LEFT, "middle")
            checkMove(KeyEvent.KEYCODE_DPAD_DOWN, "bottom")
            checkMove(KeyEvent.KEYCODE_DPAD_UP, "top")
        }
    }

    @Test fun renameStatsDeviceAndResetName() {
        val saved = mutableListOf<String>()
        val language = L.lang
        try {
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    L.lang = "it"
                    activity.setContent {
                        CompositionLocalProvider(LocalPlatform provides activity.applicationContext.tube.platform) {
                            DeviceAliasEditor("Android") { saved.add(it) }
                        }
                    }
                }
                for (value in listOf("  Tablet di papà  ", "")) {
                    compose.onNodeWithText("Rinomina dispositivo").performClick()
                    compose.onNode(hasSetTextAction()).performTextReplacement(value)
                    compose.onNodeWithText("Salva").performClick()
                    compose.waitForIdle()
                }
                compose.runOnIdle { check(saved == listOf("Tablet di papà", "")) }
            }
        } finally {
            L.lang = language
        }
    }

    @Test fun categoriesAndSearch() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val app = instrumentation.targetContext.tube
        instrumentation.runOnMainSync {
            val state = app.state
            state.store.settings.update {
                it.copy(lang = "en", server = "", dearrow = true, welcomed = true, checkUpdates = false, noIntro = true,
                    aiUrl = "https://example.invalid", discordAsked = false, kofiShown = 0L, kofiNever = false)
            }
            state.go(Screen.SettingsPage("quality"))
        }
        ActivityScenario.launch(MainActivity::class.java).use {
            fun category(name: String) = compose.onNode(hasText(name) and isSelectable())
            // DeArrow also has editable server addresses in the search results.
            fun search(query: String) = compose.onNode(hasImeAction(ImeAction.Done)).performTextReplacement(query)

            compose.onNodeWithText("Quality on mobile data").assertIsDisplayed()
            // First run with no previous dismissal. Neither phone nor TV should prompt for donations.
            compose.runOnIdle { check(app.state.platform.community == null) }
            compose.onNodeWithText("Join us on Discord").assertDoesNotExist()
            compose.onNodeWithText("Support TubeHaus").assertDoesNotExist()
            compose.onNodeWithText("Support on Ko-fi").assertDoesNotExist()
            compose.onNodeWithText("Theme").assertDoesNotExist()
            category("About").performScrollTo().performClick()
            category("About").assertIsSelected()
            compose.onNodeWithText("Check for updates").assertIsDisplayed()
            compose.onNodeWithText("Quality on mobile data").assertDoesNotExist()

            val removed = listOf(
                "AI assistant", "supporters", "Discord", "Join us on Discord", "Ko-fi",
                "Source code and updates", "GPL-3.0", "What's new", "Disclaimer",
                "Ambient mode", "Design", "When it's dark", "Black (AMOLED)", "Wallpaper colours",
                "Video at a glance", "Remember the speed for each channel", "Hide watched videos", "Logo in the top bar",
            )
            for (term in removed) {
                search(term)
                compose.onNodeWithText("No setting matches \"$term\"").assertExists()
            }
            search("DeArrow")
            compose.onNode(hasText("DeArrow") and isToggleable()).assertIsDisplayed()
            search("")
            category("About").assertIsSelected()
            compose.onNodeWithText("Check for updates").assertExists()
            category("Display & theme").assertDoesNotExist()
            category("Language & region").assertDoesNotExist()
            category("Music").assertDoesNotExist()
            category("Appearance").performScrollTo().performClick()
            compose.onNodeWithText("Language").assertExists()
            compose.onNodeWithText("Region").assertDoesNotExist()
            category("General").assertIsSelected()
            compose.onNodeWithText("Compact list").assertDoesNotExist()
            category("Cards").performClick()
            compose.onNodeWithText("Compact list").assertExists()
            compose.onNodeWithText("Language").assertDoesNotExist()
            category("Navigation").performClick()
            compose.onNodeWithText("Hide Shorts").assertExists()
            compose.onNodeWithText("Compact list").assertDoesNotExist()
            search("Compact list")
            compose.onNode(hasText("Compact list") and isToggleable()).assertExists()
            search("")
            category("General").performClick()
            compose.onNodeWithText("Theme").assertExists()
            compose.onNodeWithText("Light").assertExists()
            compose.onNodeWithText("Dark").assertExists()
            compose.onNodeWithText("Glass").performClick()
            compose.runOnIdle { check(app.state.store.settings.value.dark == 5) }
            compose.onNodeWithText("Dark").performClick()
            compose.runOnIdle { check(app.state.store.settings.value.dark == 2) }
            compose.onNodeWithText("Check for updates").assertDoesNotExist()
            category("Sound").performScrollTo().performClick()
            compose.onNodeWithText("Sound quality").assertExists()
            compose.onNodeWithText("Sound only for music").assertDoesNotExist()
            compose.onNodeWithText("Lyrics position").assertDoesNotExist()
            category("Captions").performScrollTo().performClick()
            compose.onNodeWithText("Sound quality").assertDoesNotExist()
            compose.onNodeWithText("Caption size").assertExists()
            compose.onNodeWithText("Automatic subtitle translation").assertExists()
            search("caption size")
            compose.onNodeWithText("Caption size").assertExists()
            search("DeArrow")
            category("Playback").performScrollTo().performClick()
            category("General").performScrollTo().performClick()
            compose.onNodeWithText("Calm mode").assertExists()
            compose.onNodeWithText("Caption size").assertDoesNotExist()
            category("Controls").performScrollTo().performClick()
            compose.onNodeWithText("Most replayed").assertExists()
            category("Quality").performScrollTo().performClick()
            compose.onNodeWithText("Sound quality").assertDoesNotExist()
            category("Quality").assertIsSelected()
            compose.onNodeWithText("Quality on mobile data").assertExists()
            compose.onNode(hasText("DeArrow") and isToggleable()).assertDoesNotExist()
            compose.onNode(hasText("Home") and isSelectable() and hasAnyAncestor(hasScrollAction())).performScrollTo().performClick()
            category("Home layout").assertIsSelected()
            category("Content").performClick()
            compose.onNodeWithText("Trending on Home").assertExists()
            compose.onNodeWithText("Home opens on").assertDoesNotExist()
            category("Personal recommendations").performClick()
            compose.onNodeWithText("Your interests").assertExists()
            compose.onNodeWithText("Trending on Home").assertDoesNotExist()
            category("Content and breaks").performScrollTo().performClick()
            category("Video filters").assertIsSelected()
            compose.onNodeWithText("Translate titles").assertExists()
            compose.onNodeWithText("Show dislikes").assertExists()
            category("Watch time").performClick()
            compose.onNodeWithText("Remind me to take a break").assertExists()
            compose.onNodeWithText("Calm mode").assertDoesNotExist()
            category("Statistics").performScrollTo().performClick()
            compose.onNodeWithText("Sign in with the main profile to view account statistics.").assertExists()
            compose.onNodeWithText("Local statistics").assertDoesNotExist()
            category("Your data").performScrollTo().performClick()
            category("Account and sync").assertIsSelected()
            category("Personalization").performScrollTo().performClick()
            compose.onNodeWithText("Advanced personalization").assertDoesNotExist()
            compose.onNodeWithText("My interests").assertExists()
            compose.onNodeWithText("Reset preferences").performClick()
            compose.onNodeWithText("Reset “Not interested”", substring = true).assertExists()
            compose.onNodeWithText("Restore hidden channels", substring = true).assertExists()
            category("Privacy").performScrollTo().performClick()
            compose.onNodeWithText("Erase everything").assertExists()
            category("TV mode").performScrollTo().performClick()
            if (app.platform.canUseTvLayout) {
                compose.onNodeWithText("Automatic").assertExists()
            } else {
                compose.onNodeWithText("This screen uses touch navigation even in landscape.").assertIsDisplayed()
                compose.onNodeWithText("On").assertDoesNotExist()
            }
            category("SponsorBlock").performScrollTo().performClick()
            compose.onNode(hasText("SponsorBlock") and isToggleable()).assertExists()
            compose.onNodeWithText("Show dislikes").assertDoesNotExist()
            category("DeArrow").performScrollTo().performClick()
            compose.onNode(hasText("Hide thumbnails") and isToggleable()).assertIsEnabled()
            category("Titles").performClick()
            compose.onNodeWithText("Replace titles").assertExists()
            compose.onNodeWithText("Hide thumbnails").assertDoesNotExist()
            category("General").performClick()
            val hide = compose.onNode(hasText("Hide thumbnails") and isToggleable())
            val dearrow = compose.onNode(hasText("DeArrow") and isToggleable())
            hide.performClick()
            category("Titles").assertIsNotEnabled()
            compose.runOnIdle { check(!app.state.store.settings.value.dearrow && !app.state.store.settings.value.hideThumbs) }
            hide.performClick()
            category("Titles").assertIsNotEnabled()
            compose.runOnIdle { check(!app.state.store.settings.value.dearrow && app.state.store.settings.value.hideThumbs) }
            hide.performClick()
            dearrow.performClick()
            category("Titles").assertIsEnabled()
            compose.runOnIdle { check(app.state.store.settings.value.dearrow && app.state.store.settings.value.hideThumbs) }
            dearrow.performClick()
            category("Titles").assertIsNotEnabled()
            compose.runOnIdle { check(!app.state.store.settings.value.dearrow && app.state.store.settings.value.hideThumbs) }
            search("emoji")
            compose.onNodeWithText("Remove emoji").assertDoesNotExist()
            search("aislist")
            compose.onNodeWithText("Hide AI-made channels").assertExists()
        }
    }
}
