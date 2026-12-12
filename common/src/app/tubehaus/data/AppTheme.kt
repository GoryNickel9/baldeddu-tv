package app.tubehaus.data

/** IDs 0 (system), 3 (AMOLED) and 4 (wallpaper) may still occur in backups. */
internal enum class AppTheme(val id: Int, val wire: String) {
    LIGHT(1, "light"),
    DARK(2, "dark"),
    GLASS(5, "spatial");

    /** Both the thumbnail backdrop and live player glow must obey the same theme. */
    val videoAmbient: Boolean get() = this != DARK

    companion object {
        fun fromId(id: Int) = entries.firstOrNull { it.id == id }

        fun resolve(id: Int, systemDark: Boolean) = fromId(id)
            ?: if (id == 3 || systemDark) DARK else LIGHT
    }
}
