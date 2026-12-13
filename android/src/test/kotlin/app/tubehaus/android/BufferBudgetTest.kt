package app.tubehaus.android

import org.junit.Assert.*
import org.junit.Test

class BufferBudgetTest {
    @Test fun capsRespectHeapAndDevice() {
        assertEquals(256 * MIB / 3, BufferBudget(256L * MIB, false, true).ceiling)
        assertEquals(150 * MIB, BufferBudget(2048L * MIB, true, true).ceiling)
        assertEquals(400 * MIB, BufferBudget(2048L * MIB, false, true).ceiling)
        assertEquals(130 * MIB, BufferBudget(2048L * MIB, false, false).ceiling)
    }

    @Test fun reducesOnPressureAndRecoversWithMargin() {
        val b = BufferBudget(512L * MIB, false, true)
        b.sample(120L * MIB, 500, 300, true)
        assertTrue(b.pressured)
        b.sample(180L * MIB, 350, 300, false)
        assertTrue(b.pressured)
        b.sample(180L * MIB, 550, 300, false)
        assertFalse(b.pressured)
        b.sample(15L * MIB, 550, 300, false)
        assertTrue(b.pressured)
    }

    @Test fun honoursQualityAndProtectsPlaybackAtDoubleSpeed() {
        val b = BufferBudget(512L * MIB, false, false)
        assertFalse(b.pauseAhead(80 * MIB, 30_000_000, 1f, 720))
        b.sample(100L * MIB, 200, 300, false)
        assertTrue(b.pauseAhead(24 * MIB, 8_000_000, 1f, 720))
        assertFalse(b.pauseAhead(24 * MIB, 8_000_000, 1f, 1080))
        assertFalse(b.pauseAhead(80 * MIB, 8_000_000, 2f, 1080))
        assertTrue(b.pauseAhead(80 * MIB, 15_000_000, 2f, 2160))
    }
}
