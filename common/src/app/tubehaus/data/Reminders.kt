package app.tubehaus.data

import app.tubehaus.engine.Diag
import app.tubehaus.engine.hex
import app.tubehaus.engine.sha256
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.longOrNull
import okio.FileSystem
import okio.Path

/** Options on this installation when an account is disconnected. Never part of a library export. */
@Serializable
data class ReminderOptions(
    val pause: Int = 0,
    val daily: Int = 0,
    val bedtime: Int = -1,
    val morning: Int = 6,
    val bells: Map<String, String> = emptyMap(),
)

internal fun Settings.reminderOwner(): String? {
    val account = recAccount?.takeIf { it.isNotBlank() } ?: return null
    if (server.isBlank() || (serverUser.isBlank() && serverToken.isBlank())) return null
    return sha256((server.trimEnd('/') + "\u0000" + account).encodeToByteArray()).hex()
}

/** Keep the same account's settings on reauthentication. Never seed a new account with another's timers. */
internal fun Settings.switchReminders(previous: Settings): Settings {
    val from = previous.reminderOwner()
    val to = reminderOwner()
    val saved = previous.savedReminders.toMutableMap()
    // Existing signed-in installations may discover the account name on their first pull.
    if (previous.recAccount == null && to != null && to !in saved &&
        previous.server == server && previous.serverUser == serverUser && previous.serverToken == serverToken) return this
    if (from != null) {
        saved[from] = ReminderOptions(previous.breakMinutes, previous.dailyMinutes, previous.bedStart, previous.bedEnd, previous.channelRules())
    }
    val next = to?.let { saved.remove(it) } ?: ReminderOptions()
    return copy(bellRules = next.bells, bellMuted = emptyList(), breakMinutes = next.pause, dailyMinutes = next.daily, bedStart = next.bedtime,
        bedEnd = next.morning, savedReminders = saved)
}

/** No playback history. Kids uses the device day. Notification markers use the server's day. */
@Serializable
internal data class ReminderState(
    val kidsDay: String = "",
    val kidsSeconds: Long = 0,
    val notifiedDay: String = "",
    val notified: Set<String> = emptySet(),
) {
    fun kidsUsed(today: String) = if (today == kidsDay) kidsSeconds else 0L

    fun addKidsTime(today: String, seconds: Long) =
        copy(kidsDay = today, kidsSeconds = kidsUsed(today) + seconds)

    fun markNotified(day: String, owner: String) = copy(
        notifiedDay = day, notified = if (day == notifiedDay) notified + owner else setOf(owner)
    )
}

internal const val REMINDER_FILE = "reminders.json"
private val oldCounter = Regex("""stats\.json(?:\.tmp|\.bak|\.broken-[0-9]+)?""")

/** Upgrade the active person and dormant household profiles, without loading or importing analytics. */
internal fun retireLocalCounters(base: Path, today: String) {
    val fs = FileSystem.SYSTEM
    fun read(file: Path): JsonObject? = runCatching {
        if (fs.metadataOrNull(file)?.isRegularFile != true) return@runCatching null
        storeJson.parseToJsonElement(fs.read(file) { readUtf8() }) as? JsonObject
    }.getOrNull()

    fun retire(dir: Path) {
        val files = fs.listOrNull(dir).orEmpty().filter { oldCounter.matches(it.name) }
        if (files.isEmpty()) return
        val options = read(dir / "settings.json")
        val minutes = (options?.get("kidsMinutes") as? JsonPrimitive)?.longOrNull ?: 0L
        val target = dir / REMINDER_FILE
        if (options?.get("kids") == JsonPrimitive(true) && minutes > 0 && !fs.exists(target)) {
            // Only a currently enforced child limit survives the upgrade. Never combine copies.
            val days = read(dir / "stats.json")?.get("days") as? JsonObject
            val day = days?.get(today) as? JsonObject
            fun time(key: String) = (day?.get(key) as? JsonPrimitive)?.longOrNull?.coerceIn(0, 86400) ?: 0L
            val seconds = time("video") + time("music")
            if (seconds > 0L) {
                val value = ReminderState(kidsDay = today, kidsSeconds = seconds)
                val tmp = dir / "$REMINDER_FILE.tmp"
                fs.write(tmp) { writeUtf8(storeJson.encodeToString(ReminderState.serializer(), value)) }
                fs.atomicMove(tmp, target)
            }
        }
        for (file in files) runCatching {
            if (fs.metadataOrNull(file)?.isRegularFile == true) fs.delete(file)
        }.onFailure { Diag.note("retire counters", it) }
    }

    runCatching { retire(base) }.onFailure { Diag.note("retire counters", it) }
    val people = base / "people"
    if (!fs.exists(people)) return
    runCatching {
        val root = fs.canonicalize(base) / "people"
        if (fs.canonicalize(people) != root) return
        for (profile in fs.listOrNull(people).orEmpty()) runCatching {
            if (fs.metadataOrNull(profile)?.isDirectory == true && fs.canonicalize(profile) == root / profile.name)
                retire(profile)
        }.onFailure { Diag.note("retire counters", it) }
    }.onFailure { Diag.note("retire counters", it) }
}
