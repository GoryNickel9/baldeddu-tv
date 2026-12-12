package app.tubehaus.android

import android.app.Notification
import android.app.NotificationManager
import android.os.Build
import androidx.test.platform.app.InstrumentationRegistry
import app.tubehaus.engine.Video
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeoutOrNull
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

class UploadAlertsInstrumentedTest {
    @Test fun separateActionsSaveOnlyTheSelectedUpload() = runBlocking {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val ctx = instrumentation.targetContext
        if (Build.VERSION.SDK_INT >= 33) {
            instrumentation.uiAutomation.grantRuntimePermission(ctx.packageName, android.Manifest.permission.POST_NOTIFICATIONS)
        }
        val nm = ctx.getSystemService(NotificationManager::class.java)!!
        val store = ctx.tube.state.store
        val person = store.people.value.current
        val first = Video("upload00001", "Video", "Channel")
        val live = Video("stream00001", "Live", "Channel", live = true)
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
            save.send()
            expectCount(1)
            assertEquals(ids.first(), alerts().single().tag)
            assertEquals(listOf(live.id), store.lib.value.wl.filter { it.id == first.id || it.id == live.id }.map { it.id })
        } finally {
            ids.forEach { nm.cancel(it, UploadAlerts.NOTIFY_ID) }
            if (store.inList("wl", live.id)) store.setInList("wl", live, false)
        }
    }
}
