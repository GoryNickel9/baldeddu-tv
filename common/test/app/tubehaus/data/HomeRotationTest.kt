package app.tubehaus.data

import app.tubehaus.engine.Video
import app.tubehaus.ui.HomeRotation
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class HomeRotationTest {
    private val feed = List(120) { Video(it.toString().padStart(11, '0'), "Fixture") }

    @Test fun shortageAndRotation() = runBlocking {
        for (n in 0..40) {
            val rotation = HomeRotation()
            val calls = mutableListOf<Int>()
            val previous = feed.take(20)
            val result = rotation.load(previous, 80, false) { reserve ->
                calls.add(reserve)
                feed.take(20 + n) + previous
            }
            assertEquals(if (n < 16) listOf(0, 1) else listOf(0), calls)
            assertEquals(20 + n, result.distinctBy { it.id }.size)
            assertEquals(minOf(20, n), result.take(20).count { it !in previous })
            assertNotEquals(previous.first(), result.first())
        }
    }

    @Test fun expansionAndShorts() = runBlocking {
        val short = feed.last().copy(short = true)
        val result = HomeRotation().load(feed.take(20), 40, false) { reserve ->
            if (reserve == 0) listOf(short) + feed.take(20) else feed.take(36)
        }
        assertEquals(short, result.first())
        assertEquals(16, result.drop(1).take(20).count { it !in feed.take(20) })
    }

    @Test fun noBounceAndNoReorderOnPagination() = runBlocking {
        val rotation = HomeRotation()
        var previous = feed.take(20)
        for (i in 1..5) {
            previous = rotation.load(previous, 20, false) { feed }
            assertEquals(feed.drop(i * 20).take(20), previous)
        }
        assertEquals(feed.take(40), rotation.load(previous, 40, true) { feed })
    }
}
