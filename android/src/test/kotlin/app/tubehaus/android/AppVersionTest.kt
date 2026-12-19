package app.tubehaus.android

import app.tubehaus.engine.Remote
import app.tubehaus.ui.VERSION
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AppVersionTest {
    private fun offer(installed: String, published: String) = Remote.selectRelease(
        """[{"tag_name":"app-v$published","assets":[{"name":"BaldedduTV.apk","browser_download_url":"https://example.test/app.apk"}]}]""",
        "app-v", installed
    ) { it == "BaldedduTV.apk" }

    @Test fun neverOffersTheInstalledApkAgain() {
        assertEquals(BuildConfig.VERSION_NAME, VERSION)
        assertNull(offer(VERSION, BuildConfig.VERSION_NAME))
        assertNull(offer("1.0.21", "1.0.21"))
        assertNull(offer("1.0.22", "1.0.21"))
    }

    @Test fun stillOffersNewVersions() {
        assertEquals("1.0.21", offer("1.0.20", "1.0.21")?.version)
        assertEquals("1.0.22", offer("1.0.21", "1.0.22")?.version)
        assertEquals("1.0.23", offer("1.0.22", "1.0.23")?.version)
        assertEquals("https://example.test/app.apk", offer("1.0.9", "1.0.10")?.download)
    }
}
