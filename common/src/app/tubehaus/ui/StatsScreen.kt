package app.tubehaus.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

// ------------------------------------------------------------------ days as "2026-11-07"

internal fun daysFromCivil(y0: Int, m: Int, d: Int): Long {
    val y = if (m <= 2) y0 - 1 else y0
    val era = (if (y >= 0) y else y - 399) / 400
    val yoe = y - era * 400
    val doy = (153 * (m + (if (m > 2) -3 else 9)) + 2) / 5 + d - 1
    val doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
    return era * 146097L + doe - 719468
}

internal fun civil(z0: Long): Triple<Int, Int, Int> {
    val z = z0 + 719468
    val era = (if (z >= 0) z else z - 146096) / 146097
    val doe = (z - era * 146097).toInt()
    val yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
    val doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
    val mp = (5 * doy + 2) / 153
    val d = doy - (153 * mp + 2) / 5 + 1
    val m = mp + if (mp < 10) 3 else -9
    val y = yoe + era.toInt() * 400 + if (m <= 2) 1 else 0
    return Triple(y, m, d)
}

/** the day [n] days before [day] */
fun dayBefore(day: String, n: Int): String {
    val p = day.split('-').mapNotNull { it.toIntOrNull() }
    if (p.size != 3) return day
    val (y, m, d) = civil(daysFromCivil(p[0], p[1], p[2]) - n)
    return "$y-${m.toString().padStart(2, '0')}-${d.toString().padStart(2, '0')}"
}
private val MONTHS = listOf("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")

fun monthName(m: String): String {
    val i = m.drop(5).toIntOrNull() ?: return m
    val name = tr(MONTHS[(i - 1).coerceIn(0, 11)])
    // the year first where the language puts it first: 2026년 11월, 2026年11月
    return when (L.lang) {
        "ko" -> m.take(4) + "년 " + name
        "ja", "zh", "zh-TW" -> m.take(4) + "年" + name
        else -> name + " " + m.take(4)
    }
}

/** The library, TV and Settings all use the same account report. */
@Composable
fun StatsScreen(app: AppState) {
    val s by app.store.settings.state.collectAsState()
    Narrow {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp)) {
            if (!app.platform.tv) item {
                Text(daText("Statistiche", "Statistics"), style = MaterialTheme.typography.titleLarge)
            }
            item { HomeStatistics(app, s) }
        }
    }
}
