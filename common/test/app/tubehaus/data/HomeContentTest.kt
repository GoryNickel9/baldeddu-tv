package app.tubehaus.data

import app.tubehaus.engine.Video
import app.tubehaus.engine.Song
import app.tubehaus.engine.parseItem
import app.tubehaus.engine.linkedVideo
import app.tubehaus.engine.obj
import app.tubehaus.engine.parse
import app.tubehaus.ui.*
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.*
import org.junit.Test

class HomeContentTest {
    private val done = Video("aaaaaaaaaaa", "Done")
    private val part = Video("bbbbbbbbbbb", "Partial")
    private val past = Video("ccccccccccc", "Import")
    private val fresh = Video("ddddddddddd", "New")
    private val all = listOf(done, part, past, fresh)

    @Test fun videoAmbientIsDisabledOnlyForTheDarkTheme() {
        assertFalse(AppTheme.DARK.videoAmbient)
        assertFalse(AppTheme.resolve(3, false).videoAmbient)
        assertTrue(AppTheme.LIGHT.videoAmbient)
        assertTrue(AppTheme.GLASS.videoAmbient)
    }

    @Test fun themesMigrateAndSyncWithoutRestoringRetiredControls() {
        assertEquals(AppTheme.DARK, AppTheme.resolve(3, false))
        for (old in listOf(0, 4)) {
            assertEquals(AppTheme.DARK, AppTheme.resolve(old, true))
            assertEquals(AppTheme.LIGHT, AppTheme.resolve(old, false))
        }
        val s = Settings(dark = 2)
        val snapshot = AccountPreferences.snapshot(s)
        assertFalse("ambient" in snapshot)
        assertEquals(JsonPrimitive("dark"), snapshot["theme"])
        val glass = AccountPreferences.merge(s, snapshot, parse("""{"theme":"spatial","ambient":false}""").obj!!)
        assertEquals(AppTheme.GLASS.id, glass.dark)
        assertEquals(JsonPrimitive("spatial"), AccountPreferences.snapshot(glass)["theme"])
        val unsupported = AccountPreferences.merge(s, snapshot, parse("""{"theme":"system"}""").obj!!)
        assertEquals(s.dark, unsupported.dark)
        val old = storeJson.decodeFromString(Settings.serializer(), """{"dark":1,"ambient":false,"nightTheme":3,"look":4}""")
        assertEquals(AppTheme.LIGHT.id, old.dark)
        assertEquals(JsonPrimitive("light"), AccountPreferences.snapshot(old)["theme"])
    }

    @Test fun revealingOriginalsDisablesDeArrowButHidingIsIndependent() {
        val old = storeJson.decodeFromString(Settings.serializer(), """{"dearrow":true,"hideThumbs":false}""")
        assertTrue(old.hideThumbs)
        val off = old.withDeArrow(false)
        assertTrue(off.hideThumbs)
        assertFalse(off.dearrow)
        val visible = old.withHiddenThumbnails(false)
        assertFalse(visible.hideThumbs || visible.dearrow)
        assertEquals(visible, off.withHiddenThumbnails(false))
        assertEquals(off, visible.withHiddenThumbnails(true))
        val enabled = visible.withDeArrow(true)
        assertTrue(enabled.dearrow && enabled.hideThumbs)
        val synced = AccountPreferences.merge(visible, AccountPreferences.snapshot(visible),
            parse("""{"dearrow":true,"hideThumbs":false}""").obj!!)
        assertTrue(synced.dearrow && synced.hideThumbs)
        assertEquals(JsonPrimitive(true), AccountPreferences.snapshot(synced)["hideThumbs"])
        val hidden = AccountPreferences.merge(visible, AccountPreferences.snapshot(visible),
            parse("""{"hideThumbs":true}""").obj!!)
        assertTrue(hidden.hideThumbs && !hidden.dearrow)
    }

    @Test fun syncPreservesTheThumbnailSwitchesAsAPair() {
        val active = Settings().withDeArrow(true)
        val visible = active.withHiddenThumbnails(false)
        val sent = AccountPreferences.snapshot(active)
        val changes = AccountPreferences.request("account", AccountPreferences.snapshot(visible), sent)["changes"].obj!!
        assertEquals(parse("""{"dearrow":false,"hideThumbs":false}""").obj, changes)
        val applied = AccountPreferences.merge(active, sent, changes)
        assertFalse(applied.dearrow || applied.hideThumbs)

        // A late response wants both switches off, but the local edit turned off only DeArrow.
        val local = active.withDeArrow(false)
        val retained = AccountPreferences.merge(local, sent, changes)
        assertTrue(retained.hideThumbs && !retained.dearrow)
        val next = AccountPreferences.request("account", AccountPreferences.snapshot(retained), retained.preferenceBaseline)
        assertEquals(parse("""{"hideThumbs":true}""").obj, next["changes"])

        val legacy = AccountPreferences.merge(active, sent, parse("""{"dearrow":true,"hideThumbs":false}""").obj!!)
        assertTrue(legacy.dearrow && legacy.hideThumbs)
        val correction = AccountPreferences.request("account", AccountPreferences.snapshot(legacy), legacy.preferenceBaseline)
        assertEquals(parse("""{"hideThumbs":true}""").obj, correction["changes"])
    }

    @Test fun statisticsRespectAccountIdentityAndPrivacy() {
        val s = Settings(server = "https://example.invalid", recAccount = "test-stats", serverUser = "owner")
        assertFalse(StatsConsent.allowed(Settings()))
        assertFalse(StatsConsent.allowed(s.copy(serverUser = "")))
        assertFalse(StatsConsent.allowed(s.copy(kids = true)))
        assertFalse(StatsConsent.allowed(s.copy(profile = "guest")))
        StatsConsent.update(s, false)
        assertFalse(StatsConsent.allowed(s))
        assertTrue(StatsConsent.allowed(s.copy(recAccount = "other")))
        assertTrue(StatsConsent.allowed(s.copy(server = "https://other.invalid")))
        StatsConsent.update(s, true)
        assertTrue(StatsConsent.allowed(s))
        assertEquals("—", statPercentage(0L, 0L))
        assertEquals("25%", statPercentage(1L, 4L))
    }

    @Test fun accountMetricsUseTheCorrectDenominators() {
        val stats = parse("""{"shown":20,"opened":3,"channels":7,"longPercent":140,"longViews":2,"longComplete":1}""").obj!!
        assertEquals(listOf("20", "15%", "0%", "0%", "7", "70%", "50%", "—", "—", "0"),
            homeMetricRows(stats).map { it.second })
    }

    @Test fun homeFiltersFollowSubscriptionOrderAndDoNotConfuseNamesWithModes() {
        val groups = listOf(SubGroup("News", listOf("two", "gone")), SubGroup("All"), SubGroup("new", listOf("one")))
        val lib = Library(groups = groups, subs = mapOf("one" to Sub(), "two" to Sub()))
        val choices = homeChoices(groups)
        assertEquals(listOf(HomeChoice(0), HomeChoice(3, "News"), HomeChoice(3, "All"), HomeChoice(3, "new"),
            HomeChoice(3), HomeChoice(2), HomeChoice(1)), choices)
        assertEquals(listOf(0, 3, 2, 1), homeChoices(emptyList()).map { it.mode })
        assertEquals(setOf("two"), homeChannels(lib, choices[1]))
        assertEquals(emptySet<String>(), homeChannels(lib, choices[2]))
        assertEquals(setOf("one", "two"), homeChannels(lib, choices[4]))
        assertNull(homeChannels(lib.copy(groups = emptyList()), choices[1]))
        assertEquals("new", homeChoices(groups.reversed())[1].group)
    }

    @Test fun groupUploadsAreSortedAndKeepTheHomeExclusions() {
        val old = part.copy(channelId = "one", publishedAt = 10)
        val newer = fresh.copy(channelId = "two", publishedAt = 30)
        val hidden = past.copy(channelId = "one", publishedAt = 20)
        val watched = done.copy(channelId = "one", publishedAt = 40)
        val feed = listOf(old, newer, hidden, watched, old, newer.copy(id = "ttttttttttt", short = true),
            old.copy(id = "uuuuuuuuuuu", music = true), old.copy(id = "vvvvvvvvvvv", members = true))
        val taste = Taste(hiddenVideos = listOf(hidden.id))
        val rows = recentUploads(feed, setOf("one", "two"), taste)
        assertEquals(listOf(watched, newer, old), rows)
        val completed = Watched.completed(Library(hist = listOf(watched.meta())))
        assertEquals(listOf(newer, old), rows.filterNot { it.id in completed })
        assertEquals(listOf(watched, old), recentUploads(feed, setOf("one"), taste))
        assertTrue(recentUploads(feed, setOf("one"), taste.copy(hiddenChannels = listOf("one"))).isEmpty())
        assertTrue(recentUploads(feed, emptySet(), taste).isEmpty())
    }

    @Test fun homeShortsAreLimitedAfterFilteringWithoutTruncatingTheFeed() {
        val clips = (1..12).map { Video(it.toString().padStart(11, '0'), "Clip $it", short = true) }
        val preview = homeShortsPreview(listOf(clips[1]) + clips) { it != clips.first() }
        assertEquals(clips.drop(1).take(4), preview)
        assertEquals(12, clips.size)
        assertEquals(clips.take(2), homeShortsPreview(clips) { it in clips.take(2) })
        assertTrue(homeShortsPreview(clips) { false }.isEmpty())
    }

    @Test fun mixedHomeRowsShareFourShortsAndKeepAllOrdinaryVideos() {
        val clips = all.map { it.copy(id = "s" + it.id.drop(1), short = true) }
        val extra = done.copy(id = "eeeeeeeeeee", short = true)
        val rec = limitHomeShorts(listOf(done) + clips.take(2))
        val subs = limitHomeShorts(clips + extra + all.drop(1), rec)
        assertEquals(clips, (rec + subs).filter { it.short })
        assertEquals(all, (rec + subs).filterNot { it.short })
        assertEquals(clips + all, limitHomeShorts(clips + extra + all))
    }

    @Test fun continueAndResumeIncludeExactlyEightyPercentAndDoNotMarkWatched() {
        val video = part.copy(lengthSec = 100)
        fun libraryAt(seconds: Long) = Library(hist = listOf(video.meta()), pos = mapOf(video.id to listOf(seconds, 100L)))
        for (elapsed in listOf(79L, 80L)) {
            val lib = libraryAt(elapsed)
            assertEquals(video, resumeCandidate(lib, Settings()))
            assertEquals(video, resumeShortcut(lib, null))
            assertEquals(video, resumeShortcut(lib, video))
        }
        val later = libraryAt(81L)
        assertNull(resumeCandidate(later, Settings()))
        assertNull(resumeShortcut(later, null))
        assertNull(resumeShortcut(later, video))
        assertFalse(Watched.isWatched(later, video.id))
        assertEquals(listOf(81L, 100L), later.pos[video.id])
        assertFalse(pastResumeLimit(listOf(80L, 101L)))
        assertTrue(pastResumeLimit(listOf(81L, 101L)))
        assertTrue(pastResumeLimit(listOf(81L, 0L), video.lengthSec))
    }

    @Test fun continueWatchingSkipsShortsAndMusicButKeepsShortOrdinaryVideos() {
        val clip = done.copy(short = true, lengthSec = 120)
        val song = Song(past.id, "Song", "Artist", lengthSec = 180).video()
        val ordinary = part.copy(lengthSec = 90)
        val items = listOf(clip, song, ordinary)
        val lib = Library(hist = items.map { it.meta() }, pos = items.associate { it.id to listOf(30L, it.lengthSec.toLong()) })
        val decoded = storeJson.decodeFromString(Library.serializer(), storeJson.encodeToString(Library.serializer(), lib))
        assertTrue(decoded.hist.first().video().short)
        assertTrue(decoded.hist[1].video().music)
        assertTrue(Watched.mergeHistoryMeta(clip.meta(), done.meta(), done.id, 0).short)
        assertEquals(ordinary, resumeCandidate(decoded, Settings()))
        assertNull(resumeCandidate(decoded.copy(hist = decoded.hist.take(2)), Settings()))
        assertNull(resumeCandidate(decoded, Settings(continueHome = false)))
        assertNull(resumeCandidate(decoded, Settings(resumeHidden = ordinary.id)))
    }

    @Test fun videoFormatComesFromYouTubeAndSurvivesImports() {
        fun renderer(extra: String) = parseItem("videoRenderer",
            parse("""{"videoId":"aaaaaaaaaaa","lengthSeconds":"28",$extra}""")) as Video
        assertFalse(renderer(""""title":{"simpleText":"Clip"}""").short)
        assertTrue(renderer(""""navigationEndpoint":{"reelWatchEndpoint":{}}""").short)
        assertFalse(renderer(""""short":false,"title":{"simpleText":"Clip #shorts"}""").short)
        assertTrue(linkedVideo(done.id, "https://youtube.com/shorts/" + done.id).short)
        val takeout = Transfer.parse("""[
            {"titleUrl":"https://www.youtube.com/shorts/aaaaaaaaaaa"},
            {"titleUrl":"https://www.youtube.com/watch?v=bbbbbbbbbbb","header":"YouTube Music"},
            {"titleUrl":"https://music.youtube.com/watch?v=ccccccccccc"},
            {"titleUrl":"https://www.youtube.com/watch?v=ddddddddddd","title":"Watched #Shorts"}
        ]""").hist
        assertEquals(listOf(true, false, false, true), takeout.map { it.short })
        assertEquals(listOf(false, true, true, false), takeout.map { it.music })
        val picked = serverPicks(parse("""{"items":[
            {"id":"aaaaaaaaaaa","title":"Clip","short":true},
            {"id":"bbbbbbbbbbb","title":"Music","music":true},
            {"id":"ccccccccccc","title":"Regular","len":30}
        ]}""").obj!!, emptySet())
        assertEquals(listOf(past.id), picked?.map { it.id })
    }

    @Test fun historyAndRelatedAgreeWithServerAndUnmark() {
        val lib = Library(hist = listOf(part.meta(), past.meta()), pos = mapOf(
            done.id to listOf(93L, 100L), part.id to listOf(92L, 100L)))
        val wire = parse("""{"history":["bbbbbbbbbbb","ccccccccccc","eeeeeeeeeee"],
            "aaaaaaaaaaa":[93,100],"bbbbbbbbbbb":[92,100]}""").obj!!
        val seen = setOf(done.id, past.id)
        assertEquals(seen, Watched.completed(lib))
        assertEquals(seen, serverWatched(all.map { it.id }.toSet(), wire))
        assertEquals(listOf(part, fresh), all.filter { Watched.showRelated(lib, it, null) })
        assertEquals(fresh, Watched.nextRelated(lib, all, part.id))
        val marked = Watched.applyWatched(lib, fresh, true, 10L)
        assertNull(Watched.nextRelated(marked, all, part.id))
        assertEquals(seen, Watched.completed(Watched.applyWatched(marked, fresh, false, 11L)))
    }

    @Test fun rankingCannotBringBackHistoryOrDuplicates() {
        val data = parse("""{"items":[{"id":"ccccccccccc","title":"Import"},
            {"id":"ddddddddddd","title":"New"},{"id":"ddddddddddd","title":"Duplicate"},
            {"id":"bad","title":"Bad"}]}""").obj!!
        assertEquals(listOf(fresh.id), serverPicks(data, setOf(past.id))!!.map { it.id })
        assertNull(serverPicks(JsonObject(emptyMap()), emptySet()))
        assertTrue(musicVideo(fresh.copy(author = "Test - Topic")))
        assertFalse(musicVideo(fresh))
        assertTrue(needsTitleTranslation("\u65e5\u672c\u8a9e", "it"))
        assertFalse(needsTitleTranslation("Un titolo in italiano", "it"))
    }

    @Test fun sharesAreValidatedBeforeSaving() {
        val mix = homeSources.zip(listOf(35,25,20,15,5)).toMap()
        assertTrue(validMix(mix))
        assertEquals(5, mixRequest(true, mix)["homeMix"].obj!!.size)
        assertFalse(validMix(mix - "related"))
        assertFalse(validMix(mix + ("related" to 15)))
        assertFalse(validMix(mix + mapOf("related" to 19, "interests" to 36)))
        assertFalse(mixRequest(false, mix).containsKey("homeMix"))
    }

    @Test fun preferencesSyncDoesNotOfferAWatchedHomeOverride() {
        val s = Settings(homeStart = 3, translateTitles = true)
        val snapshot = AccountPreferences.snapshot(s)
        assertEquals(JsonPrimitive("recent"), snapshot["homeStart"])
        assertFalse("watchedLists" in snapshot)
        assertTrue(listOf("watchedHome", "showWatchedRelated", "translateTitles", "aiSlop").none { it in snapshot })
        val request = AccountPreferences.request("a", snapshot, JsonObject(snapshot - "homeStart"))
        assertEquals(snapshot["homeStart"], request["seed"].obj!!["homeStart"])
        assertFalse("homeStart" in request["changes"].obj!!)
        val received = parse("""{"homeStart":"discover","watchedLists":"show","homeMusic":false}""").obj!!
        val merged = AccountPreferences.merge(s, snapshot, received)
        assertEquals(1, merged.homeStart)
        assertFalse(merged.homeMusic)
        assertTrue(merged.translateTitles)
    }
}
