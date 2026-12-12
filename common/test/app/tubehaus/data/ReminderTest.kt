package app.tubehaus.data

import app.tubehaus.engine.Sys
import app.tubehaus.ui.dailyReminder
import java.io.File
import java.nio.file.Files
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okio.Path.Companion.toOkioPath
import org.junit.Assert.*
import org.junit.Test

class ReminderTest {
    private val signed = Settings(server = "https://reminder.invalid", serverToken = "token",
        recAccount = "account-one", breakMinutes = 15, dailyMinutes = 30, bedStart = 21, bedEnd = 7)
    private val day = "2026-03-29"
    private fun report(seconds: Long, account: String = "account-one", date: String = day,
                       enabled: Boolean = true) = buildJsonObject {
        put("account", account)
        put("enabled", enabled)
        put("today", date)
        put("todaySeconds", seconds)
    }

    @Test fun dailyTotalIsAuthoritativeAndNotRecountedOnRetries() {
        val initial = ReminderState(kidsDay = day, kidsSeconds = 12)
        assertNull(dailyReminder(signed, false, report(1799), initial))
        val shown = checkNotNull(dailyReminder(signed, false, report(1800), initial))
        assertEquals(12L, shown.kidsUsed(day))
        assertNull(dailyReminder(signed, false, report(1800), shown))
        assertNull(dailyReminder(signed, false, report(7200), shown))
        assertNotNull(dailyReminder(signed, false, report(1800, date = "2026-03-30"), shown))
        val other = signed.copy(recAccount = "account-two")
        val both = checkNotNull(dailyReminder(other, false, report(1800, "account-two"), shown))
        assertNull(dailyReminder(signed, false, report(1820), both))
        assertEquals(2, both.notified.size)
        assertFalse(storeJson.encodeToString(ReminderState.serializer(), both).contains("account-one"))
    }

    @Test fun guestAndIneligibleSessionsNeverUseAnAccountClock() {
        val initial = ReminderState()
        val enough = report(1800)
        for (s in listOf(signed.copy(recAccount = null), signed.copy(serverToken = ""),
            signed.copy(profile = "other"), signed.copy(kids = true), signed.copy(historyOff = true),
            signed.copy(dailyMinutes = 0), signed.copy(server = ""))) {
            assertNull(dailyReminder(s, false, enough, initial))
        }
        assertNull(dailyReminder(signed, true, enough, initial))
        assertNull(dailyReminder(signed, false, report(1800, enabled = false), initial))
        assertNull(dailyReminder(signed, false, report(1800, "different"), initial))
        assertNull(dailyReminder(signed, false, report(1800, date = ""), initial))
        assertNull(dailyReminder(signed, false, buildJsonObject {}, initial))
    }

    @Test fun optionsSurviveReauthenticationButNeverSeedADifferentAccount() {
        val loggedOut = signed.copy(server = "", recAccount = null, serverToken = "").switchReminders(signed)
        assertEquals(0, loggedOut.dailyMinutes)
        assertEquals(-1, loggedOut.bedStart)
        val second = signed.copy(recAccount = "account-two").switchReminders(loggedOut)
        assertEquals(0, second.dailyMinutes)
        assertEquals(0, second.breakMinutes)
        assertEquals(-1, second.bedStart)
        assertEquals(6, second.bedEnd)
        assertFalse(AccountPreferences.snapshot(second).toString().contains("savedReminders"))
        val restored = second.copy(recAccount = signed.recAccount).switchReminders(second.copy(breakMinutes = 60))
        assertEquals(30, restored.dailyMinutes)
        assertEquals(15, restored.breakMinutes)
        assertEquals(21, restored.bedStart)
        assertEquals(7, restored.bedEnd)
        assertEquals(60, second.switchReminders(restored).breakMinutes)
        assertEquals(0, signed.copy(server = "https://another.invalid").switchReminders(signed).dailyMinutes)
        assertEquals(30, signed.copy(serverToken = "renewed").switchReminders(signed).dailyMinutes)
        assertEquals(signed, signed.switchReminders(signed.copy(recAccount = null)))
    }

    private fun legacy(dir: File, kids: Boolean) {
        dir.mkdirs()
        val s = Settings(kids = kids, kidsMinutes = 15, historyOff = true)
        dir.resolve("settings.json").writeText(storeJson.encodeToString(Settings.serializer(), s))
        dir.resolve("stats.json").writeText("""
            {"days":{"${Sys.today()}":{"video":702,"music":47,"n":5,"ch":{"channel":9}},
            "1999-01-01":{"video":10000}},"names":{"channel":"old author"}}
        """.trimIndent())
        for (suffix in listOf(".tmp", ".broken-123", ".bak")) dir.resolve("stats.json$suffix").writeText("old")
        dir.resolve("stats-devices.json").writeText("{}")
        dir.resolve("stats.json.notes").writeText("unrelated")
    }

    @Test fun retireOnlyLegacyCountersInRootAndDormantProfiles() {
        val base = Files.createTempDirectory("tubehaus-retire").toFile()
        try {
            val first = base.resolve("people/_first")
            val child = base.resolve("people/pexample")
            legacy(base, false)
            legacy(first, false)
            legacy(child, true)
            val store = Store(base.toOkioPath())
            for (dir in listOf(base, first, child)) {
                for (suffix in listOf("", ".tmp", ".broken-123", ".bak")) assertFalse(dir.resolve("stats.json$suffix").exists())
                assertEquals("unrelated", dir.resolve("stats.json.notes").readText())
                assertEquals("{}", dir.resolve("stats-devices.json").readText())
            }
            assertEquals(ReminderState(), store.reminders.value)
            assertTrue(store.queue.value.isEmpty())
            val migrated = child.resolve(REMINDER_FILE).readText()
            assertEquals(ReminderState(kidsDay = Sys.today(), kidsSeconds = 749),
                storeJson.decodeFromString(ReminderState.serializer(), migrated))
            store.switchPerson("pexample")
            assertEquals(749L, store.reminders.value.kidsUsed(Sys.today()))
            store.clearHistory()
            store.flush()
            val restored = Store(base.toOkioPath())
            assertEquals(749L, restored.reminders.value.kidsUsed(Sys.today()))
            assertFalse(base.resolve("stats.json").exists())
            assertFalse(Transfer.exportFile(restored.lib.value, "tubehaus").second.decodeToString().contains("kidsSeconds"))
            restored.switchPerson("")
            assertEquals(0L, restored.reminders.value.kidsUsed(Sys.today()))
        } finally { base.deleteRecursively() }
    }

    @Test fun kidsLimitIsOnlyTheCurrentDayAndIsNeverMigratedTwice() {
        val base = Files.createTempDirectory("tubehaus-kids").toFile()
        try {
            legacy(base, true)
            val store = Store(base.toOkioPath())
            store.reminders.update { it.addKidsTime(Sys.today(), 151) }
            store.flush()
            legacy(base, true)
            val state = Store(base.toOkioPath()).reminders.value
            assertEquals(900L, state.kidsUsed(Sys.today()))
            assertEquals(0L, state.kidsUsed("2099-12-31"))
            assertEquals(10L, state.addKidsTime("2099-12-31", 10).kidsSeconds)
        } finally { base.deleteRecursively() }
    }
}
