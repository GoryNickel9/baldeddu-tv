package app.tubehaus.android

import androidx.media3.common.C
import org.junit.Assert.*
import org.junit.Test

class LivePlaybackTest {
    @Test fun startUsesLiveOffsetUnlessAPlaybackPositionIsProvided() {
        assertEquals(C.TIME_UNSET, playbackStartMs(true, 0L))
        assertEquals(2_900_000L, playbackStartMs(true, 2_900_000L))
        assertEquals(0L, playbackStartMs(false, 0L))
        assertEquals(42_000L, playbackStartMs(false, 42_000L))
    }

    @Test fun fastPlaybackOnlyStopsAtTheEdgeOfAKnownWindow() {
        assertFalse(caughtUpToLive(3_600_000L, 2_900_000L, 1.5f))
        assertFalse(caughtUpToLive(C.TIME_UNSET, 0L, 1.5f))
        assertFalse(caughtUpToLive(0L, 0L, 1.5f))
        assertFalse(caughtUpToLive(3_600_000L, 3_597_000L, 0.75f))
        assertTrue(caughtUpToLive(3_600_000L, 3_597_000L, 1.5f))
    }
}
