package app.tubehaus.ui

import app.tubehaus.data.Settings
import app.tubehaus.engine.Video
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SpeedPickTest {
    private val video = Video("aaaaaaaaaaa", "A", "Channel", "UC" + "a".repeat(22), lengthSec = 60)

    @Test fun activeSpeedSurvivesStreamReloadOnlyForCurrentVideo() {
        val settings = Settings(speed = 1.25f)
        val pick = speedPick(video, video.id, 1.75f)
        assertEquals(1.75f, startSpeed(settings, video.id, pick))
        assertEquals(1.25f, startSpeed(settings, "bbbbbbbbbbb", pick))
        assertEquals(1.25f, startSpeed(settings, video.id, null))
    }

    @Test fun ignoreStalePlayerEvents() {
        assertNull(speedPick(video, "bbbbbbbbbbb", 2f))
        assertNull(speedPick(null, video.id, 2f))
        assertNull(speedPick(video, null, 2f))
    }
}
