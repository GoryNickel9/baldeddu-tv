package app.tubehaus.engine

import okio.Path.Companion.toOkioPath
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class CrashReportsTest {
    @get:Rule val folder = TemporaryFolder()

    @Test fun dialogOnceButCopySurvivesDismissalAndRestart() {
        val dir = folder.root.toOkioPath()
        val reports = CrashReports(dir)
        assertEquals("", reports.errorLog("", null))
        (dir / "crash.txt").writeText("first")
        assertEquals("first", reports.takePending())
        val next = CrashReports(dir)
        assertNull(next.takePending())
        assertEquals("first", next.errorLog("", null))
        (dir / "crash.txt").writeText("second")
        assertEquals("second", next.takePending())
        assertEquals("second\n\nANR\n\nfeed", CrashReports(dir).errorLog("feed", "ANR"))
    }

    @Test fun systemExitWithoutStackTraceIsStillCopyable() {
        val reports = CrashReports(folder.root.toOkioPath())
        assertNull(reports.takePending())
        assertEquals("LOW_MEMORY", reports.errorLog("", "LOW_MEMORY"))
    }
}
