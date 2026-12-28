package app.tubehaus.ui

import app.tubehaus.engine.Video
import kotlinx.coroutines.CancellationException

/** Per-screen, transient exposure history. Never use it to mark a video watched. */
internal class HomeRotation {
    private val page = 20
    private val target = 16
    private var recent = emptyList<String>()
    private var reserve = 1

    suspend fun load(
        previous: List<Video>,
        count: Int,
        more: Boolean,
        fetch: suspend (Int) -> List<Video>,
    ): List<Video> {
        val last = previous.asSequence().filterNot { it.short }.take(page).map { it.id }.toSet()
        val seen = (last + recent).take(5 * page).toSet()
        val pool = fetch(0).distinctBy { it.id }.toMutableList()
        val ids = pool.mapTo(hashSetOf()) { it.id }
        if (pool.size < page || (!more && pool.count { !it.short && it.id !in seen } < target)) {
            val extra = try {
                fetch(reserve)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                emptyList()
            }
            reserve = reserve % 4 + 1
            pool.addAll(extra.filter { ids.add(it.id) })
        }
        if (more) return pool.take(count)
        recent = seen.toList()
        val videos = pool.filterNot { it.short }
        val repeats = videos.filter { it.id in last }
        val split = if (repeats.firstOrNull()?.id == last.firstOrNull()) (repeats.size + 1) / 2 else 0
        val front = (videos.filter { it.id !in seen } +
            videos.filter { it.id in seen && it.id !in last } +
            repeats.drop(split) + repeats.take(split)).take(page)
        val selected = front.mapTo(hashSetOf()) { it.id }
        val order = (front + videos.filterNot { it.id in selected }).iterator()
        return pool.take(count).map { if (it.short) it else order.next() }
    }
}
