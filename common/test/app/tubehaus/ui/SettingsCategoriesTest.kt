package app.tubehaus.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class SettingsCategoriesTest {
    @Test fun androidMarketsFollowAllOfferedLanguages() {
        val expected = listOf("US", "KR", "ES", "JP", "DE", "HK", "TW", "PT", "FR", "RU",
            "IN", "ID", "TR", "BD", "UA", "VN", "PL", "SA", "IT")
        assertEquals(expected, LANGS.map { regionForLanguage(it.first) })
        assertEquals("US", regionForLanguage("unknown"))
    }

    @Test fun androidFollowsWebOrderWithAboutLast() {
        assertEquals(
            listOf("look", "home", "focus", "player", "sound", "cast", "cc",
                "sponsor", "dearrow", "stats", "data", "about"),
            androidSettingsOrder,
        )
    }

    @Test fun legacySettingsShortcutsStillResolve() {
        for (old in listOf("display", "language", "music")) {
            assertEquals(if (old == "music") "sound" else "look", categoryFor(old, android = true))
            assertEquals(old, categoryFor(old, android = false))
        }
        for (android in listOf(true, false)) {
            assertEquals("player", categoryFor("quality", android))
            assertEquals("data", categoryFor("transfer", android))
            assertEquals("focus", categoryFor("wellbeing", android))
        }
    }
}
