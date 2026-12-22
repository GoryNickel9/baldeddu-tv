package app.tubehaus.data

import app.tubehaus.engine.Net
import app.tubehaus.engine.ServerVideo
import app.tubehaus.rec.Profiles
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import okio.Path.Companion.toOkioPath
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.coroutines.CoroutineContext

/**
 * A sync on its way when another person takes over: its answer is the first one's, and never goes into the other's library.
 * And what of a sync is done on the app's one thread.
 */
class PersonSyncTest {
    @get:Rule val tmp = TemporaryFolder()

    /** answers "GET /path" with [routes] (404 otherwise), the one called [hold] only after [go] */
    private class Server : AutoCloseable {
        private val socket = ServerSocket(0, 20, InetAddress.getByName("127.0.0.1"))
        val url = "http://127.0.0.1:${socket.localPort}"
        val routes = ConcurrentHashMap<String, Pair<Int, String>>()
        val asked = CopyOnWriteArrayList<String>()
        @Volatile var hold = ""
        val held = CountDownLatch(1)
        val go = CountDownLatch(1)

        init {
            Thread { runCatching { while (true) { val s = socket.accept(); Thread { runCatching { s.use {
                val inp = s.getInputStream().bufferedReader(Charsets.ISO_8859_1)
                val key = inp.readLine().substringBeforeLast(' ').substringBefore('?')
                var len = 0
                while (true) { val l = inp.readLine(); if (l.isNullOrEmpty()) break; if (l.startsWith("content-length:", true)) len = l.substringAfter(':').trim().toInt() }
                repeat(len) { inp.read() }
                asked += key
                if (key == hold) { held.countDown(); go.await(10, TimeUnit.SECONDS) }
                val (code, text) = routes[key] ?: (404 to "{}")
                s.getOutputStream().apply { write("HTTP/1.1 $code X\r\nContent-Length: ${text.length}\r\nConnection: close\r\n\r\n$text".toByteArray()); flush() }
            } } }.apply { isDaemon = true; start() } } } }.apply { isDaemon = true; start() }
        }
        override fun close() { go.countDown(); socket.close() }
    }

    private class Device(val store: Store, val second: String, val sync: ServerSync, val srv: Server, val scope: CoroutineScope,
                         val thread: CoroutineDispatcher) {
        suspend fun <T> main(f: suspend () -> T) = withTimeout(15_000) { withContext(thread) { f() } }
        /** [work] for the first person; the second takes over while the server has yet to answer [key] */
        suspend fun switchedDuring(key: String, work: suspend () -> Unit) {
            srv.hold = key
            val running = scope.launch { work() }
            assertTrue("$key wasn't asked: ${srv.asked}", withContext(Dispatchers.IO) { srv.held.await(10, TimeUnit.SECONDS) })
            main { sync.personLeaves(); store.switchPerson(second); sync.personChanged() }
            srv.go.countDown()
            withTimeout(10_000) { running.join() }
        }
    }

    private val export = "GET /api/p/yt/export"

    /** runs what it is given on other threads, the [n]th of it (the first: reading the export, the second: merging it) only after [go] */
    private class Gate(private val n: Int = 1) : CoroutineDispatcher() {
        private val count = AtomicInteger(0)
        val parked = CountDownLatch(1)
        val go = CountDownLatch(1)
        override fun dispatch(context: CoroutineContext, block: Runnable) = Dispatchers.Default.dispatch(context, Runnable {
            if (count.incrementAndGet() == n) { parked.countDown(); go.await(10, TimeUnit.SECONDS) }
            block.run()
        })
    }

    /** the first person (who follows "mine") uses the app; [theirs] is the second one's */
    private fun device(theirs: (Store) -> Unit = {}, work: CoroutineDispatcher = Dispatchers.Default, test: suspend Device.() -> Unit) = runBlocking {
        val main = Executors.newSingleThreadExecutor().asCoroutineDispatcher()   // the app's one thread for all this
        val scope = CoroutineScope(SupervisorJob() + main)
        val srv = Server()
        try {
            val store = Store(tmp.newFolder().toOkioPath())
            store.lib.update { it.copy(subs = mapOf("mine" to Sub("Mine"))) }
            val second = store.addPerson("Second")
            store.switchPerson(second)
            theirs(store)
            store.switchPerson("")
            srv.routes[export] = 200 to """{"subs":{"server":{"name":"Server"}}}"""
            srv.routes["GET /api/p/health"] = 200 to """{"ok":true}"""
            srv.routes["GET /api/p/auth/me"] = 200 to """{"accounts":true,"user":"first"}"""
            srv.routes["POST /api/p/yt/import"] = 200 to "{}"
            Device(store, second, withContext(main) { ServerSync(store, scope, work) }, srv, scope, main).test()
        } finally {
            scope.cancel(); main.close(); srv.close()
            ServerVideo.set("", "", "", ""); Net.setCustomCerts(emptyList(), "")
        }
    }

    @Test fun anAnswerThatComesTooLateIsDropped() = device({ s -> s.lib.update { it.copy(subs = mapOf("theirs" to Sub("Theirs"))) } }) {
        store.settings.update { it.copy(server = srv.url) }
        switchedDuring(export) { sync.sync() }
        assertEquals(setOf("theirs"), store.lib.value.subs.keys)
        assertEquals(null, sync.problem.value)
        // whoever is next can sync again
        store.settings.update { it.copy(server = srv.url) }
        main { sync.sync() }
        assertEquals(setOf("server"), store.lib.value.subs.keys)
    }

    @Test fun norDoesAnErrorThatComesTooLateCount() = device {
        store.settings.update { it.copy(server = srv.url) }
        srv.routes[export] = 401 to "{}"
        switchedDuring(export) { sync.sync() }
        assertEquals(null, sync.problem.value)
    }

    /** the library goes up (the server has nothing yet) and that fails: the first account's recommendations stay out */
    @Test fun aFailedUploadDoesNotGoOnForTheNextPerson() = device({ s -> s.settings.update { it.copy(server = "https://theirs.example", recHome = true, recMerged = true) } }) {
        store.settings.update { it.copy(server = srv.url) }
        srv.routes[export] = 200 to """{"subs":{},"shorts":{"home":false,"learn":true}}"""
        srv.routes["POST /api/p/yt/import"] = 500 to "{}"
        switchedDuring("POST /api/p/yt/import") { sync.sync() }
        assertTrue(store.settings.value.recHome)
    }

    @Test fun signingInEndsWithThePerson() = device {
        switchedDuring("GET /api/p/auth/me") { sync.connect(srv.url, "first", "secret") }
        assertEquals("", store.settings.value.server)
        assertEquals("", store.settings.value.serverUser)
    }

    /** a server that doesn't answer the last person doesn't hold up the next one */
    @Test fun theNextPersonDoesNotWait() = device {
        store.settings.update { it.copy(server = srv.url) }
        srv.hold = export
        val running = scope.launch { sync.sync() }
        assertTrue(withContext(Dispatchers.IO) { srv.held.await(10, TimeUnit.SECONDS) })
        Server().use { theirs ->
            theirs.routes[export] = srv.routes[export]!!
            main { sync.personLeaves(); store.switchPerson(second); sync.personChanged() }
            store.settings.update { it.copy(server = theirs.url) }
            withTimeout(5_000) { main { sync.sync() } }
            assertEquals(setOf("server"), store.lib.value.subs.keys)
        }
        srv.go.countDown()
        withTimeout(10_000) { running.join() }
    }

    /** a library with years of history takes seconds to read on a weak TV (#626): the app's thread goes on meanwhile */
    @Test fun theExportIsReadAwayFromTheAppsThread() = Gate().let { gate -> device(work = gate) {
        store.settings.update { it.copy(server = srv.url) }
        val running = scope.launch { sync.sync() }
        assertTrue("nothing was read on another thread", withContext(Dispatchers.IO) { gate.parked.await(10, TimeUnit.SECONDS) })
        // the app's thread answers, and nothing of the export is in the library yet
        assertEquals(setOf("mine"), withTimeout(5_000) { main { store.lib.value.subs.keys } })
        gate.go.countDown()
        withTimeout(10_000) { running.join() }
        assertEquals(setOf("server"), store.lib.value.subs.keys)
        assertEquals("", sync.problem.value)
    } }

    /** someone else took over while it was being read: it doesn't go into their library */
    @Test fun anExportReadForTheLastPersonIsDropped() = Gate().let { gate ->
        device({ s -> s.lib.update { it.copy(subs = mapOf("theirs" to Sub("Theirs"))) } }, gate) {
            store.settings.update { it.copy(server = srv.url) }
            val running = scope.launch { sync.sync() }
            assertTrue(withContext(Dispatchers.IO) { gate.parked.await(10, TimeUnit.SECONDS) })
            main { sync.personLeaves(); store.switchPerson(second); sync.personChanged() }
            gate.go.countDown()
            withTimeout(10_000) { running.join() }
            assertEquals(setOf("theirs"), store.lib.value.subs.keys)
            assertEquals(null, sync.problem.value)
        }
    }

    /** a list that came back as it is here stays the very one here: only what changed is told apart on the app's thread */
    @Test fun whatDidNotChangeStaysAsItIs() = device {
        store.settings.update { it.copy(server = srv.url) }
        srv.routes[export] = 200 to """{"subs":{"server":{"name":"Server"}},"hist":[{"id":"aaaaaaaaaaa"}]}"""
        main { sync.sync() }
        val subs = store.lib.value.subs
        srv.routes[export] = 200 to """{"subs":{"server":{"name":"Server"}},"hist":[{"id":"bbbbbbbbbbb"},{"id":"aaaaaaaaaaa"}]}"""
        main { sync.sync() }
        assertEquals(listOf("bbbbbbbbbbb", "aaaaaaaaaaa"), store.lib.value.hist.map { it.id })
        assertSame(subs, store.lib.value.subs)
        assertEquals(setOf("server"), store.lib.value.subs.keys)
    }

    /** [meanwhile] on the app's thread while the server's library is being merged with this one's */
    private fun duringTheMerge(answer: String, before: (Store) -> Unit = {}, meanwhile: (Store) -> Unit, test: Device.() -> Unit) =
        Gate(2).let { gate -> device(work = gate) {
            store.settings.update { it.copy(server = srv.url) }
            srv.routes[export] = 200 to answer
            main { before(store) }
            val running = scope.launch { sync.sync() }
            assertTrue("nothing was merged on another thread", withContext(Dispatchers.IO) { gate.parked.await(10, TimeUnit.SECONDS) })
            main { meanwhile(store) }
            gate.go.countDown()
            withTimeout(10_000) { running.join() }
            assertEquals("", sync.problem.value)
            test()
        } }

    /** another profile than the main one keeps its own history: the server's (the main profile's) doesn't go into it */
    @Test fun aProfileTakenMeanwhileKeepsItsHistory() =
        duringTheMerge("""{"hist":[{"id":"aaaaaaaaaaa"}]}""", meanwhile = { Profiles.switch(it, "Kids") }) {
            assertEquals("Kids", store.settings.value.profile)
            assertEquals(emptyList<String>(), store.lib.value.hist.map { it.id })
        }

    /** the same with one put away before profiles had their own history: the library isn't touched by the switch */
    @Test fun anOlderProfileTakenMeanwhileKeepsItsHistory() =
        duringTheMerge("""{"hist":[{"id":"aaaaaaaaaaa"}]}""", { s -> s.profiles.update { it + ("Kids" to Taste()) } },
            { Profiles.switch(it, "Kids") }) {
            assertEquals("Kids", store.settings.value.profile)
            assertEquals(emptyList<String>(), store.lib.value.hist.map { it.id })
        }

    /** a subscription's picture filled in meanwhile (at start, for those without): it is kept, with the server's history */
    @Test fun aChangeMadeMeanwhileIsKept() =
        duringTheMerge("""{"hist":[{"id":"aaaaaaaaaaa"}]}""", meanwhile = { it.updateSub("mine", "", "pic") }) {
            assertEquals(mapOf("mine" to Sub("Mine", "pic")), store.lib.value.subs)
            assertEquals(listOf("aaaaaaaaaaa"), store.lib.value.hist.map { it.id })
        }

    @Test fun deletionsFromTheServerAreNotUploadedAgain() = device {
        store.settings.update { it.copy(server = srv.url) }
        val items = listOf(Meta("aaaaaaaaaaa"))
        store.lib.update { it.copy(
            wl = items, likes = items, dislikes = listOf("bbbbbbbbbbb"),
            playlists = mapOf("old" to PlaylistData("Old", items)),
        ) }
        main { sync.sync() }
        val lib = store.lib.value
        assertTrue(lib.wl.isEmpty() && lib.likes.isEmpty() && lib.dislikes.isEmpty() && lib.playlists.isEmpty())
        assertTrue("POST /api/p/yt/import" !in srv.asked)
    }

    private fun Device.pulls() = srv.asked.count { it == export }
    /** until what was started before has ended (the lock takes them in turn) */
    private suspend fun Device.settled() = main { sync.sync(pull = false) }

    /** at a cold start the activity and the window both ask: the server's library is read once (#626) */
    @Test fun openingTheAppPullsOnce() = device {
        store.settings.update { it.copy(server = srv.url) }
        main { sync.refreshSoon(); sync.refreshSoon() }
        settled()
        assertEquals(1, pulls())
        // just ended
        main { sync.refreshSoon() }
        settled()
        assertEquals(1, pulls())
        // "Sync now" always does
        main { sync.syncNow() }
        settled()
        assertEquals(2, pulls())
        assertEquals(setOf("server"), store.lib.value.subs.keys)
    }
}
