package app.tubehaus.android

import android.app.Notification
import android.app.NotificationManager
import android.graphics.Bitmap
import android.os.Build
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.engine.Video
import app.tubehaus.ui.tr
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

class UploadAlertsInstrumentedTest {
    @Test fun liveStartReplacesScheduledNotification() = runBlocking {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        if (Build.VERSION.SDK_INT >= 33) {
            instrumentation.uiAutomation.grantRuntimePermission(ctx.packageName, android.Manifest.permission.POST_NOTIFICATIONS)
        }
        val nm = ctx.getSystemService(NotificationManager::class.java)!!
        val person = ctx.tube.state.store.people.value.current
        val video = Video("event", "Title", "Channel", upcoming = true)
        val tag = "upload:$person:${video.id}"
        suspend fun checkStatus(v: Video, label: String) {
            UploadAlerts.notify(ctx, listOf(v), person) { null }
            val expected = "${tr(label)} · Channel"
            fun posted() = nm.activeNotifications.singleOrNull { it.tag == tag }?.notification
            withTimeoutOrNull(5000) { while (posted()?.extras?.getString(Notification.EXTRA_TITLE) != expected) delay(50) }
            val alert = requireNotNull(posted())
            assertEquals(expected, alert.extras.getString(Notification.EXTRA_TITLE))
            assertEquals("Title", alert.extras.getString(Notification.EXTRA_TEXT))
            assertEquals(!v.live, alert.flags and Notification.FLAG_ONLY_ALERT_ONCE != 0)
        }
        try {
            checkStatus(video, "Scheduled live stream")
            checkStatus(video.copy(live = true, upcoming = false), "Live")
        } finally {
            nm.cancel(tag, UploadAlerts.NOTIFY_ID)
        }
    }

    @Test fun onlyAllowedPicturesArePosted() = runBlocking {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        if (Build.VERSION.SDK_INT >= 33) {
            instrumentation.uiAutomation.grantRuntimePermission(ctx.packageName, android.Manifest.permission.POST_NOTIFICATIONS)
        }
        val nm = ctx.getSystemService(NotificationManager::class.java)!!
        val store = ctx.tube.state.store
        val before = store.settings.value
        val person = store.people.value.current
        // Short fixture ID bypasses the remote branding service.
        val video = Video("fixture", "Test", "Channel", channelId = "test")
        val tag = "upload:$person:${video.id}"
        val normal = before.withHiddenThumbnails(false)
        val arrow = normal.withDeArrow(true).copy(arrow = app.tubehaus.engine.ArrowOptions(fallback = "middle"))
        val bitmap = Bitmap.createBitmap(320, 180, Bitmap.Config.ARGB_8888)
        suspend fun check(settings: app.tubehaus.data.Settings, url: String?, visible: Boolean, change: Boolean = false) {
            store.settings.update { settings }
            val requests = mutableListOf<String>()
            UploadAlerts.notify(ctx, listOf(video), person) {
                requests += it
                if (change) store.settings.update { normal.withHiddenThumbnails(true) }
                if (visible || change) bitmap else null
            }
            assertEquals(listOfNotNull(url), requests)
            fun posted() = nm.activeNotifications.singleOrNull { it.tag == tag }?.notification
            withTimeoutOrNull(3000) { while (posted() == null) delay(50) }
            val alert = requireNotNull(posted())
            assertEquals(visible, alert.getLargeIcon() != null)
            assertEquals(visible, alert.extras.containsKey(Notification.EXTRA_PICTURE) ||
                alert.extras.containsKey("android.pictureIcon"))
            nm.cancel(tag, UploadAlerts.NOTIFY_ID)
            withTimeoutOrNull(3000) { while (posted() != null) delay(50) }
            delay(300)
        }
        try {
            val frame = "https://i.ytimg.com/vi/fixture/hq2.jpg"
            check(normal, video.thumb, true)
            check(normal.withHiddenThumbnails(true), null, false)
            check(arrow, frame, true)
            check(arrow, frame, false)
            check(arrow.copy(dearrowThumbs = false), null, false)
            check(arrow.copy(arrow = arrow.arrow.copy(channels = mapOf("test" to "titles"))), null, false)
            check(normal, video.thumb, false, change = true)
        } finally {
            nm.cancel(tag, UploadAlerts.NOTIFY_ID)
            store.settings.update { before }
        }
    }

    @Test fun separateActionsSaveOnlyTheSelectedUpload() = runBlocking {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        if (Build.VERSION.SDK_INT >= 33) {
            instrumentation.uiAutomation.grantRuntimePermission(ctx.packageName, android.Manifest.permission.POST_NOTIFICATIONS)
        }
        val nm = ctx.getSystemService(NotificationManager::class.java)!!
        val store = ctx.tube.state.store
        val person = store.people.value.current
        val first = Video("upload01", "Video", "Channel")
        val live = Video("stream01", "Live", "Channel", live = true)
        val ids = listOf(first, live).map { "upload:$person:${it.id}" }
        fun alerts() = nm.activeNotifications.filter { it.tag in ids }
        suspend fun expectCount(n: Int) {
            withTimeoutOrNull(10000) { while (alerts().size != n) delay(50) }
            assertEquals("Pending alerts, live saved = ${store.inList("wl", live.id)}", n, alerts().size)
        }
        try {
            UploadAlerts.notify(ctx, listOf(first, live), person)
            expectCount(2)
            val (a, b) = ids.map { id -> alerts().single { it.tag == id }.notification }
            assertNotEquals(a.contentIntent, b.contentIntent)
            assertNotEquals(a.group, b.group)
            assertEquals("Video", a.extras.getString(Notification.EXTRA_TEXT))
            assertEquals("Live", b.extras.getString(Notification.EXTRA_TEXT))
            val save = b.actions.single().actionIntent
            assertNotEquals(a.actions.single().actionIntent, save)
            if (Build.VERSION.SDK_INT >= 31) {
                assertEquals(true, save.isBroadcast)
                assertEquals(true, b.contentIntent.isActivity)
            }
            val screen = ctx.tube.state.current
            save.send()
            expectCount(1)
            assertEquals(ids.first(), alerts().single().tag)
            instrumentation.runOnMainSync { assertEquals(screen, ctx.tube.state.current) }
            assertEquals(listOf(live.id), store.lib.value.wl.filter { it.id == first.id || it.id == live.id }.map { it.id })
        } finally {
            ids.forEach { nm.cancel(it, UploadAlerts.NOTIFY_ID) }
            if (store.inList("wl", live.id)) store.setInList("wl", live, false)
        }
    }
}
