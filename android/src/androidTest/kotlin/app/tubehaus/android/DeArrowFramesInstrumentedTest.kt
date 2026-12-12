package app.tubehaus.android

import android.graphics.Bitmap
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ActivityScenario
import app.tubehaus.engine.ArrowOptions
import app.tubehaus.engine.DeArrow
import app.tubehaus.engine.Video
import app.tubehaus.ui.FrameImage
import app.tubehaus.ui.LocalPlatform
import app.tubehaus.ui.Screen
import app.tubehaus.ui.Thumb
import app.tubehaus.ui.flipArrow
import org.junit.Rule
import java.util.concurrent.atomic.AtomicBoolean
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.ui.arrowFrame
import coil3.ImageLoader
import coil3.decode.DataSource
import coil3.request.CachePolicy
import coil3.request.ErrorResult
import coil3.request.ImageRequest
import coil3.request.SuccessResult
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class DeArrowFramesInstrumentedTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun hiddenOriginalRendersOnlyDecodedReplacements() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        val state = ctx.tube.state
        val before = state.store.settings.value
        val valid = File.createTempFile("avatar", ".jpg", ctx.cacheDir)
        val invalid = File.createTempFile("unreadable", ".jpg", ctx.cacheDir)
        val options = ArrowOptions(dataServer = "https://example.invalid", avatar = true)
        val id = "qaLive00001"
        val live = Video(id, "Live", live = true, avatar = valid.toURI().toString())
        val failed = AtomicBoolean()
        try {
            val bitmap = Bitmap.createBitmap(64, 64, Bitmap.Config.ARGB_8888)
            valid.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 90, it) }
            bitmap.recycle()
            runBlocking { DeArrow.suggestions(id, options.host()) { "{}" } }
            instrumentation.runOnMainSync {
                state.store.settings.update { it.copy(hideOriginals = true, dearrow = true, dearrowThumbs = true,
                    server = "", arrow = options, checkUpdates = false, noIntro = true, welcomed = true) }
                state.go(Screen.SettingsPage("quality"))
            }
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    activity.setContent {
                        CompositionLocalProvider(LocalPlatform provides state.platform) {
                            Column {
                                Thumb(live, state, Modifier.width(160.dp).testTag("replacement"))
                                FrameImage(invalid.toURI().toString(), Modifier.testTag("broken"), null,
                                    hideOriginal = true, onError = { failed.set(true) })
                            }
                        }
                    }
                }
                compose.waitUntil(10_000) {
                    failed.get() && compose.onAllNodesWithTag("replacement").fetchSemanticsNodes().size == 1
                }
                compose.onNodeWithTag("broken").assertDoesNotExist()
                compose.runOnIdle { state.flipArrow(id) }
                compose.onNodeWithTag("replacement").assertDoesNotExist()
                compose.runOnIdle {
                    state.flipArrow(id)
                    state.store.settings.update { it.copy(dearrowThumbs = false) }
                }
                compose.onNodeWithTag("replacement").assertDoesNotExist()
                compose.runOnIdle { state.store.settings.update { it.copy(dearrow = false, dearrowThumbs = true) } }
                compose.onNodeWithTag("replacement").assertDoesNotExist()
            }
        } finally {
            instrumentation.runOnMainSync {
                state.arrowFlips.remove(id)
                state.store.settings.update { before }
            }
            DeArrow.invalidate(id, options.host())
            valid.delete()
            invalid.delete()
        }
    }

    @Test fun revisitingAFrameUsesDecodedServerImageWithoutNetwork() = runBlocking {
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val loader = ImageLoader.Builder(ctx).diskCache(null).build()
        val jpeg = File.createTempFile("frame", ".jpg", ctx.cacheDir)
        val primary = "https://example.invalid/thumbnail?time=1"
        val server = jpeg.toURI().toString()
        suspend fun load(url: String, local: String, fallback: Boolean) = loader.execute(
            ImageRequest.Builder(ctx).arrowFrame(url, local, fallback)
                .networkCachePolicy(CachePolicy.DISABLED).size(320, 180).build()
        )
        try {
            val bitmap = Bitmap.createBitmap(1280, 720, Bitmap.Config.ARGB_8888)
            jpeg.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, 90, it) }
            bitmap.recycle()
            assertTrue(load(primary, server, false) is ErrorResult)
            val first = load(primary, server, true)
            assertTrue(first is SuccessResult)
            val repeat = load(primary, server, false) as SuccessResult
            assertEquals(DataSource.MEMORY_CACHE, repeat.dataSource)
            assertTrue(load(primary + "2", server, false) is ErrorResult)
            assertTrue(load(primary, server + "2", false) is ErrorResult)
        } finally {
            loader.shutdown()
            jpeg.delete()
        }
    }
}
