package app.tubehaus.engine

import okio.FileSystem
import okio.Path

/** Present a crash once, but keep the latest report available to Copy error log after dismissal. */
internal class CrashReports(private val dir: Path) {
    private val pending = dir / "crash.txt"
    private val latest = dir / "last-crash.txt"

    fun takePending(): String? {
        val report = read(pending) ?: return null
        // If moving fails, leave the original intact and still offer the report.
        runCatching { FileSystem.SYSTEM.atomicMove(pending, latest) }
            .onFailure { Diag.note("archive crash", it) }
        return report
    }

    fun errorLog(session: String, exit: String?): String =
        listOfNotNull(read(pending) ?: read(latest), exit, session)
            .filter { it.isNotBlank() }.joinToString("\n\n")

    private fun read(path: Path): String? = runCatching {
        path.readTextOrNull()?.takeIf { it.isNotBlank() }
    }.onFailure { Diag.note("read crash", it) }.getOrNull()
}
