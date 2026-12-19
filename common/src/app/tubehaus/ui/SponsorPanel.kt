package app.tubehaus.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import app.tubehaus.engine.HttpError
import app.tubehaus.engine.Net
import app.tubehaus.engine.SponsorBlock
import app.tubehaus.engine.Video
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlin.math.roundToLong

/** A draft belongs to this playback only. Closing the dialog lets the user find the other boundary. */
internal class SponsorEditor {
    var open by mutableStateOf(false)
    var start by mutableStateOf("")
    var end by mutableStateOf("")
    var category by mutableStateOf("sponsor")
    private var previewEnd: Long? = null

    fun show() {
        previewEnd = null
        open = true
    }

    fun review(player: VideoPlayer, report: SponsorBlock.Report) {
        open = false
        previewEnd = (report.end * 1000).roundToLong()
        player.seekTo((report.start * 1000).roundToLong())
        player.play()
    }

    // Do not skip existing segments while the user is checking the selection.
    fun preview(player: VideoPlayer, state: PlayerState): Boolean {
        val until = previewEnd ?: return false
        if (state.ended || !state.buffering && state.positionMs >= until) {
            show()
            player.pause()
        }
        return true
    }
}

@Composable
private fun Boundary(label: String, value: String, change: (String) -> Unit, now: () -> Long) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(value, change, Modifier.weight(1f).tvField(), singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal), label = { Text(label) })
        TextButton(onClick = { change((now() / 1000.0).toString()) }) { Text(daText("Qui", "Now")) }
    }
}

@Composable
internal fun SponsorPanel(
    app: AppState,
    video: Video,
    player: VideoPlayer = app.player,
    submit: suspend (SponsorBlock.Report) -> Unit = {
        val body = it.body(app.store.sponsorIdentity(), VERSION)
        Net.post("https://sponsor.ajay.app/api/skipSegments", body.toString())
    },
) {
    val pb = app.playback
    val edit = pb.sponsorEditor
    val scope = rememberQuietScope()
    val duration by produceState(0L, video.id) {
        player.state.collect { value = if (it.videoId == video.id) it.durationMs else 0L }
    }
    var menu by remember(edit) { mutableStateOf(false) }
    var pending by remember(edit) { mutableStateOf<SponsorBlock.Report?>(null) }
    var busy by remember(edit) { mutableStateOf(false) }
    var error by remember(edit) { mutableStateOf("") }
    val category = tr(SponsorBlock.cat(edit.category)!!.label)
    val report = remember(edit.start, edit.end, edit.category, duration) {
        val a = edit.start.trim().replace(',', '.').toDoubleOrNull() ?: return@remember null
        val b = edit.end.trim().replace(',', '.').toDoubleOrNull() ?: return@remember null
        try { SponsorBlock.Report(video.id, edit.category, a, b, duration / 1000.0) }
        catch (_: IllegalArgumentException) { null }
    }
    val ready = pending
    fun close() {
        if (busy) return
        if (ready != null) pending = null else edit.open = false
    }
    AlertDialog(onDismissRequest = ::close,
        title = { Text(if (ready == null) "SponsorBlock" else daText("Conferma invio", "Confirm submission")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(video.title, maxLines = 2)
                if (ready == null) {
                    Box {
                        OutlinedButton(onClick = { menu = true }) { Text("$category ▾") }
                        DropdownMenu(menu, { menu = false }) {
                            SponsorBlock.CATS.forEach { cat ->
                                DropdownMenuItem(text = { Text(tr(cat.label)) }, onClick = { edit.category = cat.key; menu = false })
                            }
                        }
                    }
                    Boundary(daText("Inizio (s)", "Start (s)"), edit.start, { edit.start = it }) { player.state.value.positionMs }
                    Boundary(daText("Fine (s)", "End (s)"), edit.end, { edit.end = it }) { player.state.value.positionMs }
                    if (duration <= 0) Text(daText("Durata non disponibile", "Duration unavailable"))
                    else if (report == null) Text(daText("Indica inizio e fine in ordine, entro ", "Enter start before end, within ") + duration / 1000.0 + " s")
                    TextButton(enabled = report != null, onClick = { report?.let { edit.review(player, it) } }) {
                        Text(daText("Anteprima", "Preview"))
                    }
                    TextButton(onClick = { app.platform.openExternal("https://wiki.sponsor.ajay.app/w/Guidelines") }) {
                        Text(daText("Linee guida di SponsorBlock", "SponsorBlock guidelines"))
                    }
                } else {
                    Text("$category · ${ready.start} – ${ready.end} s")
                    Text(daText("Il segmento sarà pubblico. SponsorBlock riceverà l’ID del video, la durata, il segmento e il tuo ID casuale locale.",
                        "This segment will be public. SponsorBlock will receive the video ID, duration, segment and your local random ID."))
                }
                if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
            }
        },
        dismissButton = { TextButton(enabled = !busy, onClick = ::close) { Text(tr("Cancel")) } },
        confirmButton = {
            TextButton(enabled = !busy && report != null, onClick = {
                if (busy) return@TextButton
                error = ""
                if (ready == null) {
                    pending = report
                    return@TextButton
                }
                val state = player.state.value
                if (app.store.incognito.value || !app.store.settings.value.sponsor || video.live || pb.stream?.live == true ||
                    state.videoId != ready.video || pb.video?.id != ready.video || ready != report ||
                    ready.end > state.durationMs / 1000.0) {
                    pending = null
                    error = daText("Controlla il video e la durata.", "Check the video and duration.")
                    return@TextButton
                }
                busy = true
                scope.launch {
                    try {
                        submit(ready)
                        edit.open = false
                        edit.start = ""
                        edit.end = ""
                        app.toast(daText("Segmento inviato a SponsorBlock", "Segment sent to SponsorBlock"))
                    } catch (e: CancellationException) { throw e }
                    catch (e: Exception) {
                        error = when ((e as? HttpError)?.code) {
                            409 -> daText("Segmento già presente.", "Segment already exists.")
                            429 -> daText("Troppi invii. Riprova più tardi.", "Rate limit reached. Try later.")
                            400, 403 -> daText("SponsorBlock ha rifiutato il segmento. Controlla le linee guida.", "Segment rejected. Check the guidelines.")
                            else -> daText("Invio non confermato. Controlla la connessione.", "Submission unconfirmed. Check your connection.")
                        }
                        pending = null
                    } finally { busy = false }
                }
            }) { Text(if (ready == null) daText("Continua", "Continue") else daText("Invia", "Send")) }
        })
}
