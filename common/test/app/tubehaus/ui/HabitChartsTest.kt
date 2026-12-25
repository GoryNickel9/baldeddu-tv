package app.tubehaus.ui

import kotlinx.serialization.json.*
import org.junit.Assert.assertEquals
import org.junit.Test

class HabitChartsTest {
    @Test fun averageAllSixBlocksIncludingInactiveDays() {
        val data = buildJsonObject {
            put("days", 7)
            put("hours", JsonArray(List(24) { JsonPrimitive(it + 1) }))
        }
        assertEquals(listOf(10, 26, 42, 58, 74, 90).map { it / 7.0 }, dailyTimeBlocks(data))
        assertEquals(listOf(10, 26, 42, 58, 74, 90).map { it.toDouble() },
            dailyTimeBlocks(JsonObject(data + ("days" to JsonPrimitive(1)))))
    }

    @Test fun eachWeekdayUsesItsOwnCalendarCount() {
        val data = buildJsonObject {
            put("weekdays", JsonArray(listOf(54000, 3600, 0, 0, 0, 0, 3600).map { JsonPrimitive(it) }))
            put("weekdayCounts", JsonArray(listOf(5, 4, 4, 4, 4, 4, 5).map { JsonPrimitive(it) }))
        }
        assertEquals(listOf(10800.0, 900.0, 0.0, 0.0, 0.0, 0.0, 720.0), weekdayTimes(data))
        assertEquals(54000.0, weekdayTimes(JsonObject(data - "weekdayCounts")).first())
    }

    @Test fun missingDaysAndDurationsMatchWeb() {
        val data = buildJsonObject {
            put("weekdayCounts", buildJsonArray { add(0); add(1) })
        }
        assertEquals(listOf("—", "0 s"), weekdayTimes(data).take(2).map(::chartDuration))
        assertEquals("2 min 30 s", chartDuration(149.5))
        assertEquals("3 h 0 min", chartDuration(10800.0))
        assertEquals(List(6) { 0.0 }, dailyTimeBlocks(data))
    }
}
