package app.tubehaus.android

import app.tubehaus.data.PlaylistData
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CarLibraryTest {
    @Test
    fun splitsPlayableVideoIds() {
        assertEquals(CarLibrary.HOME to "dQw4w9WgXcQ", CarLibrary.split("home|dQw4w9WgXcQ"))

        assertNull(CarLibrary.split(""))
        assertNull(CarLibrary.split("no-separator"))
        assertNull(CarLibrary.split("|dQw4w9WgXcQ"))
        assertNull(CarLibrary.split("history|"))
    }

    @Test
    fun playlistVoiceSearchPrefersExactMatchAndIgnoresPunctuation() {
        val lists = mapOf("a" to PlaylistData("Viaggi in Italia"), "b" to PlaylistData("Viaggi"))
        assertEquals("b", CarLibrary.matchLocalPlaylist("viaggi!", lists)?.first)
        assertEquals("a", CarLibrary.matchLocalPlaylist("Italia", lists)?.first)
        assertNull(CarLibrary.matchLocalPlaylist("", lists))
        assertNull(CarLibrary.matchLocalPlaylist("Sport", lists))
    }
}
