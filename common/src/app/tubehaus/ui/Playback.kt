package app.tubehaus.ui

import app.tubehaus.engine.Diag
import app.tubehaus.engine.FrameRate
import app.tubehaus.engine.SponsorBlock
import app.tubehaus.engine.Sys
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.tubehaus.engine.Caption
import app.tubehaus.engine.Chapter
import app.tubehaus.engine.Storyboard
import app.tubehaus.engine.chaptersIn
import app.tubehaus.engine.shownTitle
import app.tubehaus.engine.Details
import app.tubehaus.engine.Item
import app.tubehaus.engine.Page
import app.tubehaus.engine.Stream
import app.tubehaus.engine.Video
import app.tubehaus.data.Watched
import app.tubehaus.data.Library
import app.tubehaus.data.PlaylistData
import app.tubehaus.data.savedList
import app.tubehaus.engine.YouTube
import app.tubehaus.engine.YtError
import app.tubehaus.rec.Learn
import app.tubehaus.data.Settings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch


/**
 * What is playing: loads a video's streams and its watch page, resumes where you left off,
 * keeps the history and resume point up to date, learns from how much you watched and
 * plays the next one (your queue, else the top related video).
 */
class Playback(private val app: AppState) {
    companion object {
        const val END = -1L
        const val CHAPTER = -2L
        private const val PREV_VIDEO_MS = 3000L
        private const val HISTORY_LIMIT = 30
    }

    var video by mutableStateOf<Video?>(null)
        private set
    var stream by mutableStateOf<Stream?>(null)
        private set
    var details by mutableStateOf<Details?>(null)
        private set
    /**
     * The related list, its first page from [details] and the next ones as its end comes into view (#328):
     * YouTube puts most of its Mixes and playlists on the later pages. Up next stays with the first page.
     */
    var related by mutableStateOf<Pager<Item>?>(null)
        private set
    var error by mutableStateOf<String?>(null)
    /** the error is YouTube's age check, which needs a signed-in account: the player offers YouTube instead */
    var errorAge by mutableStateOf(false)
        private set
    /** the error is YouTube's "sign in to confirm you're not a bot" for this network (a VPN, usually) */
    var errorWall by mutableStateOf(false)
        private set
    var loading by mutableStateOf(false)
        private set
    /** videos to play after this one (a playlist you started) */
    var queue by mutableStateOf<List<Video>>(emptyList())
        private set
    /** a video ended on its own: the one about to start, counted down on the player (5 s) */
    var upNext by mutableStateOf<Video?>(null)
    private var upNextJob: Job? = null
    /** the countdown's "Cancel": the video stays at its end */
    fun cancelUpNext() { upNextJob?.cancel(); upNextJob = null; upNext = null }
    /** "Play now" */
    fun playUpNext() { if (upNext == null) return; cancelUpNext(); next?.let(::goNext) }
    private fun goNext(n: Video) {
        open(n, rest(n), keepList = round.any { it.id == n.id })
        if (app.current is Screen.Watch) app.stack[app.stack.size - 1] = Screen.Watch(n.id)
    }
    /** "Up next" when there is no queue */
    val next: Video?
        get() = queue.firstOrNull() ?: round.firstOrNull()?.takeIf { loopList && round.size > 1 } ?:
            related?.takeUnless { store.settings.value.hideRelated }?.let {
                Watched.nextRelated(store.lib.value, it.items, video?.id)
            }

    /** the playlist or queue that was started, all of it: "Repeat playlist" (#91) starts it again after the last one */
    private var round by mutableStateOf<List<Video>>(emptyList())
    /** that list, for the watch page's list box: the videos already played in it stay there, above the one playing */
    val list: List<Video> get() = round
    internal var savedListKey by mutableStateOf<String?>(null)
        private set
    internal val hasListPanel: Boolean
        get() = queue.isNotEmpty() || if (savedListKey != null) round.isNotEmpty()
            else round.size > 1 && round.any { it.id == video?.id }

    private var savedSnapshot: PlaylistData? = null

    internal fun selectSavedList(key: String, title: String, before: List<Video>, current: Video, after: List<Video>) {
        savedListKey = key
        savedSnapshot = store.lib.value.savedList(key)
        listTitle = title
        ownQueue = false
        queue = after
        round = before + current + after
    }

    private fun leaveSavedList() {
        if (savedListKey == null) return
        savedListKey = null
        savedSnapshot = null
        listTitle = ""
        round = emptyList()
        ownQueue = false
        loopList = false
    }

    private fun refreshSavedList(lib: Library) {
        val key = savedListKey ?: return
        val list = lib.savedList(key)
        if (list == null) {
            queue = emptyList()
            leaveSavedList()
            return
        }
        val old = savedSnapshot ?: return
        if (list == old) return
        savedSnapshot = list
        if (key != "wl" && key != "likes") listTitle = list.title
        val updated = updateSavedQueue(old, list, round, queue, video?.id, ownQueue)
        round = updated.first
        queue = updated.second
        if (round.isEmpty()) loopList = false
    }

    /** Remove membership and repeat order without interrupting the stream, even for the current video. */
    internal fun removeSavedVideo(key: String, v: Video) {
        if (savedListKey != key || round.none { it.id == v.id }) return
        if (store.inList(key, v.id)) store.setInList(key, v, false)
        refreshSavedList(store.lib.value)
    }
    /** that list's name (a playlist's, a Mix's), "" when it has none: a queue made by hand, a list from a page */
    var listTitle by mutableStateOf("")
        private set
    var loopList by mutableStateOf(false)
    /** the videos after [n]: the queue, or the whole list again when it starts over */
    private fun rest(n: Video): List<Video> =
        if (queue.isEmpty() && loopList && round.firstOrNull()?.id == n.id) round.drop(1)
        else queue.drop(if (queue.firstOrNull()?.id == n.id) 1 else 0)

    /** a video's sound alone (the player's menu: Audio only): only the sound is loaded, for listening with the screen off or to save data */
    var soundOnly by mutableStateOf(false)
        private set
    /** the speed picked in the player for the video playing: it keeps it when it plays again (#367) */
    private var picked: SpeedPick? = null

    /** A-B repeat: the part between [abA] and [abB] (ms) plays over and over; -1 when not set */
    var abA by mutableStateOf(-1L)
        private set
    var abB by mutableStateOf(-1L)
        private set

    /** the transcript was asked for (the player's menu, the button under the video): the watch page opens it */
    var transcriptAsked by mutableStateOf(false)
    /** the times people mention in the top comments (ui/Moments.kt), and chapters a comment lists, by video id */
    var moments by mutableStateOf<Pair<String, List<Moments.Moment>>>("" to emptyList())
    var commentChapters by mutableStateOf<Pair<String, List<Chapter>>>("" to emptyList())

    /** the sound panel (ui/Sound.kt) is open */
    var soundOpen by mutableStateOf(false)
    /** the player's keyboard shortcuts on screen (desktop: Shift + /, or the video's right-click menu) */
    var keysHelp by mutableStateOf(false)

    /** "Loop video": this one plays again from the start; off again for the next video */
    var loop by mutableStateOf(false)
        private set
    /** full screen only: the picture fills the screen, its edges cut off (spread two fingers, or the menu); stays on from video to video until full screen ends */
    var fillScreen by mutableStateOf(false)
    /** full screen: stretched to the screen instead (Fill screen's third choice) */
    var stretch by mutableStateOf(false)
    /** full screen: the picture forced into this shape (16:9, 4:3, as VLC offers); 0 = the video's own */
    var aspect by mutableStateOf(0f)
    /** the picture chosen in full screen for this video: back in full screen it comes back; a new video starts from Settings' */
    var fitFor: Pair<String, String>? = null
    /** the player's "Dim screen": 0 off, else how dark a black veil over the app is (1 = the screen looks off) */
    var dim by mutableStateOf(0f)
    /** the sleep timer: when it pauses (epoch ms), [END] for the end of this video, 0 when off */
    var sleepAt by mutableStateOf(0L)
        private set
    private var sleepJob: Job? = null

    /** SponsorBlock: the parts of this video people marked (empty while switched off or unknown) */
    var segments by mutableStateOf<List<SponsorBlock.Segment>>(emptyList())
        private set
    /** the part playing now that isn't skipped by itself, or the highlight near the start: the player offers a button */
    var skippable by mutableStateOf<SponsorBlock.Segment?>(null)
        private set
    /** the part just skipped by itself: the player says so for a few seconds, with Undo */
    var justSkipped by mutableStateOf<SponsorBlock.Segment?>(null)
        private set
    private val skipped = HashSet<String>()
    /** where the last check found the player: was the part played into, or jumped into */
    private var lastSponsorPos = -1L
    private var noticeJob: Job? = null
    internal var sponsorEditor by mutableStateOf(SponsorEditor())
    private var sponsorActivity: Job? = null

    /** the button: past the part, or to the highlight */
    fun skipSegment() {
        val s = skippable ?: return
        skipped += s.uuid
        skippable = null
        if (s.category != SponsorBlock.HIGHLIGHT)
            app.accountActivity.sponsor(s.endMs - player.state.value.positionMs, automatic = false)
        player.seekTo(if (s.category == SponsorBlock.HIGHLIGHT) s.startMs else s.endMs)
    }

    /** back to where the skipped part began; it then plays through */
    fun undoSkip() {
        val s = justSkipped ?: return
        sponsorActivity?.cancel()
        justSkipped = null
        player.seekTo(s.startMs)
    }

    private fun sponsorCheck(st: PlayerState) {
        val set = store.settings.value
        if (!set.sponsor || segments.isEmpty()) { skippable = null; return }
        val pos = st.positionMs
        // where parts overlap, one skipped by itself wins
        val hits = segments.filter { it.category != SponsorBlock.HIGHLIGHT && it.category !in set.sponsorIgnore && pos >= it.startMs && pos < it.endMs - 300 }
        val seg = hits.firstOrNull { it.category in set.sponsorCats && it.uuid !in skipped } ?: hits.firstOrNull()
        val before = lastSponsorPos
        lastSponsorPos = pos
        if (seg != null && seg.category in set.sponsorCats && seg.uuid !in skipped) {
            if (!st.playing) return
            // skipped by itself only when playing ran into it: a jump into the part (the seek bar, a time in the
            // description) means it is wanted, and the button offers the skip instead (#118)
            if (before !in (seg.startMs - 3000)..pos) {
                skipped += seg.uuid
                skippable = seg
                return
            }
            skipped += seg.uuid
            skippable = null
            player.seekTo(seg.endMs)
            sponsorActivity = app.accountActivity.sponsor(seg.endMs - pos, automatic = true)
            justSkipped = seg
            noticeJob?.cancel()
            noticeJob = app.scope.launch { delay(5000); justSkipped = null }
            return
        }
        // the highlight: offered in the first 20 seconds, while it is still ahead
        val hl = segments.firstOrNull { it.category == SponsorBlock.HIGHLIGHT && it.category !in set.sponsorIgnore && it.uuid !in skipped && pos < it.startMs - 2000 && pos < 20_000 }
        // a part jumped into (or played again after Undo) keeps its button
        skippable = seg?.takeIf { it.category !in set.sponsorCats || it.uuid in skipped } ?: hl
    }

    fun loopVideo(on: Boolean) { loop = on; player.setLoop(on) }

    /** pause after [minutes]; [END] at the end of this video; 0 turns the timer off */
    fun sleep(minutes: Int) {
        sleepJob?.cancel()
        sleepAt = when { minutes == 0 -> 0L; minutes == -2 -> CHAPTER; minutes < 0 -> END; else -> Sys.nowMs() + minutes * 60_000L }
        if (minutes > 0) sleepJob = app.scope.launch {
            delay(minutes * 60_000L)
            player.pause(); sleepAt = 0L
            app.toast(tr("Sleep timer: paused"))
        }
    }

    /** the video's chapters: YouTube's, or the ones written in its description */
    val chapters: List<Chapter>
        get() = details?.chapters?.takeIf { it.isNotEmpty() } ?: stream?.let { s ->
            if (chapterCache.first != s.id) chapterCache = s.id to chaptersIn(s.description)
            chapterCache.second
        }.orEmpty().ifEmpty { commentChapters.takeIf { it.first == video?.id }?.second ?: emptyList() }
    private var chapterCache: Pair<String, List<Chapter>> = "" to emptyList()

    // ------------------------------------------------------------------ Next and Previous by chapters
    /** Settings → Player → "Next and Previous by chapters", and the video has chapters to go by */
    val byChapters: Boolean get() = store.settings.value.chapterSkip && chapters.size > 1
    /** Next has somewhere to go: a video after this one, or a chapter */
    val canNext: Boolean get() = next != null || byChapters
    /** the last press of Next, for "pressed twice quickly" */
    private var nextPressAt = 0L
    /** the last jump to a chapter: the video, where to and when (the player may report the old place for a moment) */
    private var jumped = Triple("", 0L, 0L)

    private fun chapterPos(now: Long): Long {
        val (id, to, at) = jumped
        return if (id == video?.id && now - at < 1500) to else player.state.value.positionMs
    }

    private fun jump(ms: Long, now: Long) { jumped = Triple(video?.id ?: "", ms, now); player.seekTo(ms) }

    /** the pictures the seek bar shows while dragging */
    val storyboard: Storyboard?
        get() = stream?.let { s ->
            if (boardCache.first != s.id) boardCache = s.id to Storyboard.parse(s.storyboard)
            boardCache.second
        }
    private var boardCache: Pair<String, Storyboard?> = "" to null

    private var job: Job? = null
    private val watchPage = WatchPageRequest(app.scope)
    val detailsFailed get() = watchPage.failed

    fun reloadDetails() {
        val current = video ?: return
        if (detailsFailed) loadDetails(current)
    }

    private fun loadDetails(v: Video) {
        watchPage.start(v.id) { d ->
            if (video?.id != v.id) return@start
            val pages = Pager({ app.checkRelated(Page(d.related, d.relatedNext)) },
                { token -> app.checkRelated(YouTube.relatedMore(token)) })
            related = pages
            details = d
            if (!store.settings.value.hideRelated) launch { pages.load() }
            // its title is in the app's language (#384); a video opened from a link or a notification knows
            // only its id, and if it then won't play, this is also where its channel comes from
            video?.let { cur ->
                val title = shownTitle(d.title, cur.title, "")
                if (title != cur.title || cur.author.isEmpty()) video = cur.copy(
                    title = title, author = cur.author.ifEmpty { d.author },
                    channelId = cur.channelId.ifEmpty { d.channelId },
                )
                // the notification and the cast got the title known when it started
                if (stream?.id == v.id) player.setTitle(title)
            }
            if (!v.music) Learn.rememberRelated(store, v.id, d.related.filterIsInstance<Video>())
            // the top comments' moments and chapters: once it has started, as YouTube's page loads its comments
            val set = store.settings.value
            if (set.commentMoments && !set.hideComments) d.commentsToken?.let { t ->
                launch {
                    delay(2500)
                    val top = try {
                        YouTube.comments(t).items
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        Diag.note("moments", e)
                        emptyList()
                    }
                    if (video?.id == v.id) {
                        moments = v.id to Moments.of(top)
                        commentChapters = v.id to Moments.chapters(top)
                    }
                }
            }
        }
    }
    private var watchedMs = 0L          // the furthest point reached, for learning
    private var prefetched = false      // the next video was asked for ahead (Streams)
    private var learned = false
    private var endHandled = false
    private var watchedLocked = false
    private var lastSavedSecond: Long? = null
    private var wasPlaying = false
    private var unwatchedAtSec: Long? = null
    private val player get() = app.player
    private val store get() = app.store

    fun onWatchedChanged(videoId: String, watched: Boolean) {
        if (video?.id != videoId) return
        if (watched) {
            watchedLocked = true
            unwatchedAtSec = null
        } else {
            watchedLocked = false
            unwatchedAtSec = player.state.value.positionMs / 1000
        }
    }

    private var audioLangFor: String? = null

    init {
        app.scope.launch { store.lib.state.collect(::refreshSavedList) }
        app.scope.launch {
            store.settings.state.map { listOf(it.soundNorm, it.soundVideo, it.eqOn, it.eqGains, it.soundWidth, it.soundBalance, it.nightSound) }
                .distinctUntilChanged().drop(1).collect { soundChanged() }
        }
        // follow the player: save the resume point every few seconds, react to the end
        app.scope.launch {
            var lastSave = 0L
            player.state.collectLatest { s ->
                val v = video ?: return@collectLatest
                if (s.videoId != v.id) return@collectLatest
                if (s.positionMs > watchedMs) watchedMs = s.positionMs
                if (!prefetched && s.durationMs > 0 && s.positionMs > s.durationMs - 20_000 && !store.settings.value.calm) {
                    prefetched = true
                    next?.let { n -> if (!app.platform.metered() || queue.isNotEmpty()) Streams.prefetch(app.scope, n.id) }
                }
                val reviewing = sponsorEditor.preview(player, s)
                if (!reviewing) sponsorCheck(s)
                // the audio language picked before (#355), once per video, when this one has it
                val al = store.settings.value.audioLang
                if (al.isNotEmpty() && audioLangFor != v.id && s.audioTracks.size > 1) {
                    audioLangFor = v.id
                    if (s.audioTrack != al && s.audioTracks.any { it.first == al }) player.setAudioTrack(al)
                }
                if (abB > 0 && s.playing && s.positionMs >= abB) player.seekTo(abA.coerceAtLeast(0))
                val now = Sys.nowMs()
                app.accountActivity.tick(s, now)
                countTime(s.playing && !s.buffering && !s.ended && s.error == null, now)
                val paused = wasPlaying && !s.playing && !s.buffering && !s.ended
                if (!s.buffering) wasPlaying = s.playing
                if (paused || (s.playing && now - lastSave > 5000)) {
                    lastSave = now
                    val posSec = s.positionMs / 1000
                    if (posSec > 0 && posSec != lastSavedSecond && shouldSavePlaybackPosition(watchedLocked, unwatchedAtSec, posSec, closing = false)) {
                        unwatchedAtSec = null
                        store.savePosition(v.copy(lengthSec = v.lengthSec.takeIf { it > 0 } ?: (s.durationMs / 1000).toInt()), posSec, s.durationMs / 1000)
                        lastSavedSecond = posSec
                    }
                }
                // playing again after an end (replayed, sought back, the player reopened it): the next end counts
                // too; before, a video that had "ended" once never went on to the next one again (#186)
                if (!s.ended && endHandled && (s.playing || s.buffering)) endHandled = false
                if (s.ended && !endHandled) {
                    endHandled = true
                    if (!reviewing) runCatching { onEnded() }
                }
            }
        }
    }

    /** [title]: the name of the list [newQueue] comes from (a new list takes it; null keeps the one going on);
     *  [before]: that list's videos ahead of [v], when it was picked from the middle of it */
    fun open(v: Video, newQueue: List<Video> = emptyList(), startSec: Long? = null, title: String? = null, before: List<Video> = emptyList(), keepList: Boolean = false, listKey: String? = null) {
        // Snapshot before replacing the saved list, even when two lists have the same title.
        val current = video
        if (!store.settings.value.prevVideo) earlier.clear()
        else if (current != null && current.id != v.id) {
            val state = player.state.value
            val restart = state.videoId != current.id || state.ended ||
                (state.durationMs > 0 && state.positionMs > state.durationMs - 15_000)
            val at = if (restart) 0L else state.positionMs.coerceAtLeast(0) / 1000
            earlier.addLast(Earlier(current, at, queue, round, listTitle, loopList, ownQueue, savedListKey, savedSnapshot))
            if (earlier.size > HISTORY_LIMIT) earlier.removeFirst()
        }
        if (listKey != null) selectSavedList(listKey, title.orEmpty(), before, v, newQueue)
        else if (!keepList) leaveSavedList()
        openVideo(v, newQueue, startSec, title, before)
    }

    private fun openVideo(v: Video, newQueue: List<Video>, startSec: Long?, title: String? = null,
                          before: List<Video> = emptyList(), autoplay: Boolean = true) {
        if (upNextJob?.isActive == true && upNext?.id != v.id) cancelUpNext()
        upNext = null
        finishCurrent()
        lastSavedSecond = null
        wasPlaying = false
        abA = -1L; abB = -1L
        lastTick = 0L
        // another video starts at its own speed; the same one again keeps the one picked for it
        if (picked?.id != v.id) picked = null
        if (video?.id != v.id) sponsorEditor = SponsorEditor()
        video = v
        app.accountActivity.start(v, if (v.short) "shorts" else "video")
        // a queue made by hand (#59) keeps going when another video is opened on the way, and as it plays;
        // a playlist's list replaces it
        val mine = ownQueue && savedListKey == null && newQueue.all { n -> queue.any { it.id == n.id } }
        queue = (if (mine && newQueue.isEmpty()) queue else newQueue).filter { it.id != v.id }
        ownQueue = mine && queue.isNotEmpty()
        when {
            savedListKey != null -> Unit // selected explicitly, including the last or only item
            // going on through the same list keeps all of it; another list replaces it
            // the whole list, the videos ahead of this one too (picked from the middle of it, or its last one)
            !mine && (newQueue.isNotEmpty() || before.isNotEmpty()) ->
                if (!(round.any { it.id == v.id } && queue.all { q -> round.any { it.id == q.id } } && before.all { b -> round.any { it.id == b.id } })) {
                    round = before.filter { it.id != v.id } + v + queue; listTitle = title ?: ""
                } else if (title != null) listTitle = title
            mine -> if (round.none { it.id == v.id }) round = listOf(v) + queue else round = round + queue.filter { q -> round.none { it.id == q.id } }
            round.none { it.id == v.id } -> { round = emptyList(); loopList = false; listTitle = "" }
        }
        stream = null
        details = null; related = null
        error = null; errorAge = false; errorWall = false
        loading = true
        watchedMs = 0
        prefetched = false
        learned = false
        endHandled = false
        watchedLocked = false
        unwatchedAtSec = null
        loop = false
        segments = emptyList(); skippable = null; justSkipped = null; skipped.clear(); lastSponsorPos = -1L
        job?.cancel()
        loadDetails(v)
        job = app.scope.launch {
            if (store.settings.value.sponsor) launch {
                val s = SponsorBlock.segments(v.id, store.settings.value.sponsorCats)
                val ignore = store.settings.value.sponsorIgnore
                if (video?.id == v.id) segments = s.filter { it.category !in ignore }
            }
            try {
                // a saved copy plays from the device, also without internet
                val s = app.offline.stream(v.id) ?: Streams.get(app.scope, v.id)
                if (video?.id != v.id) return@launch
                // kids mode: only the picked channels, and nothing once today's time is used up
                val up = app.kidsTimeUp()
                if (up || !app.kidsAllow(s.channelId.ifEmpty { v.channelId })) {
                    error = tr(if (up) KIDS_TIME_UP else "This video isn't from a channel picked for kids mode.")
                    loading = false
                    return@launch
                }
                val resume = startSec ?: if (s.live) null else app.sync.playbackPosition(v.id)
                if (video?.id != v.id) return@launch
                stream = s
                // the player response knows the exact channel and length; its title is the uploaded one, so the
                // watch page's or the list's (in the app's language) comes first (#384)
                video = v.copy(
                    title = shownTitle(details?.title, v.title, s.title), author = s.author.ifEmpty { v.author },
                    channelId = s.channelId.ifEmpty { v.channelId }, lengthSec = s.lengthSec.takeIf { it > 0 } ?: v.lengthSec,
                    views = if (s.views > 0) s.views else v.views, live = s.live,
                )
                start(s, resume, autoplay)
            } catch (e: YtError) {
                Diag.note("open ${v.id}", "${e.kind}: ${e.message}")
                errorAge = e.kind == YtError.Kind.AGE
                errorWall = e.kind == YtError.Kind.LOGIN
                error = when (e.kind) {
                    YtError.Kind.LOGIN -> tr(BOT_CHECK)
                    YtError.Kind.AGE -> tr("This video has an age check, and YouTube only shows it to a signed-in account. You can watch it on YouTube.")
                    else -> e.message
                }
                // in a playlist or the queue, one that can't play here gives way to the next after a moment
                if ((e.kind == YtError.Kind.AGE || e.kind == YtError.Kind.UNAVAILABLE) && queue.isNotEmpty()) {
                    error = (error ?: "") + "\n" + tr("Moving on to the next video")
                    val at = v.id
                    app.scope.launch { delay(4000); if (video?.id == at && error != null && queue.isNotEmpty()) nextVideo() }
                }
            } catch (e: Exception) {
                // a cancellation from inside (a timeout) while this video is still the one wanted is no reason
                // to show "StandaloneCoroutine was cancelled" (#94)
                if (e is kotlinx.coroutines.CancellationException && coroutineContext[kotlinx.coroutines.Job]?.isActive == false) throw e
                Diag.note("open ${v.id}", e)
                error = if (e is kotlinx.coroutines.CancellationException) tr("The server didn't answer") else e.message ?: e.toString()
            } finally {
                // a job cancelled by the next open (or the same video opened again) ends after that one began:
                // it leaves the spinner and the error to the job that replaced it
                if (coroutineContext[kotlinx.coroutines.Job]?.isActive != false) loading = false
            }
        }
    }

    /** the same video again from [posMs] on whichever player is in use now (casting started or stopped) */
    /** the codec this video plays with instead of the one in Settings (picked with a quality only it reaches) */
    var codecFor: Pair<String, String>? = null

    /** the codec family playing now: this video's own pick, else Settings' (empty: the device's choice) */
    fun codecNow(): String = codecFor?.takeIf { it.first == stream?.id }?.second ?: store.settings.value.codec

    /** plays this video with codec [c] at [height] (a quality the codec playing doesn't reach) */
    fun playWithCodec(c: String, height: Int) {
        val s = stream ?: return
        codecFor = s.id to c
        replay(player.state.value.positionMs)
        player.setHeight(height)
    }

    /** Settings' quality or codec changed: the video playing now follows at once (#166); a quality picked in the
     *  player stays across a codec change */
    fun settingsChanged(keepHeight: Boolean) {
        val s = stream ?: return
        if (s.live || s.video.isEmpty()) return
        val st = player.state.value
        val h = if (keepHeight) st.height else 0
        codecFor = null
        replay(st.positionMs, autoplay = st.playing || st.buffering)
        if (h > 0) player.setHeight(h)
    }

    fun replay(posMs: Long, autoplay: Boolean = true) {
        val s = stream ?: return
        endHandled = false
        start(s, posMs / 1000, autoplay)
    }

    private fun start(s: Stream, startSec: Long?, autoplay: Boolean = true) {
        prepareSource(s, video, startSec, autoplay, player::load)
        player.setSound(soundFor(store.settings.value, s))
    }

    internal fun preload(s: Stream, v: Video, rank: Int) {
        prepareSource(s, v, 0L, false) { source, options ->
            app.platform.player.preload(source, options, rank)
        }
    }

    private inline fun prepareSource(s: Stream, video: Video?, startSec: Long?, autoplay: Boolean,
                                     apply: (Stream, PlayOptions) -> Unit) {
        val set = store.settings.value
        val cap = heightCap(s, if (app.platform.metered()) set.maxHeightMobileData else set.maxHeight)
        val choice = captionChoice(s)
        apply(
            // Settings → Frame rate (#411): the tracks it allows under the limit
            if (set.fpsPref.isEmpty()) s else s.copy(video = FrameRate.filter(s.video, cap, set.fpsPref)),
            PlayOptions(
                diagnostics = app.accountActivity.diagnostics,
                startMs = (startSec ?: 0) * 1000,
                maxHeight = cap,
                autoplay = autoplay,
                speed = startSpeed(set, video?.id ?: s.id, picked),
                audioOnly = soundOnly,
                codec = codecFor?.takeIf { it.first == s.id }?.second ?: set.codec,
                audioQuality = set.audioQuality,
                captions = choice?.first?.takeIf { set.captions || s.client == "offline" },
                captionLang = choice?.second,
                standbyCaption = choice?.first,
                standbyTranslate = choice?.second,
                volume = set.volume,
                title = shownTitle(null, video?.takeIf { it.id == s.id }?.title ?: "", s.title),
                artist = s.author,
                artwork = if (set.hideThumbs) "" else video?.thumbHigh.orEmpty(),
            ),
        )
    }

    /** the sound settings changed: the video playing now hears them at once */
    fun soundChanged() = player.setSound(soundFor(store.settings.value, stream))

    // YouTube names Traditional Chinese captions and their translation zh-Hant (#360)
    private fun lang() = store.settings.value.lang.ifEmpty { "en" }.let { if (it == "zh-TW") "zh-Hant" else it }

    /** the track in [want], else one that YouTube can translate into it */
    /** what the captions button shows: the track in your caption language, or YouTube's translation into it */
    fun captionChoice(s: Stream? = stream): Pair<Caption, String?>? {
        val want = store.settings.value.captionLang.ifEmpty { lang() }
        val c = pickCaption(s?.captions ?: return null, want) ?: return null
        return c to want.takeIf { store.settings.value.autoTranslate && c.lang.substringBefore('-') != it && !c.lang.equals(it, ignoreCase = true) && s.client != "offline" }
    }

    fun pickCaption(list: List<Caption>, want: String): Caption? =
        list.firstOrNull { it.lang.equals(want, ignoreCase = true) && !it.auto }
            ?: list.firstOrNull { it.lang.substringBefore('-') == want && !it.auto }
            ?: list.firstOrNull { it.lang.substringBefore('-') == want }
            ?: list.firstOrNull { !it.auto } ?: list.firstOrNull()

    fun retry() { video?.let { Streams.forget(it.id); open(it, queue, keepList = true) } }

    /** plays this and the next videos the [method] way ("" the usual order), from where this one is */
    fun playWith(method: String) {
        store.settings.update { it.copy(playMethod = method) }
        YouTube.force = method
        Streams.clear()
        val v = video ?: return
        // A failed load can leave the previous video in the player. A null offset
        // uses the current video's synced position, keeping the saved playlist.
        val state = player.state.value.takeIf { it.videoId == v.id }
        openVideo(v, queue, state?.positionMs?.coerceAtLeast(0)?.div(1000),
            autoplay = state == null || state.playing || state.buffering)
    }

    private fun onEnded() {
        val v = video ?: return
        // what is kept at the end must never stand in the way of what plays next (#186)
        runCatching { learnNow() }
        if (!watchedLocked) {
            unwatchedAtSec = null
            runCatching { store.savePosition(v, v.lengthSec.toLong(), v.lengthSec.toLong()) }
        }
        if (sleepAt == END || sleepAt == CHAPTER) { sleepAt = 0L; app.toast(tr("Sleep timer: paused")); return }
        if (app.store.settings.value.calm) return       // calm mode: nothing starts by itself
        if (!app.store.settings.value.autoplay && queue.isEmpty() && !(loopList && round.size > 1)) return
        val n = next ?: return
        // a playlist goes straight on; a suggestion is counted down first, so it can be stopped
        val wait = upNextWait(queue.isNotEmpty(), app.platform.tv, app.platform.inSight)
        upNextJob?.cancel()
        upNextJob = app.scope.launch {
            if (wait > 800L) upNext = n
            Streams.prefetch(app.scope, n.id)
            delay(wait)
            upNext = null; upNextJob = null
            if (video?.id == v.id) next?.let(::goNext)
        }
    }

    private fun learnNow() {
        val v = video ?: return
        if (learned || app.store.noHistory || app.store.settings.value.learnOff) return
        learned = true
        val len = (v.lengthSec.takeIf { it > 0 } ?: (player.state.value.durationMs / 1000).toInt()).toDouble()
        Learn.learn(
            store, v, stream?.keywords ?: emptyList(), watchedMs / 1000.0, len,
            liked = store.inList("likes", v.id), disliked = store.inList("dislikes", v.id),
        )
    }

    private fun finishCurrent() {
        val v = video ?: return
        app.accountActivity.stop()
        val s = player.state.value
        val posSec = s.positionMs / 1000
        // Closing a paused player later must not overwrite progress made on another device.
        if (s.videoId == v.id && posSec > 0 && posSec != lastSavedSecond && !s.ended &&
            shouldSavePlaybackPosition(watchedLocked, unwatchedAtSec, posSec, closing = true)) {
            store.savePosition(v, posSec, s.durationMs / 1000)
        }
        if (watchedMs > 0) learnNow()
        if (watchedMs >= 60_000) app.starNote()
    }

    /** close the video entirely */
    fun close() {
        earlier.clear()
        sponsorEditor = SponsorEditor()
        cancelUpNext()
        finishCurrent()
        job?.cancel()
        watchPage.cancel()
        player.stop()
        video = null; stream = null; details = null; related = null; error = null; errorAge = false; errorWall = false; queue = emptyList(); ownQueue = false
        leaveSavedList()
        round = emptyList(); loopList = false; watchedLocked = false; unwatchedAtSec = null
        segments = emptyList(); skippable = null; justSkipped = null
        abA = -1L; abB = -1L
        picked = null
    }

    /** Next as pressed: the buttons, keys and media buttons (a video that ends or can't play goes on by [nextVideo]) */
    fun skipNext() {
        // by chapters: the next one; pressed again quickly, or in the last chapter, the next video (and again, the one after)
        val now = Sys.nowMs()
        val quick = now - nextPressAt <= store.settings.value.chapterDoubleMs
        nextPressAt = now
        if (byChapters && (!quick || next == null)) {
            val pos = chapterPos(now)
            chapters.firstOrNull { it.startMs > pos + 500 }?.let { jump(it.startMs, now); return }
        }
        nextVideo()
    }

    /** the next video, whatever chapters are left in this one */
    fun nextVideo() {
        next?.let(::goNext)
    }

    /** A speed adjustment belongs to the current player only. */
    fun setSpeed(x: Float) {
        player.setSpeed(x)
        val v = video
        picked = speedPick(v, player.state.value.videoId, x) ?: return
    }

    // ------------------------------------------------------------------ A-B repeat
    /** first press: A here; second: B here, and the part repeats; third: off */
    fun abStep() {
        val pos = player.state.value.positionMs
        when {
            abB > 0 -> { abA = -1L; abB = -1L; app.toast(tr("A-B repeat off")) }
            abA >= 0 && pos > abA + 500 -> { abB = pos; app.toast(tr("Repeating {a} to {b}").replace("{a}", durationMs(abA)).replace("{b}", durationMs(abB))) }
            else -> { abA = pos; app.toast(tr("A set at {t}. Choose A-B repeat again where it should end.").replace("{t}", durationMs(pos))) }
        }
    }

    fun abOff() { abA = -1L; abB = -1L }

    private class Earlier(
        val video: Video, val startSec: Long, val queue: List<Video>, val round: List<Video>,
        val title: String, val loop: Boolean, val own: Boolean, val key: String?, val snapshot: PlaylistData?,
    )

    private val earlier = ArrayDeque<Earlier>()
    val canPrevious: Boolean
        get() = byChapters || (store.settings.value.prevVideo && earlier.isNotEmpty())

    private fun backToEarlier(posMs: Long): Boolean {
        if (!store.settings.value.prevVideo || posMs !in 0L..PREV_VIDEO_MS) return false
        val e = earlier.removeLastOrNull() ?: return false
        val manual = ownQueue
        // Open directly so that Previous never adds the departing video to the history.
        leaveSavedList()
        openVideo(e.video, emptyList(), e.startSec)
        if (!manual) {
            queue = e.queue.filter { it.id != e.video.id }
            ownQueue = e.own && queue.isNotEmpty()
            round = e.round
            listTitle = e.title
            loopList = e.loop
            savedListKey = e.key
            savedSnapshot = e.snapshot
            refreshSavedList(store.lib.value)
        }
        if (app.current is Screen.Watch) app.stack[app.stack.lastIndex] = Screen.Watch(e.video.id)
        return true
    }

    fun previous() {
        if (byChapters) {
            val now = Sys.nowMs()
            val ch = chapters
            val pos = chapterPos(now)
            val at = ch.indexOfLast { it.startMs <= pos + 500 }
            if (at <= 0 && backToEarlier(pos)) return
            jump(when {
                at < 0 -> 0L
                at == 0 || pos - ch[at].startMs > store.settings.value.chapterBackMs -> ch[at].startMs
                else -> ch[at - 1].startMs
            }, now)
        } else if (!backToEarlier(player.state.value.positionMs)) player.seekTo(0)
    }

    /** the queue was made by hand with Play next / Add to queue (#59): it stays until it has played or playback stops */
    var ownQueue by mutableStateOf(false)

    /** full screen locked: touches don't reach the controls until the lock is tapped */
    var locked by mutableStateOf(false)

    /** a video's ⋮ menu: right after the one playing (nothing playing: it plays now) */
    fun queueNext(v: Video) {
        if (video == null) { app.watch(v); return }
        leaveSavedList()
        // the rest of the list this video was opened from is not a queue you made: yours starts here (#66)
        val mine = if (ownQueue) queue else emptyList()
        queue = listOf(v) + mine.filter { it.id != v.id }
        ownQueue = true
    }

    fun queueAdd(v: Video) {
        if (video == null) { app.watch(v); return }
        leaveSavedList()
        val mine = if (ownQueue) queue else emptyList()
        queue = if (mine.any { it.id == v.id }) mine else mine + v
        ownQueue = true
    }

    /** the queue reordered by hand (#85): dragged by its handle, or Move up / Move down */
    fun moveInQueue(v: Video, to: Int) {
        val rest = queue.filter { it.id != v.id }
        if (rest.size == queue.size) return
        queue = rest.take(to.coerceIn(0, rest.size)) + v + rest.drop(to.coerceIn(0, rest.size))
        ownQueue = true
    }

    /** the queue in a new order; what plays now stays */
    fun shuffleQueue() {
        if (queue.size < 2) return
        queue = queue.shuffled()
        ownQueue = true
    }

    /** the queue made by hand, gone; the list this video came from isn't brought back */
    fun clearQueue() {
        leaveSavedList()
        queue = emptyList()
        ownQueue = false
    }

    fun unqueue(v: Video) {
        queue = queue.filter { it.id != v.id }
        if (queue.isEmpty()) ownQueue = false
    }

    /** a video: the sound alone, or the picture back, from where it is */
    fun setAudioOnly(on: Boolean) {
        if (soundOnly == on) return
        soundOnly = on
        replay(player.state.value.positionMs, autoplay = player.state.value.playing || player.state.value.buffering)
    }


    // Break and bedtime reminders are session-only. Daily totals come from AccountActivity.
    private var timerAccount: Triple<String, String, String>? = null
    private var timerPerson = ""
    private var timingKids = false
    private var lastTick = 0L
    private var pending = 0L
    /** when the bedtime reminder last came up (once a night) */
    private var bedSaid = 0L
    /** time played without a pause longer than 5 minutes, for the break reminder */
    private var streakMs = 0L
    private var lastPlaying = 0L

    private fun countTime(playing: Boolean, now: Long) {
        val s = store.settings.value
        val person = store.people.value.current
        val kids = s.kids && s.kidsMinutes > 0
        val account = if (store.incognito.value) null else StatsConsent.account(s)
        if (person != timerPerson || account != timerAccount || kids != timingKids) {
            timerAccount = account
            timerPerson = person
            timingKids = kids
            lastTick = 0L
            pending = 0L
            streakMs = 0L
            lastPlaying = 0L
            bedSaid = 0L
        }
        if (!kids && account == null) return
        if (!playing) { lastTick = 0L; return }
        if (kids && lastTick == 0L && app.kidsTimeUp()) {
            player.pause()
            app.reminder = tr(KIDS_TIME_UP)
            return
        }
        if (lastPlaying > 0 && now - lastPlaying > 5 * 60_000L) streakMs = 0
        lastPlaying = now
        val step = if (lastTick == 0L) 0L else (now - lastTick).coerceIn(0, 3000)
        lastTick = now
        pending += step
        if (kids) {
            if (pending >= 1000L) {
                val today = Sys.today()
                store.reminders.update { it.addKidsTime(today, pending / 1000) }
                pending %= 1000
                if (app.kidsTimeUp()) {
                    player.pause()
                    app.reminder = tr(KIDS_TIME_UP)
                }
            }
            return
        }
        streakMs += step
        if (pending >= 30_000) { pending %= 1000; checkReminders() }
    }

    /** A break after continuous playback and a reminder at bedtime. */
    private fun checkReminders() {
        val set = store.settings.value
        if (set.breakMinutes > 0 && streakMs >= set.breakMinutes * 60_000L) {
            streakMs = 0
            player.pause()
            app.reminder = tr("You've been watching for {n} minutes. Time for a short break?").replace("{n}", "${set.breakMinutes}")
        }
        if (bedtimeNow(set.bedStart, set.bedEnd, Sys.hour()) && Sys.nowMs() - bedSaid > 6 * 3600_000L) {
            bedSaid = Sys.nowMs()
            app.reminder = tr("It's your bedtime. Time to wind down?")
        }
    }
}


/** how long a suggested next video is counted down on the player before it starts */
const val UP_NEXT_MS = 5000L

/** how long after a video's end the next one starts. The countdown is there to be stopped, so it needs someone who sees
 *  it: with the phone locked a car's radio took the silence for a stop, and its Play began the same video again (#752) */
fun upNextWait(inList: Boolean, tv: Boolean, inSight: Boolean): Long = if (inList || tv || !inSight) 800L else UP_NEXT_MS

internal fun shouldSavePlaybackPosition(
    watchedLocked: Boolean,
    unwatchedAtSec: Long?,
    posSec: Long,
    closing: Boolean,
): Boolean {
    if (watchedLocked) return false
    if (unwatchedAtSec != null) {
        if (closing) return false
        if (kotlin.math.abs(posSec - unwatchedAtSec) < 3L) return false
    }
    return true
}

/** a speed picked in the player for the video [id] */
internal data class SpeedPick(val id: String, val speed: Float)

/** a speed [x] picked while [v] is open and [playingId] plays: for [v], or nothing while [v] still loads
 *  and the last video plays on (#367) */
internal fun speedPick(v: Video?, playingId: String?, x: Float): SpeedPick? =
    v?.takeIf { it.id == playingId }?.let { SpeedPick(it.id, x) }

internal fun startSpeed(set: Settings, id: String, picked: SpeedPick?): Float =
    picked?.takeIf { it.id == id }?.speed ?: set.speed

/** the quality cap [q] (1080 for 1080p; 0: none) as a frame height for [s]: a quality names a picture's short
 *  side, so a vertical one (a Short at 1080p is 1080x1920) may be as tall as its shape makes it */
fun heightCap(s: Stream, q: Int): Int {
    if (q <= 0) return Int.MAX_VALUE
    val f = s.video.filter { it.width > 0 && it.height > it.width }.maxByOrNull { it.height } ?: return q
    return q * f.height / f.width
}

/** The watch page can fail and retry independently of the playing stream. Main thread only. */
internal class WatchPageRequest(
    private val scope: CoroutineScope,
    private val fetch: suspend (String) -> Details = { Infos.get(scope, it) },
) {
    var failed by mutableStateOf(false)
        private set
    private var job: Job? = null

    fun cancel() {
        job?.cancel()
        job = null
        failed = false
    }

    fun start(id: String, show: CoroutineScope.(Details) -> Unit) {
        cancel()
        job = scope.launch {
            val page = try {
                fetch(id)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                ensureActive()
                Diag.note("watch page", e)
                failed = true
                return@launch
            }
            // The same video may have been reopened since this request started.
            ensureActive()
            show(page)
        }
    }
}
