package app.tubehaus.ui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.tubehaus.engine.ArrowOptions
import app.tubehaus.engine.ArrowPolicy
import kotlin.math.roundToInt

internal fun daText(it: String, en: String) = if (L.lang == "it") it else en
internal fun categoryName(key: String) = when (key) {
    "funny" -> daText("Divertente", "Funny")
    "creative" -> daText("Creativo", "Creative")
    "clever" -> daText("Ingegnoso", "Clever")
    "descriptive" -> daText("Descrittivo", "Descriptive")
    else -> daText("Altro", "Other")
}

@Composable
private fun ArrowHint(text: String) {
    Text(text, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp))
}

@Composable
private fun ArrowChoice(label: String, value: String, items: List<Pair<String, String>>, set: (String) -> Unit) =
    Choice(label, items.firstOrNull { it.first == value }?.second ?: items.first().second, items, set)

@Composable
private fun ArrowSlider(label: String, value: Int, min: Int, set: (Int) -> Unit) {
    var pos by remember(value) { mutableStateOf(value.toFloat()) }
    Column(Modifier.padding(horizontal = 16.dp, vertical = 6.dp)) {
        Text("$label · ${pos.roundToInt()}" + if (min == 0) "%" else "")
        Slider(value = pos, onValueChange = { pos = it }, valueRange = min.toFloat()..100f,
            steps = 99 - min, onValueChangeFinished = { set(pos.roundToInt()) })
    }
}

@Composable
private fun ArrowServer(title: String, current: String, default: String, save: (String) -> Unit) {
    var url by remember(current) { mutableStateOf(current) }
    val valid = ArrowPolicy.server(url)
    Column(Modifier.padding(horizontal = 16.dp)) {
        OutlinedTextField(url, { url = it.take(300) }, Modifier.fillMaxWidth().tvField(), singleLine = true,
            isError = valid == null, label = { Text(title) })
        Row {
            TextButton(onClick = { valid?.let(save) }, enabled = valid != null && current != valid) { Text(tr("Save")) }
            TextButton(onClick = { url = default; save(default) }) { Text(daText("Reimposta","Reset")) }
        }
    }
}

@Composable
internal fun ArrowSettings(a: ArrowOptions, tab: String?, set: (ArrowOptions) -> Unit) {
    Column(Modifier.fillMaxWidth()) {
        if (tab == null || tab == "titles") {
            Toggle(daText("Sostituisci titoli", "Replace titles"), "", a.titles) { set(a.copy(titles = it)) }
            Toggle(daText("Usa i titoli della comunità", "Use community titles"), daText("Se disattivato, formatta solo il titolo di YouTube.", "When off, only format YouTube’s title."), a.crowd) { set(a.copy(crowd = it)) }
            ArrowChoice(daText("Formato del titolo", "Title format"), a.format, listOf(
                "none" to daText("Disabilitato", "Disabled"),
                "sentence" to daText("Frase", "Sentence case"),
                "title" to daText("Titolo", "Title case"),
                "words" to daText("Ogni Iniziale Maiuscola", "Capitalize words"),
                "lower" to daText("Minuscolo", "Lowercase"),
                "first" to daText("Prima lettera maiuscola", "First letter uppercase"),
            )) { pick -> set(a.copy(format = pick)) }
            Toggle(daText("Formatta titoli originali", "Format original titles"), "", a.formatOriginal) { set(a.copy(formatOriginal = it)) }
            Toggle(daText("Formatta titoli della comunità", "Format community titles"), "", a.formatCustom) { set(a.copy(formatCustom = it)) }
            Toggle(daText("Rimuovi emoji", "Remove emoji"), "", a.emoji) { set(a.copy(emoji = it)) }
            Toggle(daText("Usa il titolo non tradotto", "Skip translated titles"), daText("Se manca un titolo della comunità, cerca quello dell’autore su YouTube.", "Ask YouTube for the uploaded title if there is no community title."), a.untranslated) { set(a.copy(untranslated = it)) }
            ArrowChoice(daText("Righe massime del titolo", "Maximum title lines"), a.lines.toString(), listOf(
                "1" to daText("1", "1"),
                "2" to daText("2", "2"),
                "3" to daText("3", "3"),
                "4" to daText("4", "4"),
                "5" to daText("5", "5"),
                "6" to daText("6", "6"),
            )) { pick -> set(a.copy(lines = pick.toInt())) }
        }
        if (tab == null || tab == "thumbs") {
            ArrowChoice(daText("Senza miniatura della comunità", "If no thumbnail was submitted"), if (a.fallback == "original") "blank" else a.fallback, listOf(
                "random" to daText("Fotogramma casuale", "Random frame"),
                "blank" to daText("Vuota", "Blank"),
                "start" to daText("YouTube · Inizio", "YouTube · Start"),
                "middle" to daText("YouTube · Metà", "YouTube · Middle"),
                "end" to daText("YouTube · Fine", "YouTube · End"),
            )) { pick -> set(a.copy(fallback = pick)) }
            ArrowHint(daText("La scelta casuale è stabile e usa il tempo suggerito da SponsorBlock, se disponibile.", "Random frames use SponsorBlock’s suggested time when available."))
            Toggle(daText("Avatar del canale per le dirette in programma", "Channel avatar for upcoming streams"), "", a.avatar) { set(a.copy(avatar = it)) }
            Toggle(daText("Ignora le miniature dei test A/B", "Ignore A/B tested thumbnails"), daText("Usa la miniatura standard al posto della variante proposta da YouTube.", "Prefer the standard image to YouTube’s experiment."), a.noAB) { set(a.copy(noAB = it)) }
            Toggle(daText("Nascondi i dettagli durante il caricamento", "Hide details while loading"), "", a.hide) { set(a.copy(hide = it)) }
            ArrowSlider(daText("Saturazione miniature", "Thumbnail saturation"), a.saturation, 0) { set(a.copy(saturation = it)) }
        }
        if (tab == null || tab == "community") {
            Toggle(daText("Modalità Casual", "Casual mode"), daText("Mantieni i titoli originali che la comunità ha apprezzato.", "Keep original titles endorsed by the community."), a.casual) { set(a.copy(casual = it)) }
            if (a.casual) {
                ArrowHint(daText("Voti minimi per categoria", "Minimum votes per category"))
                for (c in ArrowPolicy.categories) ArrowSlider(categoryName(c), a.thresholds[c] ?: 1, 1) {
                    set(a.copy(thresholds = a.thresholds + (c to it)))
                }
            }
            Toggle(daText("Mantieni anche la miniatura in modalità Casual", "Keep thumbnails in casual mode"), "", a.casualThumb) { set(a.copy(casualThumb = it)) }
            Toggle(daText("Formatta i titoli in modalità Casual", "Format casual titles"), "", a.casualFormat) { set(a.copy(casualFormat = it)) }
            Toggle(daText("Memorizza i voti inviati", "Remember submitted votes"), daText("Dai precedenza alle tue scelte su questo dispositivo.", "Prefer your choices on this device."), a.remember) { set(a.copy(remember = it)) }
            Toggle(daText("Memorizza anche i voti in incognito", "Also remember votes in incognito"), "", a.privateVotes) { set(a.copy(privateVotes = it)) }
        }
        if (tab == null || tab == "advanced") {
            Toggle(daText("Mostra prima gli originali", "Show originals first"), daText("Usa il pulsante DeArrow o il menu ⋮ per confrontarli.", "Use the DeArrow button or the ⋮ menu to compare."), a.original) { set(a.copy(original = it)) }
            Toggle(daText("Mostra originali al passaggio del mouse", "Show originals on hover"), "", a.hover) { set(a.copy(hover = it)) }
            Toggle(daText("Mostra sempre il pulsante di confronto", "Always show the comparison button"), "", a.always) { set(a.copy(always = it)) }
            ArrowChoice(daText("Generazione remota delle miniature", "Remote thumbnail generation"), a.service, listOf(
                "all" to daText("Su tutte le pagine", "All pages"),
                "lists" to daText("Tranne le pagine video", "Except watch pages"),
                "off" to daText("Solo locale", "Local only"),
            )) { pick -> set(a.copy(service = pick)) }
            ArrowHint(daText(
                "Se DeArrow non risponde, il server collegato riceve l’ID e cerca un fotogramma a 720p. Se il fotogramma manca, la miniatura resta nascosta. In modalità locale Android estrae il fotogramma solo su reti a consumo illimitato.",
                "If DeArrow is unavailable, the connected server receives the ID and tries to extract a 720p frame. If the frame is unavailable, the thumbnail stays hidden. In local mode Android extracts frames only on unmetered networks."
            ))
            ArrowServer(daText("Server dati", "Data server"), a.dataServer, ArrowOptions().dataServer) { set(a.copy(dataServer = it)) }
            ArrowServer(daText("Server miniature", "Thumbnail server"), a.thumbServer, ArrowOptions().thumbServer) { set(a.copy(thumbServer = it)) }
        }
    }
}
