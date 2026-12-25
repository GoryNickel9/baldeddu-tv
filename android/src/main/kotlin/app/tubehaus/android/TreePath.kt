package app.tubehaus.android

import java.io.File

/**
 * A folder picked in the system's picker, as a file path. The phone's own storage gives "primary:Movies", a card
 * "1A2B-3C4D:Videos", the Documents shortcut "home:Notes"; picked through Downloads it is the downloads provider's,
 * "raw:/storage/emulated/0/Download/Youtube" (a path already) or "downloads" (Downloads itself). Its "msf:123" ids
 * name no path: [name] (the folder's own name, asked of the provider) under Downloads is the best guess, then null.
 */
object TreePath {
    const val DOWNLOADS_AUTHORITY = "com.android.providers.downloads.documents"

    fun of(authority: String?, id: String, storage: File, downloads: File, name: () -> String? = { null }): String? {
        if ('\\' in id || '\u0000' in id) return null
        if (id.substringAfter(':', "").split('/').any { it == ".." || it == "." }) return null
        if (authority == DOWNLOADS_AUTHORITY) {
            if (id.startsWith("raw:")) return id.removePrefix("raw:").takeIf { it.startsWith("/") }
            if (id == "downloads") return downloads.path
            val n = name()?.takeIf {
                it.isNotBlank() && it != "." && it != ".." && '/' !in it && '\\' !in it && '\u0000' !in it
            } ?: return null
            return File(downloads, n).path
        }
        if (authority != "com.android.externalstorage.documents" || ':' !in id) return null
        val volume = id.substringBefore(':')
        val rel = id.substringAfter(':', "")
        if (rel.startsWith('/')) return null
        val base = when {
            volume.equals("primary", ignoreCase = true) -> storage
            volume.equals("home", ignoreCase = true) -> File(storage, "Documents")
            !volume.matches(Regex("[a-zA-Z0-9-]+")) -> return null
            else -> File("/storage/$volume")
        }
        return if (rel.isEmpty()) base.path else File(base, rel).path
    }
}
