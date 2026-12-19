package app.tubehaus.ui

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SeekGestureTest {
    @Test fun bottomInsetBelongsToThePhoneOnlyWhenPresent() {
        assertTrue(inSystemGestureArea(952f, 1000, 48))
        assertTrue(inSystemGestureArea(999f, 1000, 48))
        assertFalse(inSystemGestureArea(951.9f, 1000, 48))
        assertFalse(inSystemGestureArea(999f, 1000, 0))
        assertFalse(inSystemGestureArea(1000f, 1000, 0))
    }
}
