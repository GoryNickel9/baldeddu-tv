package app.tubehaus.data

import app.tubehaus.engine.Video

fun Settings.channelRules() = bellMuted.associateWith { "none" } + bellRules

fun Settings.withBell(id: String, rule: String) =
    copy(bellRules = channelRules() + (id to rule), bellMuted = emptyList())

// Keep this deterministic filter in sync with web/y/bells.js.
private val word = Regex("""[\p{L}\p{N}]{4,}""")
private val commonWords = "della delle degli nella nelle dalla come cosa sono questo questa anche video live with from that this".split(' ').toSet()
private fun words(title: String) = word.findAll(title.lowercase()).map { it.value }.toSet() - commonWords
private fun terms(s: String) = s.lowercase().split(',').map { it.trim() }.filter { it.isNotEmpty() }

class BellFilter(settings: Settings, history: List<Meta>) {
    private val rules = settings.channelRules()
    private val interests by lazy {
        history.take(100).distinctBy { it.id }.flatMap { words(it.title) }.groupingBy { it }.eachCount()
    }

    fun accepts(video: Video): Boolean {
        val rule = rules[video.channelId] ?: return true
        if (!rule.startsWith("auto:")) return rule == "all"
        val title = video.title.lowercase()
        val include = terms(rule.removePrefix("auto:").substringBefore('|'))
        if (terms(rule.substringAfter('|', "")).any { it in title }) return false
        return if (include.isNotEmpty()) include.any { it in title }
        else words(title).any { (interests[it] ?: 0) >= 2 }
    }
}
