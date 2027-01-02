package app.tubehaus.android

import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.net.Uri
import android.os.Bundle
import android.os.ParcelFileDescriptor
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.ForwardingPlayer
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.LibraryResult
import androidx.media3.session.MediaLibraryService.LibraryParams
import androidx.media3.session.MediaLibraryService.MediaLibrarySession
import androidx.media3.session.CommandButton
import androidx.media3.session.MediaConstants
import androidx.media3.session.MediaSession
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionResult
import app.tubehaus.data.Meta
import app.tubehaus.data.PlaylistData
import app.tubehaus.engine.Net
import app.tubehaus.engine.Video
import app.tubehaus.engine.YouTube
import app.tubehaus.ui.L
import app.tubehaus.ui.tr
import com.google.common.collect.ImmutableList
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import com.google.common.util.concurrent.SettableFuture
import java.io.File
import java.io.FileNotFoundException
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.launch
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Request

@OptIn(UnstableApi::class)
class CarLibrary(private val ctx: Context) : MediaLibrarySession.Callback {
    companion object {
        const val ROOT = "root"
        const val HOME = "home"
        const val SUBS = "subs"
        const val HISTORY = "history"
        const val LIBRARY = "library"
        const val WL = "wl"
        const val LIKES = "likes"
        const val OFFLINE = "offline"
        const val SEARCH = "search"
        const val PL = "pl:"
        const val EXTRA_FOCUS = "android.intent.extra.focus"
        const val EXTRA_TITLE = "android.intent.extra.title"
        const val EXTRA_PLAYLIST = "android.intent.extra.playlist"
        const val FOCUS_PLAYLIST = "vnd.android.cursor.item/playlist"
        /** the most a list shows (and a queue takes) */
        const val MAX = 100
        val LIKE: SessionCommand by lazy { SessionCommand("app.tubehaus.LIKE", Bundle.EMPTY) }

        /** a list's id and the item's id out of a playable media id */
        internal fun split(mediaId: String): Pair<String, String>? {
            val i = mediaId.lastIndexOf('|')
            if (i <= 0 || i == mediaId.length - 1) return null
            return mediaId.substring(0, i) to mediaId.substring(i + 1)
        }

        private fun normKey(s: String): String = s.lowercase().filter { it.isLetterOrDigit() }

        internal fun matchLocalPlaylist(query: String, playlists: Map<String, PlaylistData>): Pair<String, PlaylistData>? {
            val nq = normKey(query)
            if (nq.isEmpty()) return null
            val entries = playlists.entries.map { it.key to it.value }
            fun findIn(pool: List<Pair<String, PlaylistData>>): Pair<String, PlaylistData>? {
                pool.firstOrNull { normKey(it.second.title) == nq }?.let { return it }
                return pool
                    .mapNotNull { entry ->
                        val nt = normKey(entry.second.title)
                        if (nt.isNotEmpty() && (nt.contains(nq) || nq.contains(nt))) entry to nt.length else null
                    }
                    .minByOrNull { it.second }
                    ?.first
            }
            return findIn(entries)
        }
    }

    private val app get() = ctx.tube.state

    val shown = ConcurrentHashMap<String, List<Video>>()

    override fun onConnect(session: MediaSession, controller: MediaSession.ControllerInfo): MediaSession.ConnectionResult {
        if (isCar(session, controller)) ctx.tube.platform.androidPlayer.audioOnly(true)
        // Media3 1.11's default callback returns a placeholder with empty commands.
        // Keep this controller's player permissions and extend only its session commands.
        val result = MediaSession.ConnectionResult.AcceptedResultBuilder(session, controller)
        val commands = result.build().availableSessionCommands
        return result.setAvailableSessionCommands(commands.buildUpon().add(LIKE).build())
            .setMediaButtonPreferences(mediaButtons())
            .build()
    }

    override fun onCustomCommand(session: MediaSession, controller: MediaSession.ControllerInfo, customCommand: SessionCommand, args: Bundle): ListenableFuture<SessionResult> {
        when (customCommand.customAction) {
            LIKE.customAction -> toggleLike()
            else -> return super.onCustomCommand(session, controller, customCommand, args)
        }
        session.setMediaButtonPreferences(mediaButtons())
        return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
    }

    fun liked(): Boolean {
        val id = app.playback.video?.id ?: return false
        return app.store.lib.value.likes.any { it.id == id }
    }

    private fun toggleLike() {
        val v = app.playback.video ?: return
        app.store.setInList("likes", v, !liked())
    }

    fun likeButton(): CommandButton =
        CommandButton.Builder(if (liked()) CommandButton.ICON_HEART_FILLED else CommandButton.ICON_HEART_UNFILLED)
            .setDisplayName(tr("Like")).setSessionCommand(LIKE).build()

    fun mediaButtons(): List<CommandButton> = listOf(likeButton())

    // whether a car is still there is read from the controllers connected now, not counted: a count could stay
    // above zero when a car went without saying so, and the picture stayed off until the app was closed (#129)
    override fun onDisconnected(session: MediaSession, controller: MediaSession.ControllerInfo) {
        if (!isCar(session, controller)) return
        val still = session.connectedControllers.any { it != controller && isCar(session, it) }
        if (!still) ctx.tube.platform.androidPlayer.audioOnly(false)
    }

    private fun isCar(s: MediaSession, c: MediaSession.ControllerInfo) = s.isAutoCompanionController(c) || s.isAutomotiveController(c)

    override fun onGetLibraryRoot(session: MediaLibrarySession, browser: MediaSession.ControllerInfo, params: LibraryParams?): ListenableFuture<LibraryResult<MediaItem>> {
        // the phone's "recent media" card asks for this too: only the car gets the lists
        if (params?.isRecent == true) return Futures.immediateFuture(LibraryResult.ofError(LibraryResult.RESULT_ERROR_NOT_SUPPORTED))
        L.lang = app.store.settings.value.lang.ifEmpty { "en" }
        val extras = Bundle().apply {
            putBoolean("android.media.browse.SEARCH_SUPPORTED", true)
            putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_BROWSABLE, MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)
            putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_PLAYABLE, MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)
        }
        return Futures.immediateFuture(LibraryResult.ofItem(folder(ROOT, "Baldeddu TV"), LibraryParams.Builder().setExtras(extras).build()))
    }

    override fun onGetItem(session: MediaLibrarySession, browser: MediaSession.ControllerInfo, mediaId: String): ListenableFuture<LibraryResult<MediaItem>> {
        val (parent, id) = split(mediaId) ?: return Futures.immediateFuture(LibraryResult.ofError(LibraryResult.RESULT_ERROR_BAD_VALUE))
        val v = shown[parent]?.firstOrNull { it.id == id } ?: Video(id, "")
        return Futures.immediateFuture(LibraryResult.ofItem(video(parent, v), null))
    }

    override fun onGetChildren(
        session: MediaLibrarySession, browser: MediaSession.ControllerInfo, parentId: String, page: Int, pageSize: Int, params: LibraryParams?,
    ): ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> = future {
        val items = when {
            parentId == ROOT -> listOf(
                folder(HOME, tr("Home"), mediaType = MediaMetadata.MEDIA_TYPE_FOLDER_VIDEOS),
                folder(SUBS, tr("Subscriptions"), mediaType = MediaMetadata.MEDIA_TYPE_FOLDER_VIDEOS),
                folder(LIBRARY, tr("Library"), mediaType = MediaMetadata.MEDIA_TYPE_FOLDER_MIXED),
            )
            parentId == LIBRARY -> buildList {
                add(folder(HISTORY, tr("History")))
                add(folder(WL, tr("Watch later")))
                add(folder(LIKES, tr("Liked videos")))
                add(folder(OFFLINE, tr("Downloads")))
                for ((id, p) in app.store.lib.value.playlists) add(folder(PL + id, p.title, mediaType = MediaMetadata.MEDIA_TYPE_PLAYLIST))
            }
            else -> videos(parentId).also { shown[parentId] = it }.map { video(parentId, it) }
        }
        LibraryResult.ofItemList(pageOf(items, page, pageSize), params)
    }

    override fun onSearch(session: MediaLibrarySession, browser: MediaSession.ControllerInfo, query: String, params: LibraryParams?): ListenableFuture<LibraryResult<Void>> {
        app.scope.launch {
            val items = runCatching { buildSearchItems(searchAll(query)) }.getOrDefault(emptyList())
            session.notifySearchResultChanged(browser, query, items.size, params)
        }
        return Futures.immediateFuture(LibraryResult.ofVoid())
    }

    override fun onGetSearchResult(
        session: MediaLibrarySession, browser: MediaSession.ControllerInfo, query: String, page: Int, pageSize: Int, params: LibraryParams?,
    ): ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> = future {
        val res = lastSearch?.takeIf { it.query == query } ?: searchAll(query)
        LibraryResult.ofItemList(pageOf(buildSearchItems(res), page, pageSize), params)
    }

    private data class CarSearchResults(
        val query: String,
        val videos: List<Video>,
    )

    @Volatile private var lastSearch: CarSearchResults? = null

    private suspend fun searchAll(q: String): CarSearchResults {
        val videos = runCatching {
            YouTube.search(q, YouTube.Filter.VIDEOS).items.filterIsInstance<Video>().filter { !it.short }.take(20)
        }.getOrDefault(emptyList())
        shown[SEARCH] = videos
        return CarSearchResults(q, videos).also { lastSearch = it }
    }

    private fun buildSearchItems(res: CarSearchResults) = res.videos.map { video(SEARCH, it) }

    override fun onAddMediaItems(session: MediaSession, controller: MediaSession.ControllerInfo, mediaItems: List<MediaItem>): ListenableFuture<List<MediaItem>> {
        val meta = mediaItems.firstOrNull()?.requestMetadata
        val ex = meta?.extras
        val isVoice = meta != null && (meta.searchQuery != null || ex?.containsKey(EXTRA_FOCUS) == true)
        if (!isVoice) return Futures.immediateFuture(mediaItems)
        val playlist = ex?.getString(EXTRA_PLAYLIST).orEmpty().trim()
        val query = playlist.ifEmpty { meta?.searchQuery.orEmpty().trim() }
            .ifEmpty { ex?.getString(EXTRA_TITLE).orEmpty().trim() }
        return future {
            val parent = when {
                query.isBlank() -> HOME
                playlist.isNotEmpty() || ex?.getString(EXTRA_FOCUS) == FOCUS_PLAYLIST -> when (normKey(query)) {
                    "favorites", "likedvideos", normKey(tr("Liked videos")) -> LIKES
                    "downloads", normKey(tr("Downloads")) -> OFFLINE
                    "watchlater", normKey(tr("Watch later")) -> WL
                    "history", normKey(tr("History")) -> HISTORY
                    else -> matchLocalPlaylist(query, app.store.lib.value.playlists)?.let { PL + it.first }
                }
                else -> null
            }
            if (parent == null) buildSearchItems(searchAll(query))
            else videos(parent).also { shown[parent] = it }.map { video(parent, it) }
        }
    }

    override fun onPlaybackResumption(session: MediaSession, controller: MediaSession.ControllerInfo): ListenableFuture<MediaSession.MediaItemsWithStartPosition> {
        val recent = app.store.lib.value.hist.take(MAX).map { it.video() }
        if (recent.isEmpty()) return Futures.immediateFailedFuture(UnsupportedOperationException("nothing watched yet"))
        shown[HISTORY] = recent
        return Futures.immediateFuture(MediaSession.MediaItemsWithStartPosition(
            listOf(video(HISTORY, recent.first())), 0, C.TIME_UNSET))
    }

    private suspend fun videos(parent: String): List<Video> {
        val lib = app.store.lib.value
        val list = when {
            parent == HOME -> app.rec.home(40)
            parent == SUBS -> app.feed.cached().ifEmpty { app.feed.all() }.filter { !it.short }
            parent == HISTORY -> lib.hist.map { it.video() }
            parent == WL -> lib.wl.map { it.video() }
            parent == LIKES -> lib.likes.map { it.video() }
            parent == OFFLINE -> app.offline.saved.value.items.values.sortedByDescending { it.at }.map { it.asVideo() }
            parent.startsWith(PL) -> lib.playlists[parent.removePrefix(PL)]?.items?.map { it.video() }.orEmpty()
            else -> emptyList()
        }
        return list.take(MAX)
    }

    private fun folder(
        id: String,
        title: String,
        mediaType: Int = MediaMetadata.MEDIA_TYPE_FOLDER_MIXED,
        groupTitle: String? = null,
        gridChildren: Boolean = false,
    ): MediaItem {
        val extras = Bundle().apply {
            if (groupTitle != null) putString(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_GROUP_TITLE, groupTitle)
            if (gridChildren) putInt(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_BROWSABLE, MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_GRID_ITEM)
        }
        return MediaItem.Builder().setMediaId(id)
            .setMediaMetadata(
                MediaMetadata.Builder().setTitle(title).setIsBrowsable(true).setIsPlayable(false)
                    .setMediaType(mediaType)
                    .apply { if (!extras.isEmpty) setExtras(extras) }
                    .build(),
            ).build()
    }

    /** a video in a list: its id says which list, so the ones after it can follow */
    private fun video(parent: String, v: Video, groupTitle: String? = null): MediaItem {
        val extras = Bundle().apply {
            if (groupTitle != null) putString(MediaConstants.EXTRAS_KEY_CONTENT_STYLE_GROUP_TITLE, groupTitle)
        }
        return MediaItem.Builder().setMediaId("$parent|${v.id}")
            .setUri("tubehaus://video/${v.id}")
            .setMediaMetadata(
                MediaMetadata.Builder().setTitle(v.title).setArtist(v.author).setArtworkUri(if (app.store.settings.value.hideThumbs) null else ArtProvider.uri(ctx, v.id))
                    .setIsBrowsable(false).setIsPlayable(true).setMediaType(MediaMetadata.MEDIA_TYPE_VIDEO)
                    .apply { if (!extras.isEmpty) setExtras(extras) }
                    .build(),
            ).build()
    }

    fun split(mediaId: String): Pair<String, String>? = Companion.split(mediaId)

    private fun pageOf(items: List<MediaItem>, page: Int, size: Int): List<MediaItem> =
        if (size <= 0 || size == Int.MAX_VALUE) items else items.drop(page * size).take(size)

    /** runs [f] on the app's scope; a failed load shows an empty list rather than an error */
    private fun <T> future(f: suspend () -> T): ListenableFuture<T> {
        val r = SettableFuture.create<T>()
        app.scope.launch { runCatching { f() }.onSuccess { r.set(it) }.onFailure { r.setException(it) } }
        return r
    }
}

@OptIn(UnstableApi::class)
class CarPlayer(private val ctx: Context, exo: Player, private val lib: CarLibrary) : ForwardingPlayer(exo) {
    private val app get() = ctx.tube.state
    override fun setMediaItems(items: List<MediaItem>, startIndex: Int, startPositionMs: Long) = open(items, startIndex, startPositionMs)
    override fun setMediaItems(items: List<MediaItem>, resetPosition: Boolean) = open(items, 0, C.TIME_UNSET)
    override fun setMediaItems(items: List<MediaItem>) = open(items, 0, C.TIME_UNSET)
    override fun setMediaItem(item: MediaItem) = open(listOf(item), 0, C.TIME_UNSET)
    override fun setMediaItem(item: MediaItem, startPositionMs: Long) = open(listOf(item), 0, startPositionMs)
    override fun setMediaItem(item: MediaItem, resetPosition: Boolean) = open(listOf(item), 0, C.TIME_UNSET)

    private fun open(items: List<MediaItem>, index: Int, startMs: Long) {
        val picked = items.getOrNull(index.coerceAtLeast(0)) ?: return
        val (parent, id) = lib.split(picked.mediaId) ?: return
        val list = lib.shown[parent].orEmpty()
        val at = list.indexOfFirst { it.id == id }
        val v = list.getOrNull(at) ?: Video(id, picked.mediaMetadata.title?.toString() ?: "", picked.mediaMetadata.artist?.toString() ?: "")
        val queue = if (at >= 0) list.drop(at + 1).filter { !it.live } else emptyList()
        app.playback.open(v, queue, startSec = startMs.takeIf { it > 0 && it != C.TIME_UNSET }?.let { it / 1000 })
    }

    override fun seekToNext() = app.playback.skipNext()
    override fun seekToNextMediaItem() = app.playback.skipNext()
    override fun hasNextMediaItem(): Boolean = app.playback.next != null || app.playback.byChapters
    override fun seekToPrevious() { if (app.playback.canPrevious) app.playback.previous() else super.seekToPrevious() }
    override fun seekToPreviousMediaItem() { if (app.playback.canPrevious) app.playback.previous() else super.seekToPreviousMediaItem() }
    override fun hasPreviousMediaItem(): Boolean = app.playback.canPrevious || super.hasPreviousMediaItem()

    // A car's repeat-all command would repeat the only item in ExoPlayer.
    // User-selected looping still goes directly through AndroidPlayer.
    override fun setRepeatMode(repeatMode: Int) = Unit

    private fun withNext(c: Player.Commands): Player.Commands =
        if (wrappedPlayer.mediaItemCount == 0) c
        else c.buildUpon().remove(Player.COMMAND_SET_REPEAT_MODE).addAll(Player.COMMAND_SEEK_TO_NEXT, Player.COMMAND_SEEK_TO_NEXT_MEDIA_ITEM)
            .let { if (app.playback.canPrevious) it.addAll(Player.COMMAND_SEEK_TO_PREVIOUS, Player.COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM) else it }
            .build()

    override fun getAvailableCommands(): Player.Commands = withNext(super.getAvailableCommands())
    override fun isCommandAvailable(command: Int): Boolean = withNext(super.getAvailableCommands()).contains(command)
}

/**
 * Thumbnails for the car's lists. Android Auto only loads pictures from content:// addresses, so
 * this fetches YouTube's (the 16:9 one without black bars) and hands over a copy kept in the cache.
 */
class ArtProvider : ContentProvider() {
    companion object {
        fun uri(ctx: Context, id: String): Uri = Uri.parse("content://${ctx.packageName}.art/$id.jpg")

        private val ID = Regex("[A-Za-z0-9_-]{11}")
        private val KEY = Regex("u_[0-9a-f]{24}")
        private val ALLOWED_HOSTS = setOf(
            "i.ytimg.com",
            "i9.ytimg.com",
            "lh3.googleusercontent.com",
            "yt3.googleusercontent.com",
            "yt3.ggpht.com",
        )
        private val urls = object : LinkedHashMap<String, String>(128, 0.75f, true) {
            override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, String>?) = size > 1000
        }

        internal fun isAllowedArtUrl(raw: String): Boolean {
            val u = raw.toHttpUrlOrNull() ?: return false
            return u.isHttps && u.port == 443 && u.username.isEmpty() && u.password.isEmpty() && u.host.lowercase() in ALLOWED_HOSTS
        }

        internal fun register(url: String): String? {
            if (!isAllowedArtUrl(url)) return null
            val digest = MessageDigest.getInstance("SHA-256").digest(url.toByteArray(Charsets.UTF_8))
            val hex = digest.joinToString("") { "%02x".format(it) }
            val key = "u_" + hex.take(24)
            synchronized(urls) { urls[key] = url }
            return key
        }

        fun uriFor(ctx: Context, videoId: String, artUrl: String): Uri? {
            if (artUrl.isNotEmpty()) {
                register(artUrl)?.let { return Uri.parse("content://${ctx.packageName}.art/$it.jpg") }
            }
            return if (ID.matches(videoId)) uri(ctx, videoId) else null
        }

        internal fun isValidSegment(segment: String): Boolean = ID.matches(segment) || KEY.matches(segment)

        internal fun resolveTargetUrl(segment: String): String? = when {
            KEY.matches(segment) -> synchronized(urls) { urls[segment] }?.takeIf(::isAllowedArtUrl)
            ID.matches(segment) -> "https://i.ytimg.com/vi/$segment/mqdefault.jpg"
            else -> null
        }
    }

    override fun onCreate() = true

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        val seg = uri.lastPathSegment?.removeSuffix(".jpg")?.takeIf(::isValidSegment) ?: throw FileNotFoundException(uri.toString())
        val dir = File(context!!.cacheDir, "art").apply { mkdirs() }
        val f = File(dir, "$seg.jpg")
        if (f.length() == 0L) {
            val url = resolveTargetUrl(seg) ?: throw FileNotFoundException(uri.toString())
            val part = File(dir, "$seg.${Thread.currentThread().id}.part")
            try {
                Net.client.newCall(Request.Builder().url(url).build()).execute().use { r ->
                    if (!r.isSuccessful) throw FileNotFoundException("HTTP ${r.code}")
                    part.outputStream().use { out -> r.body!!.byteStream().copyTo(out) }
                }
                part.renameTo(f)
            } catch (e: Exception) {
                part.delete()
                throw FileNotFoundException(e.message)
            }
            // keep the newest few hundred
            dir.listFiles()?.filter { it.name.endsWith(".jpg") }?.sortedByDescending { it.lastModified() }?.drop(400)?.forEach { it.delete() }
        }
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY)
    }

    override fun getType(uri: Uri) = "image/jpeg"
    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, args: Array<out String>?, sort: String?): Cursor? = null
    override fun insert(uri: Uri, values: ContentValues?): Uri? = null
    override fun delete(uri: Uri, selection: String?, args: Array<out String>?) = 0
    override fun update(uri: Uri, values: ContentValues?, selection: String?, args: Array<out String>?) = 0
}
