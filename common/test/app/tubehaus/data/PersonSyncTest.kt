package app.tubehaus.data

import app.tubehaus.engine.Net
import app.tubehaus.engine.ServerVideo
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

/** a sync on its way when another person takes over: its answer is the first one's, and never goes into the other's library */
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

    /** the first person (who follows "mine") uses the app; [theirs] is the second one's */
    private fun device(theirs: (Store) -> Unit = {}, test: suspend Device.() -> Unit) = runBlocking {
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
            Device(store, second, withContext(main) { ServerSync(store, scope) }, srv, scope, main).test()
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
}
