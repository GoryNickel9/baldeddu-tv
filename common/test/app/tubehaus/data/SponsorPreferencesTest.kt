package app.tubehaus.data

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test

class SponsorPreferencesTest {
    @Test fun hiddenCategoriesSyncWithoutOverridingAutoSkip() {
        val prefs = Settings(sponsorCats = listOf("intro"), sponsorIgnore = listOf("filler"))
        val sent = AccountPreferences.snapshot(prefs)
        val remote = Json.parseToJsonElement("""{"sponsorIgnore":["intro","outro","poi_highlight","outro","bad"]}""").jsonObject
        val merged = AccountPreferences.merge(prefs, sent, remote)
        assertEquals(listOf("outro", "poi_highlight"), merged.sponsorIgnore)
        assertEquals(listOf("intro"), merged.sponsorCats)
        val local = prefs.copy(sponsorCats = listOf("outro"))
        assertEquals(listOf("filler"), AccountPreferences.merge(local, sent, remote).sponsorIgnore)
        assertEquals(listOf("filler"), AccountPreferences.merge(prefs, sent, Json.parseToJsonElement("{}").jsonObject).sponsorIgnore)
    }
}
