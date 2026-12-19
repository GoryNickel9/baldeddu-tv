package app.tubehaus.ui

import app.tubehaus.data.PlaylistData
import app.tubehaus.engine.Video

/**
 * Keep the played prefix and the current stream. Only genuinely new members join a filtered
 * or shuffled selection. Watch later inserts at the top, so new videos must explicitly be
 * put in the upcoming queue instead of being mistaken for videos already played.
 */
internal fun updateSavedQueue(
    old: PlaylistData,
    list: PlaylistData,
    round: List<Video>,
    queue: List<Video>,
    current: String?,
    manual: Boolean,
): Pair<List<Video>, List<Video>> {
    val previous = old.items.mapTo(linkedSetOf()) { it.id }
    val items = list.items.distinctBy { it.id }
    val retained = items.mapTo(linkedSetOf()) { it.id }
    val added = items.filterNot { it.id in previous }.map { it.video() }
    val remaining = queue.filter { it.id in retained }
    val reordered = !manual && previous.filter { it in retained } != retained.filter { it in previous }
    val upcoming = if (reordered) {
        val byId = remaining.associateBy { it.id }
        retained.mapNotNull { byId[it] }
    } else remaining
    val next = upcoming + added.filterNot { it.id == current }
    val queued = next.mapTo(hashSetOf()) { it.id }
    val played = round.filter { it.id in retained && it.id !in queued && it.id != current }
    val playing = (round + added).firstOrNull { it.id == current && it.id in retained }
    return (played + listOfNotNull(playing) + next) to next
}
