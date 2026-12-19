package app.tubehaus.android

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TvLayoutTest {
    @Test fun smallTouchWindowsKeepPhoneControls() {
        for (dp in listOf(320, 345, 412, 599)) {
            assertFalse(tvLayoutFits(touchscreen = true, smallestWidthDp = dp))
        }
        assertTrue(tvLayoutFits(touchscreen = true, smallestWidthDp = 600))
    }

    @Test fun remoteOnlyBoxesKeepTvNavigationAtAnyDensity() {
        for (dp in listOf(360, 540, 720)) {
            assertTrue(tvLayoutFits(touchscreen = false, smallestWidthDp = dp))
        }
    }
}
