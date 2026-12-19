package app.tubehaus.android

import android.app.ActivityManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.app.Activity
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.core.app.NotificationCompat
import app.tubehaus.data.Meta
import app.tubehaus.data.meta
import app.tubehaus.data.storeJson
import app.tubehaus.engine.Sys
import app.tubehaus.engine.Video
import app.tubehaus.ui.L
import app.tubehaus.ui.Quiet
import app.tubehaus.ui.Screen
import app.tubehaus.ui.tr
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File

/**
 * New video notifications on Android (Settings → New video notifications, on by default): about every
 * 15 minutes Android's own job scheduler wakes this, the subscriptions' feeds are read, and an upload not seen
 * before shows as a notification, while TubeHaus isn't on the screen (there the bell already counts it).
 * The same rules as the computer's (desktop/TrayMenu.kt): what was there the first time isn't news; Shorts,
 * channels muted in the bell and uploads older than two days are left out. Each upload or live stream
 * has its own notification, deep link and Watch later action.
 */
object UploadAlerts {
    private const val JOB_ID = 4711
    private const val CHANNEL = "uploads"
    internal const val NOTIFY_ID = 4712
    private const val POST_INTERVAL_MS = 300L
    private const val EVERY_MS = 15 * 60_000L
    private const val MAX_AGE_SEC = 2 * 86400L
    /** besides what the feeds list now, this many uploads seen before are remembered, so each is told once */
    private const val KEEP = 600

    /** asked at each start; a job already there is left as it is */
    fun schedule(ctx: Context) {
        val js = ctx.getSystemService(JobScheduler::class.java) ?: return
        if (js.getPendingJob(JOB_ID) != null) return
        js.schedule(
            JobInfo.Builder(JOB_ID, ComponentName(ctx, UploadAlertJob::class.java))
                .setPeriodic(EVERY_MS)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPersisted(true)
                .build(),
        )
    }

    private fun seenFile(ctx: Context) = File(ctx.filesDir, "upload-alerts-seen.txt")

    /** one look at the feeds; false when it should be tried again later */
    suspend fun check(ctx: Context): Boolean {
        val state = ctx.tube.state
        val person = state.store.people.value.current
        val set = state.store.settings.value
        if (!set.uploadAlerts || set.subsFeedOff || set.kids || state.store.lib.value.subs.isEmpty()) return true
        val all = runCatching { state.feed.all(force = true) }.getOrNull().orEmpty()
        if (all.isEmpty()) return false
        val file = seenFile(ctx)
        val first = !file.exists()
        val seen = if (first) emptyList() else file.readLines().filter { it.isNotBlank() }
        val (fresh, keep) = step(seen, all, set.bellMuted.toSet(), Sys.nowMs() / 1000 - MAX_AGE_SEC)
        if (!first && fresh.isNotEmpty() && !onScreen()) notify(ctx, fresh, person)
        file.writeText(keep.joinToString("\n"))
        return true
    }

    /**
     * One look, without Android: the uploads to tell (not seen before, no Short, not muted, newer than [from]) and
     * the uploads to remember for the next look. What the feeds list now goes last, so it is never the part let go
     * while it is still there: a stream live for days (whose time is when it was first seen, so it always looks
     * new) was among the first remembered and the first let go, and came back as news again and again.
     */
    internal fun step(seen: Collection<String>, all: List<Video>, muted: Set<String>, from: Long): Pair<List<Video>, List<String>> {
        val known = seen.toHashSet()
        val fresh = all.filter { it.id !in known && !it.short && it.channelId !in muted && it.publishedAt > from }.distinctBy { it.id }
        val now = all.mapTo(LinkedHashSet()) { it.id }
        val keep = (seen.filter { it !in now } + now).takeLast(now.size + KEEP)
        return fresh to keep
    }

    /** TubeHaus is the app in front */
    private fun onScreen(): Boolean {
        val info = ActivityManager.RunningAppProcessInfo()
        ActivityManager.getMyMemoryState(info)
        return info.importance <= ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND
    }

    internal suspend fun notify(ctx: Context, fresh: List<Video>, person: String, fetch: (suspend (String) -> Bitmap?)? = null) {
        val nm = ctx.getSystemService(NotificationManager::class.java) ?: return
        L.lang = ctx.tube.state.store.settings.value.lang.ifEmpty { "en" }
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel(CHANNEL, tr("New video notifications"), NotificationManager.IMPORTANCE_DEFAULT))
        if (Build.VERSION.SDK_INT >= 33 && ctx.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) return
        // Remove the previous version's combined alert, never another video's alert.
        nm.cancel(NOTIFY_ID)
        AlertPictures(ctx, fetch).use { pictures ->
            val store = ctx.tube.state.store
            for ((index, video) in fresh.withIndex()) {
                if (index > 0) delay(POST_INTERVAL_MS)
                if (store.people.value.current != person) return
                val before = store.settings.value
                val picture = pictures.load(video, before)
                val now = store.settings.value
                if (store.people.value.current != person || now.kids || !now.uploadAlerts || now.subsFeedOff) return
                if (video.channelId in now.bellMuted) continue
                val tag = "upload:$person:${video.id}"
                nm.notify(tag, NOTIFY_ID, notification(ctx, video, person, tag, index > 0, picture.takeIf { before == now }))
            }
        }
    }

    private fun notification(ctx: Context, video: Video, person: String, tag: String, quiet: Boolean, picture: Bitmap?): android.app.Notification {
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        val open = Intent(ctx, MainActivity::class.java).apply {
            action = Intent.ACTION_VIEW
            data = Uri.parse("https://www.youtube.com/watch?v=" + video.id)
            this.flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val save = Intent(ctx, WatchLaterActivity::class.java).apply {
            // PendingIntent identity includes the URI, but ignores the extras.
            action = "cc.baldeddu.tv.WATCH_LATER"
            data = Uri.fromParts("watchlater", tag, null)
            putExtra("person", person)
            putExtra("video", storeJson.encodeToString(Meta.serializer(), video.meta()))
        }
        return NotificationCompat.Builder(ctx, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(video.author.ifEmpty { "Baldeddu TV" })
            .setContentText(video.title)
            .apply {
                if (picture == null) setStyle(NotificationCompat.BigTextStyle().bigText(video.title))
                else {
                    setLargeIcon(Bitmap.createScaledBitmap(picture, 128, (128 * picture.height / picture.width).coerceIn(1, 128), true))
                    setStyle(NotificationCompat.BigPictureStyle().bigPicture(picture)
                        .bigLargeIcon(null as Bitmap?).setSummaryText(video.title))
                }
            }
            .setGroup(tag)
            .setSilent(quiet)
            .setOnlyAlertOnce(true)
            .setContentIntent(PendingIntent.getActivity(ctx, 0, open, flags))
            .addAction(R.drawable.ic_notification, tr("Watch later"), PendingIntent.getActivity(ctx, 0, save, flags))
            .setAutoCancel(true)
            .build()
    }
}

/** Android requires a notification tap to target an activity directly. Keep the write private
 * so a deep link to the exported MainActivity cannot add videos to someone's library. */
class WatchLaterActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        try {
            if (savedInstanceState == null) saveAndOpen()
        } finally {
            finish()
        }
    }

    private fun saveAndOpen() {
        val person = intent.getStringExtra("person") ?: return
        val json = intent.getStringExtra("video") ?: return
        val video = runCatching { storeJson.decodeFromString(Meta.serializer(), json).video() }.getOrNull() ?: return
        val tag = intent.data?.schemeSpecificPart ?: return
        if (tag != "upload:$person:${video.id}") return
        val state = tube.state
        val store = state.store
        if (store.people.value.current != person || store.settings.value.kids) return
        if (!store.inList("wl", video.id)) store.setInList("wl", video, true)
        state.scope.launch(Dispatchers.IO) {
            store.lib.flushNow()
            store.queue.flushNow()
        }
        getSystemService(NotificationManager::class.java)?.cancel(tag, UploadAlerts.NOTIFY_ID)
        if (state.fullscreen) state.setFull(false)
        state.goUnder(Screen.Library, Screen.Local("wl"))
        startActivity(Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
        })
    }
}

/** Android's job scheduler runs this about every 15 minutes (UploadAlerts) */
class UploadAlertJob : JobService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO + Quiet)
    private var work: Job? = null

    override fun onStartJob(params: JobParameters): Boolean {
        work = scope.launch {
            val ok = runCatching { UploadAlerts.check(applicationContext) }.getOrDefault(false)
            jobFinished(params, !ok)
        }
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean {
        work?.cancel()
        return true
    }
}
