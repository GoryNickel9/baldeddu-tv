package app.tubehaus.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import app.tubehaus.data.Library
import app.tubehaus.data.RecSync
import app.tubehaus.data.SubGroup
import app.tubehaus.data.Taste
import app.tubehaus.data.Watched
import app.tubehaus.engine.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObject

internal const val HOME_SHORTS_LIMIT = 4

/** Cap the visible preview only. A blocked or watched Short must not consume a slot. */
internal fun homeShortsPreview(candidates: List<Video>, visible: (Video) -> Boolean): List<Video> =
    candidates.asSequence().filter(visible).distinctBy { it.id }.take(HOME_SHORTS_LIMIT).toList()

/** TV can mix Shorts into more than one row. Share the four slots across the Home page. */
internal fun <T : Item> limitHomeShorts(items: List<T>, alreadyShown: List<Video> = emptyList()): List<T> {
    val shorts = alreadyShown.filter { it.short }.mapTo(hashSetOf()) { it.id }
    return items.filter { it !is Video || !it.short || (shorts.size < HOME_SHORTS_LIMIT && shorts.add(it.id)) }
}

/** A Takeout import can contain more IDs than the 20,000 history entries on the device.
 * Query only IDs in the current selection, using the same account endpoint as the browser. */
internal fun serverWatched(ids: Set<String>, response: JsonObject, ordinary: Set<String> = ids): Set<String> {
    val history = response["history"].arr.mapNotNull { it.str }.toSet()
    return ids.filterTo(mutableSetOf()) { id ->
        val p = response[id].arr
        val len = p.getOrNull(1)?.long ?: 0L
        val position = listOf(p.firstOrNull()?.long ?: 0L, len)
        if (id in ordinary) id in history || Watched.excludesPosition(position)
        else if (len > 0) Watched.isWatchedPos(position) else id in history
    }
}

private fun AppState.historyEndpoint() = sync.endpoint()?.takeIf {
    val s = store.settings.value
    s.profile.isEmpty() && !s.kids && !store.incognito.value
}

internal suspend fun AppState.checkHistory(ids: Set<String>, ordinary: Set<String> = ids): Set<String> {
    val endpoint = historyEndpoint() ?: return emptySet()
    val (base, headers) = endpoint
    val watched = mutableSetOf<String>()
    try {
        withTimeoutOrNull(2500) {
            for (batch in ids.chunked(100)) {
                if (historyEndpoint() != endpoint) break
                val url = "$base/api/p/yt/pos?history=1&ids=" + batch.joinToString(",")
                val response = parse(Net.get(url, headers)).obj ?: continue
                watched.addAll(serverWatched(batch.toSet(), response, ordinary))
            }
        }
    } catch (e: CancellationException) { throw e }
    catch (_: Exception) { /* Offline devices still apply the synced library. */ }
    return if (historyEndpoint() == endpoint) watched else emptySet()
}

internal suspend fun AppState.unseenShorts(items: List<Video>): List<Video> {
    if (items.isEmpty()) return emptyList()
    val ids = items.map { it.id }.filter(Watched::isValidVideoId).toSet()
    val excluded = checkHistory(ids, emptySet()) + Watched.completed(store.lib.value)
    return items.filter { it.id in ids && it.id !in excluded }
}

internal suspend fun AppState.checkRelated(page: Page<Item>): Page<Item> {
    val ids = page.items.filterIsInstance<Video>().map { it.id }.filter(Watched::isValidVideoId).toSet()
    val excluded = checkHistory(ids, page.items.filterIsInstance<Video>().filterNot { it.short }.mapTo(hashSetOf()) { it.id })
    return page.copy(items = page.items.filterNot { it is Video && it.id in excluded })
}

/** Only recheck the additional IDs as a list grows. The library below stays authoritative offline. */
@Composable
internal fun accountExclusions(app: AppState, candidates: List<Item>, pending: Boolean = true,
                               recommendations: Boolean = true): Set<String> {
    val s by app.store.settings.state.collectAsState()
    val privateTab by app.store.incognito.collectAsState()
    if (candidates.isEmpty() || privateTab || s.kids || s.profile.isNotEmpty() || !app.sync.connected) return emptySet()
    val syncedAt by app.sync.syncedAt.collectAsState()
    val checked = remember(s.server, s.recAccount, s.serverUser) { mutableStateMapOf<String, Pair<Long, Boolean>>() }
    val ids = candidates.filterIsInstance<Video>().map { it.id }.filter(Watched::isValidVideoId).toSet()
    val ordinary = candidates.filterIsInstance<Video>().filter {
        !it.short && (recommendations || it.section.isNotEmpty())
    }.mapTo(hashSetOf()) { it.id }
    LaunchedEffect(ids, ordinary, s.server, s.recAccount, s.serverUser, syncedAt) {
        val missing = ids.filterTo(mutableSetOf()) { checked[it]?.first != syncedAt }
        if (missing.isNotEmpty()) {
            val seen = app.checkHistory(missing, ordinary)
            checked.putAll(missing.associateWith { syncedAt to (it in seen) })
        }
    }
    return ids.filterTo(mutableSetOf()) { checked[it]?.second ?: pending }
}

/** Recheck the live library at display time, even for an old Home snapshot or a TV shelf. */
@Composable
internal fun homeVisibility(app: AppState, candidates: List<Item> = emptyList()): (Video) -> Boolean {
    val library by app.store.lib.state.collectAsState()
    val prefs by app.store.settings.state.collectAsState()
    val watched = remember(library) { Watched.completed(library) }
    val videos = remember(library) { Watched.excludedVideos(library) }
    val excluded = accountExclusions(app, candidates)
    val slop = aiSlopSet(app)
    return { v ->
        v.id !in (if (v.short) watched else videos) && v.id !in excluded && !blockedBy(prefs.blockWords, v) && v.channelId !in slop
    }
}

internal fun serverPicks(data: JsonObject, skip: Set<String>, shorts: Boolean = false): List<Video>? {
    if (data.at("items") !is kotlinx.serialization.json.JsonArray) return null
    return data.at("items").arr.mapNotNull { item ->
        val id = item.at("id").str?.takeIf(Watched::isValidVideoId) ?: return@mapNotNull null
        if (id in skip) return@mapNotNull null
        Video(id, item.at("title").str ?: return@mapNotNull null,
            author = item.at("author").str.orEmpty(), channelId = item.at("authorId").str.orEmpty(),
            lengthSec = item.at("len").int ?: 0, views = item.at("views").long ?: 0L,
            publishedAt = item.at("published").long ?: 0L,
            live = item.at("live").bool, upcoming = item.at("upcoming").bool,
            homeSource = item.at("mixSource").str ?: item.at("why").str.orEmpty(),
            short = item.at("short").bool || item.at("isShort").bool, music = item.at("music").bool)
            .takeUnless { it.short != shorts || it.music }
    }.distinctBy { it.id }
}

/** Mode numbers are shared with the existing Home startup preference. A group is a
 * temporary filter on recent subscriptions, independent from the Subscriptions tab. */
internal data class HomeChoice(val mode: Int, val group: String? = null) {
    fun label() = group ?: when (mode) {
        1 -> daText("Scopri", "Discover")
        2 -> daText("Nuovi per te", "New to you")
        3 -> daText("Caricati di recente", "Recently uploaded")
        else -> daText("Tutti", "All")
    }
}

internal fun homeChoices(groups: List<SubGroup>) = buildList {
    add(HomeChoice(0))
    for (group in groups.distinctBy { it.name }) if (group.name.isNotBlank()) add(HomeChoice(3, group.name))
    add(HomeChoice(3))
    add(HomeChoice(2))
    add(HomeChoice(1))
}

/** A deleted group is distinct from an empty group. Never show unrelated uploads for either. */
internal fun homeChannels(lib: Library, choice: HomeChoice): Set<String>? {
    if (choice.group == null) return lib.subs.keys
    val group = lib.groups.firstOrNull { it.name == choice.group } ?: return null
    return group.channels.intersect(lib.subs.keys)
}

internal fun recentUploads(items: List<Video>, channels: Set<String>, taste: Taste): List<Video> {
    val blocked = taste.hiddenChannels.toSet()
    val dismissed = taste.hiddenVideos.toSet()
    return items.asSequence().filter {
        it.channelId in channels && it.channelId !in blocked && it.id !in dismissed &&
            !it.music && !it.short && !it.members && Watched.isValidVideoId(it.id)
    }.sortedByDescending { it.publishedAt }.distinctBy { it.id }.toList()
}

/** Only an opted-in primary profile can use the account's ranked Home. */
internal suspend fun AppState.homeRecommendations(n: Int, skip: Set<String> = emptySet(), reserve: Int = 0): List<Video> {
    val s = store.settings.value
    if (subscriptionsOnly) {
        val done = Watched.excludedVideos(store.lib.value)
        return feed.all().filter { !it.short && it.id !in skip && it.id !in done }.take(n)
    }
    val endpoint = sync.endpoint()
    if (endpoint != null && RecSync.on(s) && s.recLearn && !s.kids && !store.incognito.value) {
        val (base, headers) = endpoint
        val related = if ("related" in s.homeHidden) 0 else 1
        val trends = if (s.homeTrending && !s.homeFocused) 1 else 0
        val query = "n=200&region=" + InnerTube.gl + "&hl=" + InnerTube.hl + "&rel=" + related + "&trend=" + trends
        val response = try {
            withTimeoutOrNull(4500) { parse(Net.get("$base/api/p/yt/home?$query&reserve=$reserve", headers)).obj }
        } catch (e: CancellationException) { throw e } catch (_: Exception) { null }
        if (response != null && sync.endpoint() == endpoint && RecSync.on(store.settings.value)) {
            val picks = serverPicks(response, skip + Watched.excludedVideos(store.lib.value))
            if (picks != null && (picks.isNotEmpty() || response.at("mixActive").bool)) {
                return picks.filter { !it.members }.take(n)
            }
        }
    }
    return rec.home(n, skip)
}

/** Share the account's Shorts ranking, including on the Home shelf. */
internal suspend fun AppState.accountShorts(n: Int, skip: Set<String> = emptySet(), seeds: List<String> = emptyList()): List<Video> {
    val s = store.settings.value
    val endpoint = sync.endpoint()
    if (endpoint != null && RecSync.on(s) && s.recLearn && !s.kids && !store.incognito.value) {
        val (base, headers) = endpoint
        val omit = skip.filter(Watched::isValidVideoId).takeLast(250).joinToString(",")
        val sequence = seeds.firstOrNull(Watched::isValidVideoId)?.let { "&seq=1&seed=$it" }.orEmpty()
        val path = "$base/api/p/yt/shorts/next?n=$n&region=${InnerTube.gl}&skip=$omit$sequence"
        val response = try {
            withTimeoutOrNull(4500) { parse(Net.get(path, headers)).obj }
        } catch (e: CancellationException) { throw e } catch (_: Exception) { null }
        if (response != null && response["taxonomy"].bool && endpoint == sync.endpoint() &&
            RecSync.on(store.settings.value) && !store.incognito.value) {
            return serverPicks(response, skip, shorts = true).orEmpty().take(n)
        }
    }
    return rec.shorts(n, skip, seeds)
}
