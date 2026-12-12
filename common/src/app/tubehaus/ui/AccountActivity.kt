package app.tubehaus.ui

import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import app.tubehaus.data.Settings
import app.tubehaus.data.ReminderState
import app.tubehaus.data.reminderOwner
import app.tubehaus.engine.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.combine
import kotlinx.serialization.json.*
import kotlin.random.Random

private const val BATCH_SIZE = 100
private const val TICK_LIMIT_MS = 3000L
private const val REPORT_MS = 30_000L
private val channelPattern = Regex("UC[A-Za-z0-9_-]{22}")
private val serverDay = Regex("""[0-9]{4}-[0-9]{2}-[0-9]{2}""")

internal fun activityAllowed(s: Settings, privateTab: Boolean) =
    !privateTab && !s.historyOff && !s.kids && s.profile.isEmpty() && !s.recAccount.isNullOrBlank() &&
        s.server.isNotBlank() && (s.serverToken.isNotBlank() || s.serverUser.isNotBlank()) && StatsConsent.allowed(s)

/** The server total already includes this device. Retrying a batch must never advance the clock twice. */
internal fun dailyReminder(s: Settings, privateTab: Boolean, reply: JsonObject, prior: ReminderState): ReminderState? {
    if (s.dailyMinutes <= 0 || !activityAllowed(s, privateTab)) return null
    if (reply["account"] != JsonPrimitive(s.recAccount) || reply["enabled"] != JsonPrimitive(true)) return null
    val day = reply["today"].str?.takeIf(serverDay::matches) ?: return null
    val elapsed = (reply["todaySeconds"] as? JsonPrimitive)?.longOrNull ?: return null
    if (elapsed < s.dailyMinutes * 60L) return null
    val owner = s.reminderOwner() ?: return null
    if (prior.notifiedDay == day && owner in prior.notified) return null
    return prior.markNotified(day, owner)
}

private fun JsonObjectBuilder.channel(v: Video) {
    if (!channelPattern.matches(v.channelId)) return
    put("channel", v.channelId)
    val name = v.author.trim().filter { it.code >= 32 }.take(120).trimEnd { it.isHighSurrogate() }
    if (name.isNotBlank()) put("name", name)
}

/** Only elapsed playing time goes to the account. Seeking or resuming at the end cannot complete a view. */
internal class ActivityPlayback(private val video: Video, private val kind: String, private val send: (JsonObject) -> Unit) {
    private var last: Long? = null
    private var watched = 0L
    private var elapsed = 0L
    private var duration = video.lengthSec * 1000L
    private var viewed = false
    private var complete = false
    private var closed = false

    fun sample(st: PlayerState, now: Long) {
        if (closed) return
        if (st.videoId != video.id || st.buffering || st.error != null) {
            last = null
            return
        }
        if (st.durationMs > 0) duration = st.durationMs
        val step = last?.let { (now - it).coerceIn(0L, TICK_LIMIT_MS) } ?: 0L
        last = if (st.playing && !st.ended) now else null
        if (!viewed && last == null) return
        elapsed += step
        watched += (step * st.speed.coerceIn(0.1f, 10f)).toLong()
        val finished = !complete && !video.live && duration > 0 && watched >= duration * 0.8
        if (!viewed || finished || elapsed >= REPORT_MS || last == null) report(!viewed, finished, false)
    }

    fun close() {
        if (viewed && !closed) report(false, false, kind == "shorts" && duration > 0 && watched < duration * 0.2)
        closed = true
    }

    private fun report(start: Boolean, finish: Boolean, skipped: Boolean) {
        val seconds = elapsed / 1000
        if (!start && !finish && !skipped && seconds == 0L) return
        elapsed %= 1000
        viewed = true
        complete = complete || finish
        send(buildJsonObject {
            put("kind", kind)
            if (start) put("views", 1)
            if (finish) put("finished", 1)
            if (skipped) put("skipped", 1)
            if (seconds > 0) put("seconds", seconds)
            channel(video)
        })
    }
}

/** Video IDs exist only in this device's short-lived deduplication cache. */
internal class ActivitySeen {
    private val last = linkedMapOf<String, Long>()
    fun first(key: String, now: Long): Boolean {
        val previous = last[key]
        if (previous != null && now - previous in 0 until 30 * 60_000L) return false
        last.remove(key)
        if (last.size >= 2048) last.remove(last.keys.first())
        last[key] = now
        return true
    }
    fun has(key: String) = key in last
}

internal val statsDevicePattern = Regex("[0-9a-f]{32}")

internal fun activityBatch(account: String, events: List<JsonObject>, device: String, deviceName: String) = buildJsonObject {
    require(statsDevicePattern.matches(device))
    put("device", device)
    put("deviceName", deviceName)
    require(events.size in 1..BATCH_SIZE)
    put("account", account)
    put("batch", Random.nextBytes(16).hex())
    put("events", JsonArray(events))
}

/** Main-scope only. Nothing is persisted or handed to recommendation learning or library sync. */
internal class AccountActivity(private val app: AppState) {
    private val store = app.store
    private var session: Session? = null
    private var worker: Job? = null
    private var playback: ActivityPlayback? = null
    private class Session(val settings: Settings, val person: String) {
        val pending = ArrayDeque<JsonObject>()
        val seen = ActivitySeen()
        val sources = linkedMapOf<String, String>()
        var verified = false
        fun matches(s: Settings, current: String): Boolean = current == person && s.recAccount == settings.recAccount &&
            s.server == settings.server && s.serverUser == settings.serverUser && s.serverToken == settings.serverToken &&
            s.serverPass == settings.serverPass && s.serverHeaders == settings.serverHeaders
    }

    init {
        app.scope.launch {
            combine(store.settings.state, store.incognito) { _, _ -> Unit }.collect { checkSession() }
        }
    }

    private fun checkSession(): Boolean {
        val s = store.settings.value
        val enabled = activityAllowed(s, store.incognito.value)
        if (!enabled || session?.matches(s, store.people.value.current) == false) {
            worker?.cancel()
            worker = null
            playback = null
            session = null
        }
        return enabled
    }

    private fun active(): Session? {
        if (!checkSession()) return null
        return session ?: Session(store.settings.value, store.people.value.current).also { session = it }
    }

    private fun submit(owner: Session, event: JsonObject) {
        if (owner !== session || !checkSession()) return
        if (owner.pending.size >= 3 * BATCH_SIZE) owner.pending.removeFirst()
        owner.pending.addLast(event)
        if (worker?.isActive != true) worker = app.scope.launch { flush(owner) }
    }

    private suspend fun flush(owner: Session) {
        delay(3000)
        while (owner.pending.isNotEmpty() && owner === session && checkSession()) {
            val events = List(minOf(BATCH_SIZE, owner.pending.size)) { owner.pending.removeFirst() }
            val account = owner.settings.recAccount ?: return
            val body by lazy {
                val name = if (app.platform.name == "android") "Android" else "Desktop"
                activityBatch(account, events, store.statsDevice(owner.settings.server, account), name).toString()
            }
            for (attempt in 0..2) {
                if (attempt > 0) delay(2000L * attempt)
                if (owner !== session || !checkSession()) return
                val (base, headers) = app.sync.endpoint() ?: return
                try {
                    // A disabled account must not send even the first batch after restarting the app.
                    if (!owner.verified) {
                        val control = withTimeoutOrNull(8000) {
                            parse(Net.get("$base/api/p/yt/stats?control=1", headers)).obj
                        } ?: continue
                        if (owner !== session || !checkSession() || control["account"] != JsonPrimitive(account)) return
                        val enabled = (control["enabled"] as? JsonPrimitive)?.booleanOrNull ?: return
                        StatsConsent.update(store.settings.value, enabled)
                        if (!enabled) { checkSession(); return }
                        owner.verified = true
                    }
                    val response = withTimeoutOrNull(8000) {
                        parse(Net.post("$base/api/p/yt/stats", body, headers)).obj
                    } ?: continue
                    if (owner !== session || !checkSession() || response["account"] != JsonPrimitive(account)) return
                    val enabled = (response["enabled"] as? JsonPrimitive)?.booleanOrNull ?: break
                    StatsConsent.update(store.settings.value, enabled)
                    if (!enabled) { checkSession(); return }
                    if (app.reminder == null && events.any { it.containsKey("views") || it.containsKey("seconds") }) {
                        val s = store.settings.value
                        dailyReminder(s, store.incognito.value, response, store.reminders.value)?.let { next ->
                            store.reminders.update { next }
                            app.reminder = tr("You've reached today's {n} minutes.").replace("{n}", "${s.dailyMinutes}")
                        }
                    }
                    break
                } catch (e: CancellationException) { throw e }
                catch (e: HttpError) { if (e.code in 400..499 && e.code != 429) break }
                catch (_: Exception) { /* retry the same batch, then drop it */ }
            }
        }
    }

    fun start(v: Video, kind: String) {
        stop()
        val owner = active() ?: return
        playback = ActivityPlayback(v, kind) { submit(owner, it) }
    }

    fun tick(state: PlayerState, now: Long) {
        if (playback != null && checkSession()) playback?.sample(state, now)
    }

    fun stop() {
        playback?.close()
        playback = null
    }

    /** Keep only the server's explicit lane, never infer interests from a title. */
    fun sources(response: JsonObject) {
        val owner = active() ?: return
        val valid = setOf("subscriptions", "related", "interests", "discovery", "explore")
        for (item in response.at("items").arr.take(200)) {
            val id = item.at("id").str ?: continue
            val lane = item.at("mixSource").str ?: when (item.at("why").str) {
                "sub" -> "subscriptions"
                "rel" -> "related"
                "kw" -> "interests"
                "explore" -> "explore"
                else -> continue
            }
            if (lane !in valid || id.length != 11) continue
            if (owner.sources.size >= 1024) owner.sources.remove(owner.sources.keys.first())
            owner.sources[id] = lane
        }
    }

    fun home(v: Video, opened: Boolean) {
        val owner = active() ?: return
        val now = Sys.nowMs()
        val key = "shown/" + v.id
        val repeat = owner.seen.has(key)
        val shown = owner.seen.first(key, now)
        val clicked = opened && owner.seen.first("open/" + v.id, now)
        if (!shown && !clicked) return
        submit(owner, buildJsonObject {
            put("kind", "home")
            if (shown) put("shown", 1)
            if (shown && repeat) put("repeat", 1)
            if (clicked) put("opened", 1)
            if (shown) {
                val lane = when {
                    app.subscriptionsOnly -> "subscriptions"
                    app.discover -> "discovery"
                    else -> owner.sources[v.id]
                }
                if (lane != null) put("source", lane)
            }
        })
    }

    fun arrow(id: String, metric: String) {
        val owner = active() ?: return
        if (!owner.seen.first("$metric/$id", Sys.nowMs())) return
        submit(owner, buildJsonObject { put("kind", "features"); put(metric, 1) })
    }

    fun sponsor(ms: Long, automatic: Boolean): Job? {
        val owner = active() ?: return null
        val seconds = (ms / 1000).coerceIn(0L, 36_000L)
        if (seconds == 0L) return null
        return app.scope.launch {
            if (automatic) delay(5000) // undo cancels this event
            submit(owner, buildJsonObject { put("kind", "features"); put("sponsor", seconds) })
        }
    }
}

/** Unlike composition, positioning with at least half the card in view excludes prefetched rows. */
internal fun Modifier.homeImpression(app: AppState, video: Video): Modifier =
    if (app.current != Screen.Home) this else onGloballyPositioned { position ->
        if (position.isAttached && app.current == Screen.Home) {
            val bounds = position.boundsInWindow()
            val size = position.size
            if (size.width > 0 && size.height > 0 && bounds.width * bounds.height >= 0.5f * size.width * size.height)
                app.accountActivity.home(video, opened = false)
        }
    }
