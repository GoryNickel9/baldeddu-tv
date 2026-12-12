package app.tubehaus.data

import app.tubehaus.engine.Video
import app.tubehaus.rec.Learn
import app.tubehaus.rec.Profiles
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
