package app.tubehaus.ui

import app.tubehaus.data.Settings
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PlaybackOptionsTest {
    @Test fun defaultsAndIntervals() {
        assertFalse(Settings().prevVideo)
        assertEquals(10, Settings().doubleTapSec)
        assertEquals(listOf(10, 15, 20, 30), tapSteps)
        for (step in tapSteps) {
            assertEquals(step, tapStep(step))
            val first = tapTarget(40_000, 1, step, 120_000)
            assertEquals(40_000 + step * 1000L, first)
            assertEquals(40_000 + step * 2000L, tapTarget(first, 1, step, 120_000))
            assertEquals(40_000L, tapTarget(first, -1, step, 120_000))
        }
        assertEquals(10, tapStep(-1))
        assertEquals(10, tapStep(45))
        assertEquals(0L, tapTarget(5_000, -1, 15, 30_000))
        assertEquals(29_500L, tapTarget(5_000, 1, 30, 30_000))
        assertEquals(0L, tapTarget(0, 1, 30, 0))
    }

    @Test fun onePageAheadEvenWhenThePageIsShorterThanFourRows() {
        val grid = GridPagination()
        assertFalse(grid.request(-1, 0, 4))
        assertFalse(grid.request(23, 40, 4))
        assertTrue(grid.request(24, 40, 4))
        assertFalse(grid.request(39, 40, 4))
        assertFalse(grid.request(39, 42, 4))
        assertTrue(grid.request(40, 42, 4))
        assertTrue(grid.request(6, 10, 1))
    }

    @Test fun playerOptionsAreTranslatedAndKeepTheSelectedInterval() {
        val old = L.lang
        try {
            for ((lang, _) in LANGS) {
                if (lang == "en") continue
                L.lang = lang
                for (key in listOf("Previous goes to the video before", "Skip by",
                    "In a video's first 3 seconds, Previous opens the one you watched before it, where you left it")) {
                    assertTrue(lang, tr(key).isNotBlank() && tr(key) != key)
                }
                val hint = tr("Double-tap the left or right of the video to go back or forward {seconds} seconds")
                assertTrue(lang, "{seconds}" in hint)
            }
        } finally {
            L.lang = old
        }
    }

    @Test fun rotationAndSingleColumn() {
        val grid = GridPagination()
        assertFalse(grid.request(10, 20, 1))
        assertTrue(grid.request(10, 20, 3))
        assertFalse(grid.request(35, 40, 1))
        assertTrue(grid.request(36, 40, 1))
    }
}
