package app.tubehaus.ui

import androidx.compose.runtime.*
import app.tubehaus.engine.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.serialization.json.*

private val translations = Sys.concurrentMap<String, String>()
private val titleRequests = Semaphore(2)

internal fun needsTitleTranslation(title: String, language: String): Boolean {
    val script = when (language.substringBefore('-')) {
        "ru", "uk" -> '\u0400'..'\u052F'
        "ar" -> '\u0600'..'\u06FF'
        "ko" -> '\uAC00'..'\uD7AF'
        "ja", "zh" -> '\u3040'..'\u9FFF'
        "hi" -> '\u0900'..'\u097F'
        "bn" -> '\u0980'..'\u09FF'
        else -> null
    }
    val letters = title.filter { it.isLetter() }
    if (letters.length < 2) return false
    return if (script != null) letters.count { it in script } < letters.length * 0.3
        else letters.count { it.code > 0x024F && it.code !in 0x1E00..0x1EFF } >= 2
}

@Composable
internal fun translatedTitle(app: AppState, title: String): String {
    val s by app.store.settings.state.collectAsState()
    if (!s.translateTitles || s.server.isBlank() || s.kids || app.store.incognito.collectAsState().value) return title
    val target = L.lang
    if (!remember(title, target) { needsTitleTranslation(title, target) }) return title
    val key = s.server + "|" + target + "|" + title
    var value by remember(key) { mutableStateOf(translations[key]) }
    LaunchedEffect(key) {
        if (value != null) return@LaunchedEffect
        delay(300)
        titleRequests.withPermit {
            val (base, headers) = app.sync.endpoint() ?: return@withPermit
            if (app.store.incognito.value || !app.store.settings.value.translateTitles || s.server != app.store.settings.value.server) return@withPermit
            val body = buildJsonObject { put("tl", target); putJsonArray("q") { add(title) } }
            try {
                val translated = translations[key] ?: parse(Net.post("$base/api/p/yt/tr", body.toString(), headers)).at("t.0").str
                if (!translated.isNullOrBlank()) {
                    if (translations.size >= 500) translations.clear()
                    translations[key] = translated
                    value = translated
                }
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { /* Keep the original when the server is offline. */ }
        }
    }
    return value ?: title
}
