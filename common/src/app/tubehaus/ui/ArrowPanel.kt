package app.tubehaus.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.tubehaus.engine.*
import coil3.compose.AsyncImage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*
import kotlin.uuid.ExperimentalUuidApi
import kotlin.uuid.Uuid

internal data class ArrowVote(
    val label: String,
    val title: String? = null,
    val seconds: Double? = null,
    val original: Boolean = false,
    val category: String? = null,
    val down: Boolean = false,
) {
    fun payload(v: Video, user: String) = buildJsonObject {
        put("videoID", v.id)
        put("userID", user)
        put("userAgent", "BaldedduTV/$VERSION")
        put("downvote", down)
        if (category != null) {
            require(category in ArrowPolicy.categories)
            putJsonArray("categories") { add(category) }
            put("title", v.title)
        } else {
            put("autoLock", false)
            if (v.lengthSec > 0) put("videoDuration", v.lengthSec)
            if (title != null) putJsonObject("title") {
                put("title", title)
                put("original", original)
            }
            if (seconds != null || title == null && original) putJsonObject("thumbnail") {
                if (seconds != null) {
                    require(seconds.isFinite() && seconds >= 0 && seconds < 1000000)
                    put("timestamp", seconds)
                }
                put("original", original)
            }
        }
    }

    fun rememberChoice(old: JsonObject?, body: JsonObject): JsonObject {
        val next = old.orEmpty().toMutableMap()
        for (field in listOf("title", "thumbnail")) {
            val value = body[field] as? JsonObject ?: continue
            if (!down) next.put(field, JsonObject(value + ("votes" to JsonPrimitive(1))))
            else if (old?.get(field).at("title") == value["title"] && old?.get(field).at("timestamp") == value["timestamp"]) next.remove(field)
        }
        return JsonObject(next)
    }
}

@Composable
private fun Candidate(vote: ArrowVote, existing: Boolean, url: String? = null, choose: (ArrowVote) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        if (url != null) AsyncImage(url, null, Modifier.width(72.dp).aspectRatio(16f / 9f))
        Text(vote.label, Modifier.weight(1f).padding(4.dp), style = MaterialTheme.typography.bodyMedium)
        TextButton(onClick = { choose(vote) }) { Text("+1") }
        if (existing) TextButton(onClick = { choose(vote.copy(down = true)) }) { Text("−1") }
    }
}

@OptIn(ExperimentalUuidApi::class)
@Composable
internal fun ArrowPanel(app: AppState, v: Video) {
    val store = app.store
    val settings by store.settings.state.collectAsState()
    val a = settings.arrow
    val host = a.host()
    val key = "$host/${v.id}"
    val scope = rememberQuietScope()
    var data by remember(key) { mutableStateOf(DeArrow.cached(v.id, host)) }
    var vote by remember(key) { mutableStateOf<ArrowVote?>(null) }
    var title by remember(key) { mutableStateOf("") }
    var time by remember(key) { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    val close = { app.arrowVideo = null }
    LaunchedEffect(key) { data = DeArrow.suggestions(v.id, host) }
    val pending = vote
    if (pending != null) {
        AlertDialog(onDismissRequest = { if (!busy) vote = null },
            title = { Text(daText("Conferma invio", "Confirm submission")) },
            text = { Text((if (pending.down) "− " else "+ ") + pending.label + "\n\n" +
                daText("Invia l’ID del video e il tuo identificativo di voto a ", "Send the video ID and your voter ID to ") + host + "?\n" + error) },
            dismissButton = { TextButton(enabled = !busy, onClick = { vote = null; error = "" }) { Text(tr("Cancel")) } },
            confirmButton = {
                TextButton(enabled = !busy, onClick = {
                    busy = true
                    scope.launch {
                        try {
                            val user = store.arrowIds.value[host] ?: Uuid.random().toString().also { id ->
                                store.arrowIds.update { it + (host to id) }
                            }
                            val body = pending.payload(v, user)
                            Net.post(host + (if (pending.category != null) "/api/casual" else "/api/branding"), body.toString())
                            if (pending.category == null && a.keepVotes(store.incognito.value)) store.arrowVotes.update {
                                it + (key to pending.rememberChoice(it[key], body))
                            }
                            DeArrow.invalidate(v.id, host)
                            app.arrowRevision[v.id] = (app.arrowRevision[v.id] ?: 0) + 1
                            close()
                            app.toast(daText("Voto inviato", "Vote sent"))
                        } catch (e: CancellationException) { throw e }
                        catch (_: Exception) { error = daText("Invio non riuscito.", "Could not submit.") }
                        finally { busy = false }
                    }
                }) { Text(daText("Invia", "Send")) }
            })
        return
    }
    AlertDialog(onDismissRequest = close, title = { Text("DeArrow") },
        confirmButton = { TextButton(onClick = close) { Text(tr("Close")) } },
        text = {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())) {
                Text(v.title, style = MaterialTheme.typography.titleSmall)
                TextButton(onClick = { app.flipArrow(v.id); close() }) {
                    Text(if (a.original xor (app.arrowFlips[v.id] == true)) daText("Mostra DeArrow","Show DeArrow") else daText("Mostra originale","Show original"))
                }
                if (v.channelId.isNotBlank()) {
                    val opts = listOf("" to daText("Predefinito","Default"), "off" to tr("Off"),
                        "titles" to daText("Solo titoli","Titles only"), "thumbs" to daText("Solo miniature","Thumbnails only"))
                    Choice(v.author, opts.find { it.first == a.channels[v.channelId] }?.second ?: opts.first().second, opts) { value ->
                        val changes = if (value.isBlank()) a.channels - v.channelId else a.channels + (v.channelId to value)
                        store.settings.update { it.copy(arrow = a.copy(channels = changes)) }
                    }
                }
                if (a.keepVotes(store.incognito.collectAsState().value) && key in store.arrowVotes.state.collectAsState().value) TextButton(onClick = {
                    store.arrowVotes.update { it - key }
                }) { Text(daText("Dimentica le mie scelte", "Forget my choices")) }
                val titles = data.at("titles").arr.take(20)
                val frames = data.at("thumbnails").arr.take(20)
                if (titles.none { it.at("original").bool }) Candidate(ArrowVote(daText("Titolo originale","Original title"), v.title, original = true), false) { vote = it }
                for (t in titles) {
                    val name = t.at("title").str ?: continue
                    Candidate(ArrowVote("${t.at("votes").int} · $name", name, original = t.at("original").bool), true) { vote = it }
                }
                val original = daText("Miniatura originale","Original thumbnail")
                if (frames.none { it.at("original").bool }) Candidate(ArrowVote(original, original = true), false) { vote = it }
                for (t in frames) {
                    val orig = t.at("original").bool
                    val sec = if (orig) null else t.at("timestamp").str?.toDoubleOrNull()?.takeIf { it.isFinite() && it >= 0 } ?: continue
                    val url = if (sec != null && a.remote(app.current is Screen.Watch || app.playback.video?.id == v.id) && (!settings.hideThumbs || settings.dearrowThumbs))
                        DeArrow.thumbUrl(v.id, sec, ArrowPolicy.server(a.thumbServer) ?: ArrowOptions().thumbServer) else null
                    Candidate(ArrowVote("${t.at("votes").int} · " + (if (orig) original else "$sec s"), seconds = sec, original = orig), true, url) { vote = it }
                }
                OutlinedTextField(title, { title = it.take(110) }, Modifier.tvField(), label = { Text(daText("Proponi un titolo","Suggest a title")) }, singleLine = true)
                val sec = time.replace(',', '.').toDoubleOrNull()
                val valid = time.isBlank() || (sec != null && sec.isFinite() && sec >= 0 && sec < 1000000 && (v.lengthSec <= 0 || sec < v.lengthSec))
                OutlinedTextField(time, { time = it.take(14) }, Modifier.tvField(), isError = !valid, label = { Text(daText("Fotogramma in secondi","Frame in seconds")) }, singleLine = true)
                if (app.playback.video?.id == v.id) TextButton(onClick = { time = (app.player.state.value.positionMs / 1000.0).toString() }) {
                    Text(daText("Istante corrente","Current time"))
                }
                TextButton(enabled = valid && (title.isNotBlank() || sec != null), onClick = {
                    vote = ArrowVote("$title $time", title.trim().ifEmpty { null }, sec)
                }) { Text(daText("Invia proposta","Submit suggestion")) }
                Text("Casual")
                for (c in ArrowPolicy.categories) Candidate(ArrowVote(categoryName(c), category = c), true) { vote = it }
                TextButton(onClick = { app.platform.openExternal("https://wiki.sponsor.ajay.app/w/DeArrow/Guidelines") }) {
                    Text(daText("Linee guida di DeArrow","DeArrow guidelines"))
                }
            }
        })
}
