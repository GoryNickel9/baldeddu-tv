package app.tubehaus.ui

import app.tubehaus.engine.Details
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import kotlinx.coroutines.yield
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.IOException

class WatchPageRequestTest {
    @Test fun failedPageCanBeRetriedWithoutOpeningTheStreamAgain() = runBlocking {
        var calls = 0
        val shown = mutableListOf<String>()
        val page = WatchPageRequest(this) { id ->
            if (++calls == 1) throw IOException("offline")
            Details(title = id)
        }
        page.start("one") { shown.add(it.title) }
        yield()
        assertTrue(page.failed)
        assertTrue(shown.isEmpty())
        page.start("one") { shown.add(it.title) }
        assertFalse(page.failed)
        yield()
        assertEquals(listOf("one"), shown)
        assertEquals(2, calls)
    }

    @Test fun closingThePlayerCancelsTheRequestWithoutShowingAnError() = runBlocking {
        val stopped = CompletableDeferred<Unit>()
        val page = WatchPageRequest(this) {
            try { awaitCancellation() } finally { stopped.complete(Unit) }
        }
        page.start("one") { error("closed") }
        yield()
        page.cancel()
        stopped.await()
        assertFalse(page.failed)
    }

    @Test fun reopeningTheSameVideoDiscardsTheOldPage() = runBlocking {
        val finish = CompletableDeferred<Unit>()
        val shown = mutableListOf<String>()
        var count = 0
        val page = WatchPageRequest(this) {
            if (++count == 1) {
                withContext(NonCancellable) { finish.await() }
                Details(title = "stale")
            } else Details(title = "current")
        }
        page.start("one") { shown.add(it.title) }
        yield()
        page.start("one") { shown.add(it.title) }
        finish.complete(Unit)
        yield()
        yield()
        assertEquals(listOf("current"), shown)
        assertFalse(page.failed)
    }

    @Test fun aLateFailureCannotReplaceAnotherVideosDetails() = runBlocking {
        val finish = CompletableDeferred<Unit>()
        val page = WatchPageRequest(this) { id ->
            if (id == "old") {
                withContext(NonCancellable) { finish.await() }
                throw IOException("late")
            }
            Details(title = id)
        }
        var shown = ""
        page.start("old") { error("old page") }
        yield()
        page.start("new") { shown = it.title }
        finish.complete(Unit)
        yield()
        yield()
        assertEquals("new", shown)
        assertFalse(page.failed)
    }
}
