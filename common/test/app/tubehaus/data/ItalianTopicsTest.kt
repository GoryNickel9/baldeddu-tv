package app.tubehaus.data

import app.tubehaus.engine.Video
import app.tubehaus.rec.Learn
import app.tubehaus.rec.Profiles
import app.tubehaus.rec.forRanking
import app.tubehaus.rec.forShorts
import app.tubehaus.rec.genericInterest
import app.tubehaus.rec.videoWords
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okio.Path.Companion.toOkioPath
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class ItalianTopicsTest {
    private val channel = "UC" + "a".repeat(22)
    private val video = Video("LLLLLLLLLLL", "Noi siamo gli autori della partita #devi", "Siamo", channel, 600)

    @Test
    fun titlesAndTagsMatchTheServer() {
        assertEquals(listOf("autori", "impresa", "strategia"),
            Learn.words("Noi siamo gli autori dell’impresa e tu devi avere una strategia"))
        assertEquals(listOf("detto", "amici", "ai", "cinema"),
            Learn.words("Hai detto ai tuoi amici che l’AI sarà nel cinema"))
        assertEquals(listOf("primi", "torino", "devoluzione", "calcio"),
            Learn.words("Eravamo fra i primi: Torino, devoluzione e calcio"))
        assertEquals(listOf("coppa del mondo", "pasta", "ai"),
            Learn.tokens("#siamo #Devi! #pasta #AI", listOf("del", "IO", "coppa del mondo", "ai")))
        assertTrue(Learn.words("Ai tuoi").isEmpty())
        assertTrue(Learn.tokens("#Ai #ai", listOf("ai", "loro", "DOVRESTI")).isEmpty())
        assertEquals(listOf("아이유", "요리", "브이로그"), Learn.words("아이유의 요리 브이로그"))
    }

    @Test
    fun filtersBothDirectionsAndKeepsChannelNamesAndExplicitChoices() {
        val old = mapOf("siamo" to 3.0, "devi" to 0.7, "ai" to 2.0, "coppa del mondo" to 4.0)
        val taste = Taste(ch = mapOf(channel to 3.0), names = mapOf(channel to "Siamo"), kw = old,
            kwTime = mapOf("wdm" to old), searched = old, manualTopics = setOf("siamo"))
        val valid = setOf("ai", "coppa del mondo")
        val uploaded = RecSync.mergeBody(taste)!!
        assertEquals(valid, uploaded.getValue("kw").jsonObject.keys)
        assertEquals("Siamo", uploaded.getValue("names").jsonObject.getValue(channel).jsonPrimitive.content)
        assertNull(RecSync.mergeBody(Taste(kw = mapOf("devi" to 2.0))))
        val incoming = storeJson.parseToJsonElement("""{"kw":{"devi":2,"siamo":8,"ai":1,"coppa del mondo":2}}""").jsonObject
        val pulled = RecSync.takeOver(taste, incoming, 123L)
        assertEquals(valid + "siamo", pulled.kw.keys)
        assertEquals(3.0, pulled.kw["siamo"])
        assertEquals(valid, pulled.kwTime.getValue("wdm").keys)
        assertEquals(valid, pulled.searched.keys)
        val event = RecSync.event(video, listOf("devi", "coppa del mondo", "Ai", "AI"), 200.0, 600.0,
            liked = false, disliked = false, short = false)!!
        assertEquals(listOf("coppa del mondo", "AI"), event.getValue("keywords").jsonArray.map { it.jsonPrimitive.content })
        assertEquals(video.title, event.getValue("title").jsonPrimitive.content)
    }

    @Test
    fun genericExpressionsDoNotHideSpecificPhrases() {
        assertTrue(genericInterest("mio figlio"))
        assertTrue(genericInterest("avrei voluto"))
        assertFalse(genericInterest("amici di scuola"))
    }

    @Test
    fun automaticGenericInterestsStayOutOfVideosButNotShorts() {
        val dir = Files.createTempDirectory("tubehaus-video-words").toFile()
        try {
            val store = Store(dir.toOkioPath())
            val v = video.copy(title = "Mangiare #amici esempio calcio")
            val tags = listOf("fare", "coppa del mondo")
            Learn.searched(store, "amici mangiare calcio")
            Learn.learn(store, v, tags, 590.0, 600.0)
            val picked = store.taste.value
            assertEquals(setOf("calcio", "coppa del mondo"), picked.kw.keys)
            assertFalse(picked.kwTime.values.any { "amici" in it || "mangiare" in it })
            val sent = RecSync.event(v, tags, 590.0, 600.0, false, false, false)!!
            assertEquals(listOf("coppa del mondo"), sent.getValue("keywords").jsonArray.map { it.jsonPrimitive.content })
            Learn.learn(store, v.copy(short = true), tags, 15.0, 15.0)
            val shared = store.taste.value
            assertTrue("amici" in shared.forShorts().kw)
            assertFalse("amici" in shared.videoWords())
            assertFalse("amici" in shared.forRanking(false, 0).kw)
            assertFalse("amici" in RecSync.mergeBody(shared)!!.getValue("kw").jsonObject)
            Learn.pickTopics(store, listOf("Amici"))
            val score = store.taste.value.kw.getValue("amici")
            Learn.learn(store, v, tags, 590.0, 600.0)
            assertEquals(score, store.taste.value.videoWords()["amici"])
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun explicitVideoScoresKeepTheirBaseAndAdjustmentAcrossSync() {
        val backup = storeJson.parseToJsonElement("""{
            "personal_v4":{"removed_long":["calcio"],"long":{"amici":0,"fare":-1,"persone":null}},
            "format_profiles_v1":{
                "at":123,"long":{"kw":{"amici":2,"fare":5,"mangiare":8,"calcio":9,"persone":8,"coppa del mondo":3}},
                "short":{"kw":{"amici":5,"mangiare":6}},
                "history":{"long":{"kw":{"amici":1,"mangiare":1}},"short":{"kw":{"mangiare":1}}}
            }
        }""").jsonObject
        val t = RecSync.takeOver(Taste(), backup, 123)
        val again = RecSync.takeOver(t, backup, 123)
        assertEquals(mapOf("amici" to 3.0, "fare" to 4.0, "coppa del mondo" to 3.0), again.forRanking(false, 123).kw)
        assertEquals(mapOf("amici" to 5.0, "mangiare" to 7.0), again.forShorts().forRanking(true, 123).kw)
    }

    @Test
    fun migrationLearningSwitchesAndProfileTransfers() {
        val dir = Files.createTempDirectory("tubehaus-italian-topics").toFile()
        try {
            val old = """{"kw":{"devi":4,"siamo":3,"pasta":2},"kwTime":{"wdm":{"devi":2}},"searched":{"DEVI":1}}"""
            File(dir, "taste.json").writeText(old)
            File(dir, "taste-own.json").writeText(old)
            File(dir, "profiles.json").writeText("""{"sport":$old}""")
            val store = Store(dir.toOkioPath())
            for (taste in listOf(store.taste.value, store.ownTaste.value!!, store.profiles.value.getValue("sport"))) {
                assertEquals(mapOf("pasta" to 2.0), taste.kw)
                assertEquals(mapOf("devi" to 4.0, "siamo" to 3.0), taste.archivedTerms)
                assertTrue(taste.kwTime.getValue("wdm").isEmpty())
                assertTrue(taste.searched.isEmpty())
            }
            Learn.searched(store, "Devi essere adesso")
            Learn.learn(store, video, listOf("siamo", "nella"), 590.0, 600.0)
            assertEquals(setOf("pasta", "adesso", "autori", "partita"), store.taste.value.kw.keys)
            assertEquals("Siamo", store.taste.value.names[channel])
            Learn.pickTopics(store, listOf("Devi", "Coppa del mondo"))
            Profiles.switch(store, "sport")
            assertFalse("devi" in store.taste.value.kw)
            Profiles.switch(store, "")
            assertEquals(4.0, store.taste.value.kw["devi"])
            val text = Profiles.export(store, "").second.decodeToString()
            assertFalse("archivedTerms" in text)
            val imported = Profiles.import(store, text, "imported")!!
            assertEquals(4.0, store.profiles.value.getValue(imported).kw["devi"])
            val other = store.addPerson("Second")
            File(dir, "people/$other").mkdirs()
            File(dir, "people/$other/taste.json").writeText(old)
            store.switchPerson(other)
            assertEquals(mapOf("pasta" to 2.0), store.taste.value.kw)
            store.switchPerson("")
            assertTrue(store.taste.value.kw.keys.containsAll(listOf("devi", "coppa del mondo")))
        } finally {
            dir.deleteRecursively()
        }
    }
}
