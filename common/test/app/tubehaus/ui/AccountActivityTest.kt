package app.tubehaus.ui

import app.tubehaus.data.Settings
import app.tubehaus.data.AccountPreferences
import app.tubehaus.data.Store
import app.tubehaus.data.Transfer
import java.nio.file.Files
import okio.Path.Companion.toOkioPath
import app.tubehaus.engine.Video
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

class AccountActivityTest {
    private val video = Video("abcdefghijk", "Private title", "Channel", "UC" + "k".repeat(22), lengthSec = 10)
    private val playing = PlayerState(videoId = video.id, durationMs = 10_000, playing = true)
    private fun List<JsonObject>.countMetric(key: String) = sumOf { it[key]?.jsonPrimitive?.int ?: 0 }

    @Test fun countOnlyPlaybackAndNeverInflateBySeekingOrReplaying() {
        val events = mutableListOf<JsonObject>()
        val clock = ActivityPlayback(video, "video") { events.add(it) }
        clock.sample(playing.copy(buffering = true), 0)
        clock.sample(playing.copy(videoId = "other"), 500)
        assertTrue(events.isEmpty())
        clock.sample(playing, 1000)
        clock.sample(playing.copy(positionMs = 9900), 2000)
        clock.sample(playing.copy(playing = false), 3000)
        assertEquals(2, events.countMetric("seconds"))
        assertEquals(0, events.countMetric("finished"))
        clock.sample(playing, 60_000)
        clock.sample(playing.copy(speed = 2f), 63_000)
        assertEquals(1, events.countMetric("finished"))
        clock.sample(playing.copy(ended = true, playing = false), 64_000)
        clock.sample(playing, 70_000)
        clock.sample(playing, 71_000)
        clock.close()
        clock.close()
        assertEquals(7, events.countMetric("seconds"))
        assertEquals(1, events.countMetric("views"))
        assertEquals(1, events.countMetric("finished"))
        assertEquals("video", events.first()["kind"]?.jsonPrimitive?.content)
        assertTrue(events.all { it["channel"] == JsonPrimitive(video.channelId) })
    }

    @Test fun skippedShortOnlyOnEarlyDeparture() {
        for (elapsed in listOf(1000L, 1999L, 2000L, 3000L)) {
            val events = mutableListOf<JsonObject>()
            val clock = ActivityPlayback(video, "shorts") { events.add(it) }
            clock.sample(playing, 0)
            clock.sample(playing, elapsed)
            clock.close()
            clock.close()
            assertEquals(if (elapsed < 2000) 1 else 0, events.countMetric("skipped"))
            assertEquals(1, events.countMetric("views"))
        }
    }

    @Test fun boundedCountersExcludeClientSecretsAndVideoIdentity() {
        val events = mutableListOf<JsonObject>()
        val clock = ActivityPlayback(video.copy(channelId = "not-a-channel"), "video") { events.add(it) }
        for (n in 0..400) clock.sample(playing, n * 1000L)
        clock.close()
        assertEquals(400, events.countMetric("seconds"))
        for (event in events) {
            assertFalse("channel" in event || "name" in event)
            assertTrue((event["seconds"]?.jsonPrimitive?.int ?: 0) in 0..300)
        }
        val device = "a".repeat(32)
        val payload = activityBatch("user", events, device, "Android")
        assertEquals(setOf("account", "batch", "events", "device", "deviceName"), payload.keys)
        assertEquals(JsonPrimitive(device), payload["device"])
        assertEquals(JsonPrimitive("Android"), payload["deviceName"])
        assertFalse(payload.toString().contains(video.id))
        assertFalse(payload.toString().contains(video.title))
        assertNotEquals(payload["batch"], activityBatch("user", events, device, "Android")["batch"])
        assertTrue(runCatching { activityBatch("user", List(101) { events.first() }, device, "Android") }.isFailure)
    }

    @Test fun statisticsDeviceIsLocalPersistentAndScopedToServerAndAccount() {
        val dir = Files.createTempDirectory("tubehaus-device").toFile()
        try {
            val store = Store(dir.toOkioPath())
            val base = "https://example.invalid"
            val device = store.statsDevice(base, "owner")
            assertTrue(statsDevicePattern.matches(device))
            assertEquals(device, store.statsDevice("$base/", "owner"))
            assertNotEquals(device, store.statsDevice(base, "someone"))
            assertNotEquals(device, store.statsDevice("https://other.invalid", "owner"))
            assertFalse(AccountPreferences.snapshot(store.settings.value).toString().contains(device))
            assertFalse(Transfer.exportFile(store.lib.value, "tubehaus").second.decodeToString().contains(device))
            store.flush()
            assertEquals(device, Store(dir.toOkioPath()).statsDevice(base, "owner"))
        } finally { dir.deleteRecursively() }
    }

    @Test fun deviceFilterKeepsLocalAndAllEvenBeforeTheFirstEvent() {
        val local = "1".repeat(32)
        val remote = "2".repeat(32)
        val data = buildJsonObject {
            putJsonArray("devices") {
                for (id in listOf(local, remote, "bad/id")) addJsonObject { put("id", id); put("name", "Desktop") }
            }
        }
        assertEquals(listOf("", local), statsDevices(null, local).map { it.first })
        val choices = statsDevices(data, local)
        assertEquals(listOf("", local, remote), choices.map { it.first })
        assertTrue(choices[1].second.startsWith("Desktop · "))
        assertEquals("Desktop", choices.last().second)
        assertEquals("Studio", deviceAliasRequest("owner", remote, " Studio ")["alias"].toString().trim('"'))
        assertEquals("", deviceAliasRequest("owner", local, " ")["alias"].toString().trim('"'))
        assertTrue(runCatching { deviceAliasRequest("owner", "", "Tablet") }.isFailure)
        assertTrue(runCatching { deviceAliasRequest("owner", remote, "a".repeat(49)) }.isFailure)
        assertEquals("?period=7d", statsQuery("7d", ""))
        assertEquals("?period=30d&device=$remote", statsQuery("30d", remote))
        assertTrue(runCatching { statsQuery("today", "bad&id") }.isFailure)
    }

    @Test fun localDeduplicationExpiresAndSeparatesEventTypes() {
        val seen = ActivitySeen()
        assertTrue(seen.first("shown/id", 0))
        assertFalse(seen.first("shown/id", 60_000))
        assertTrue(seen.first("opened/id", 60_000))
        assertTrue(seen.first("shown/id", 30 * 60_000))
    }

    @Test fun homeThresholdAndLanesAreExplicit() {
        assertEquals(1000L, HOME_DWELL_MS)
        assertFalse(halfVisible(100, 100, 50f, 90f))
        assertTrue(halfVisible(100, 100, 50f, 100f))
        assertFalse(halfVisible(0, 100, 0f, 100f))
        assertEquals(HomeSlot("all", 4, "unknown"), homeSlot(video, HomeChoice(0), 4))
        assertEquals(HomeSlot("new", 1, "interests"), homeSlot(video.copy(homeSource = "kw"), HomeChoice(2), 1))
        assertEquals(HomeSlot("group", 1, "subscriptions"), homeSlot(video, HomeChoice(3, "Private"), 1))
        assertEquals(HomeSlot("recent", 2, "subscriptions"), homeSlot(video, HomeChoice(3), 2))
        assertEquals(HomeSlot("discover", 2, "trending"), homeSlot(video.copy(homeSource = "pop"), HomeChoice(1), 2))
        assertEquals(HomeSlot("shorts", 1, "shorts"), homeSlot(video.copy(short = true), HomeChoice(0), 1))
        assertNull(homeSlot(video, HomeChoice(0), 0))
        assertNull(homeSlot(video.copy(music = true), HomeChoice(0), 1))
    }

    @Test fun qualifiedCardOpensAndLinksPlaybackOnlyOnce() {
        val home = HomeActivity("alice", "android")
        val slot = HomeSlot("all", 7, "interests")
        assertNull(home.open(video.id, true, 0))
        val shown = home.show(video, slot, 1000)
        assertEquals("98979b209f20e718703ccb46ee519cc8f8233300d9adb5a31f1dfe9cfc72f295", shown["item"]!!.jsonPrimitive.content)
        assertFalse(shown.toString().contains(video.id))
        assertFalse(shown.toString().contains(video.title))
        assertFalse(shown.toString().contains("alice"))
        val token = shown["impression"]!!.jsonPrimitive.content
        assertTrue(token.matches(Regex("[a-f0-9]{32}")))
        assertEquals(shown["impression"], home.open(video.id, true, 1500)?.get("impression"))
        home.leave(video.id, shown)
        assertEquals(token, home.playback(video.id, 2000))
        assertNull(home.playback(video.id, 2001))
        assertNull(home.open(video.id, true, 2001))
        val other = HomeActivity("bob", "android").show(video, slot, 1000)
        assertNotEquals(shown["item"], other["item"])
    }

    @Test fun noStaleAttributionAcrossCardsOrScreens() {
        val home = HomeActivity("alice", "android")
        val slot = HomeSlot("all", 1, "unknown")
        val first = home.show(video, slot, 0)
        home.leave(video.id, first)
        assertNull(home.open(video.id, true, 100))
        val second = home.show(video.copy(live = true), slot, 200)
        assertEquals(JsonPrimitive("live"), second["format"])
        home.leave(video.id, first)
        assertEquals(second["impression"], home.open(video.id, true, 300)?.get("impression"))
        assertNull(home.playback("different", 400))
        assertNull(home.playback(video.id, 500))
        home.show(video, slot, 600)
        assertNull(home.open(video.id, false, 700))
        assertNull(home.open(video.id, true, 600 + 20 * 60_000L))
    }

    @Test fun anonymousKidsAndPrivateViewsNeverEnterTheQueue() {
        val s = Settings(server = "https://example.invalid", recAccount = "account-test", serverToken = "test")
        assertTrue(activityAllowed(s, false))
        assertFalse(activityAllowed(s, true))
        assertFalse(activityAllowed(s.copy(historyOff = true), false))
        assertFalse(activityAllowed(s.copy(kids = true), false))
        assertFalse(activityAllowed(s.copy(profile = "guest"), false))
        assertFalse(activityAllowed(s.copy(recAccount = null), false))
        assertFalse(activityAllowed(s.copy(recAccount = ""), false))
        assertFalse(activityAllowed(s.copy(serverToken = ""), false))
    }
}
