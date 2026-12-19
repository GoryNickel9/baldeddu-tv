package app.tubehaus.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.tubehaus.data.RecSync
import app.tubehaus.engine.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*

internal class AccountTopics {
    var data by mutableStateOf<JsonObject?>(null)
    var busy by mutableStateOf(false)
    var failed by mutableStateOf(false)
    val active get() = data?.at("taxonomy").bool
    fun rows(kind: String) = data?.at("choices.$kind").arr

    suspend fun refresh(app: AppState, change: JsonObject? = null) {
        if (busy) return
        val endpoint = app.sync.endpoint() ?: return
        val (base, headers) = endpoint
        busy = true
        failed = false
        try {
            val url = "$base/api/p/yt/rec"
            if (change != null) {
                Net.post(url, change.toString(), headers)
                app.rec.clearCache()
                clearHome()
            }
            val response = parse(Net.get(url, headers)).obj ?: error("Missing profile")
            if (endpoint == app.sync.endpoint()) data = response["personal"].obj
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            failed = true
        } finally {
            busy = false
        }
    }
}

@Composable
internal fun accountTopics(app: AppState): AccountTopics {
    val s by app.store.settings.state.collectAsState()
    val on = RecSync.on(s) && s.recLearn && !s.kids && !app.store.incognito.value
    val state = remember(s.server, s.recAccount, s.serverUser, s.profile, on) { AccountTopics() }
    LaunchedEffect(state) { if (on) state.refresh(app) }
    return state
}

@Composable
internal fun TopicEditor(app: AppState, state: AccountTopics) {
    var kind by remember { mutableStateOf("long") }
    var query by remember { mutableStateOf("") }
    var page by remember { mutableStateOf(0) }
    val scope = rememberQuietScope()
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
        Row {
            for ((id, label) in listOf("long" to "Home", "short" to "Shorts")) {
                FilterChip(selected = kind == id, onClick = { kind = id; page = 0 }, label = { Text(label) })
                Spacer(Modifier.width(8.dp))
            }
        }
        Text(daText("DeepSeek classifica i video. Il punteggio dipende dalle tue visioni.",
            "DeepSeek classifies videos. Your viewing determines the score."))
        OutlinedTextField(value = query, onValueChange = { query = it; page = 0 },
            modifier = Modifier.fillMaxWidth().tvField(), singleLine = true,
            label = { Text(daText("Cerca categoria o sottocategoria", "Find category or subcategory")) })
        if (state.failed) TextButton(onClick = { scope.launch { state.refresh(app) } }) { Text(tr("Retry")) }
        val rows = state.rows(kind).filter {
            it.at("word").str.orEmpty().contains(query, true) || it.at("category").str.orEmpty().contains(query, true)
        }
        for (row in rows.drop(page * 6).take(6)) {
            val name = row.at("word").str ?: continue
            val parent = row.at("category").str
            val paused = row.at("paused").bool
            HorizontalDivider()
            if (parent != null) Text(parent, style = MaterialTheme.typography.labelSmall)
            Text(name, style = MaterialTheme.typography.titleMedium)
            Text(if (paused) daText("In pausa", "Paused") else
                (row.at("score").str ?: "0") + " · " + (row.at("support").int ?: 0) + " video")
            Row {
                val actions = if (paused) listOf("resume" to daText("Riprendi", "Resume"))
                    else listOf("less" to "−", "more" to "+", "pause" to daText("Pausa", "Pause"))
                for ((op, label) in actions) TextButton(enabled = !state.busy, onClick = {
                    val body = buildJsonObject { putJsonObject("personal") {
                        put("action", op); put("word", name); put("kind", kind)
                    } }
                    scope.launch { state.refresh(app, body) }
                }) { Text(label) }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            TextButton(enabled = page > 0, onClick = { page-- }) { Text(daText("Indietro", "Back")) }
            TextButton(enabled = (page + 1) * 6 < rows.size, onClick = { page++ }) { Text(daText("Avanti", "Next")) }
        }
    }
}
