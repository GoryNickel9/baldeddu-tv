package app.tubehaus.rec

import java.text.Normalizer

/** Generated once for the Android, desktop and server learners by scripts/build_interest_lexicon.py. */
private object VideoWords {
    private val sections = checkNotNull(javaClass.getResourceAsStream("/video-topics.txt"))
        .bufferedReader(Charsets.UTF_8).useLines { lines ->
            lines.filterNot { it.startsWith('#') }.associate { line ->
                line.substringBefore(' ') to line.substringAfter(' ').split(' ').toHashSet()
            }
        }
    val determiners = setOf("a", "an", "the", "my", "our", "your", "their", "his", "her", "to", "not")
    val words = sections.getValue("words")
    val bases = sections.getValue("bases")
    val endings = sections.getValue("endings").groupBy { it.length }
        .mapValues { it.value.toSet() }
}

/** Only standalone automatic video interests. Preserve phrases, proper names and user overrides. */
internal fun genericInterest(word: String): Boolean {
    val term = Normalizer.normalize(word.trim { it in " #.,:;!?…‘’'\"()[]" }.lowercase(), Normalizer.Form.NFC)
    if (' ' in term) {
        // Keep the entire phrase if any word identifies a specific subject.
        return term.split(' ').all { it.isEmpty() || italianStopWord(it) || it in VideoWords.determiners || genericInterest(it) }
    }
    if (term in VideoWords.words) return true
    return VideoWords.endings.any { (n, endings) ->
        term.length > n && term.takeLast(n) in endings && term.dropLast(n) in VideoWords.bases
    }
}
