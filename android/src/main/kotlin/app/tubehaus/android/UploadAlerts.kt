package app.tubehaus.android

import app.tubehaus.data.BellFilter

import android.app.ActivityManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import app.tubehaus.data.Meta
import app.tubehaus.data.meta
import app.tubehaus.data.storeJson
import app.tubehaus.engine.Sys
import app.tubehaus.engine.Video
import app.tubehaus.ui.L
import app.tubehaus.ui.Quiet
import app.tubehaus.ui.broadcastLabel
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
        if (!first && fresh.isNotEmpty() && !onScreen()) {
            val alerts = BellFilter(state.store.settings.value, state.store.lib.value.hist)
            notify(ctx, fresh.filter(alerts::accepts), person)
        }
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
        // Old files contain plain video IDs. Promote one entry to live:<id> at
        // the start and never downgrade it on a transient RSS-only read or replay.
        val known = seen.toHashSet()
        val current = linkedMapOf<String, Video>()
        for (v in all) if (v.live || v.id !in current) current[v.id] = v
        val fresh = mutableListOf<Video>()
        val now = current.values.map { v ->
            val start = "live:${v.id}"
            val key = if (v.live || start in known) start else v.id
            if (key !in known && !v.short && v.channelId !in muted && v.publishedAt > from) fresh.add(v)
            key
        }
        val keep = seen.filter { it.removePrefix("live:") !in current }.takeLast(KEEP) + now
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
                if (!BellFilter(now, store.lib.value.hist).accepts(video)) continue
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
        val save = Intent(ctx, WatchLaterReceiver::class.java).apply {
            // PendingIntent identity includes the URI, but ignores the extras.
            action = "cc.baldeddu.tv.WATCH_LATER"
            // Prioritize the tap over queued background broadcasts without starting an activity.
            addFlags(Intent.FLAG_RECEIVER_FOREGROUND)
            data = Uri.fromParts("watchlater", tag, null)
            putExtra("person", person)
            putExtra("video", storeJson.encodeToString(Meta.serializer(), video.meta()))
        }
        val channel = video.author.ifEmpty { "Baldeddu TV" }
        val status = video.broadcastLabel()
        return NotificationCompat.Builder(ctx, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(if (status == null) channel else "$status · $channel")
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
            // Same tag replaces the announcement. The start can ring even
            // when the announcement is still in the notification shade.
            .setOnlyAlertOnce(!video.live)
            .setContentIntent(PendingIntent.getActivity(ctx, 0, open, flags))
            .addAction(R.drawable.ic_notification, tr("Watch later"), PendingIntent.getBroadcast(ctx, 0, save, flags))
            .setAutoCancel(true)
            .build()
    }
}

/** Save from the notification without bringing the app task to the foreground. */
class WatchLaterReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val person = intent.getStringExtra("person") ?: return
        val json = intent.getStringExtra("video") ?: return
        val video = runCatching { storeJson.decodeFromString(Meta.serializer(), json).video() }.getOrNull() ?: return
        val tag = intent.data?.schemeSpecificPart ?: return
        if (tag != "upload:$person:${video.id}") return
        val state = context.tube.state
        val store = state.store
        if (store.people.value.current != person || store.settings.value.kids) return
        if (!store.inList("wl", video.id)) store.setInList("wl", video, true)
        val pending = goAsync()
        state.scope.launch(Dispatchers.IO) {
            store.lib.flushNow()
            store.queue.flushNow()
            context.getSystemService(NotificationManager::class.java)?.cancel(tag, UploadAlerts.NOTIFY_ID)
        }.invokeOnCompletion { pending.finish() }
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
