package app.tubehaus.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.TextButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.semantics.disabled
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.tubehaus.data.Settings
import app.tubehaus.engine.Sys
import app.tubehaus.engine.Net
import app.tubehaus.engine.obj
import app.tubehaus.engine.parse
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*
import kotlin.math.roundToInt
import kotlin.math.roundToLong

/** Account totals come from devices reporting events. No viewing events are sent by this screen. */
internal fun homeMetricRows(stats: JsonObject): List<Pair<String, String>> {
    fun count(key: String) = (stats[key] as? JsonPrimitive)?.longOrNull?.coerceAtLeast(0) ?: 0L
    fun ratio(key: String, total: String, factor: Int = 100): String {
        val n = count(total)
        if (n == 0L) return "—"
        return "${(count(key).toDouble() * factor / n).roundToInt()}%"
    }
    return listOf(
        daText("Video mostrati in Home", "Home impressions") to count("shown").toString(),
        daText("Aperti dalla Home", "Opened from Home") to ratio("opened", "shown"),
        daText("Già proposti", "Repeated suggestions") to ratio("repeat", "shown"),
        daText("Probabile italiano in Home", "Likely Italian on Home") to ratio("italian", "shown"),
        daText("Canali distinti in Home", "Distinct Home channels") to count("channels").toString(),
        daText("Video lunghi · quota media vista", "Long videos · mean watched") to ratio("longPercent", "longViews", 1),
        daText("Video lunghi visti almeno all’80%", "Long videos watched at least 80%") to ratio("longComplete", "longViews"),
        daText("Shorts visti almeno all’80%", "Shorts watched at least 80%") to ratio("shortComplete", "shortViews"),
        daText("Shorts saltati", "Shorts skipped") to ratio("swipes", "shortViews"),
        daText("Shorts ripetuti almeno due volte", "Shorts looped at least twice") to count("loops").toString(),
    )
}

internal object StatsConsent {
    private val cache = Sys.concurrentMap<Triple<String, String, String>, Boolean>()
    fun account(s: Settings) = s.recAccount?.takeIf {
        it.isNotBlank() && s.server.isNotBlank() && !s.kids && s.profile.isEmpty() &&
            (s.serverToken.isNotBlank() || s.serverUser.isNotBlank())
    }?.let { Triple(s.server, s.serverUser, it) }

    fun allowed(s: Settings): Boolean = account(s)?.let { cache[it] != false } ?: false
    fun update(s: Settings, enabled: Boolean) {
        account(s)?.let { cache[it] = enabled }
    }
}

private fun JsonObject.flag(key: String) = (get(key) as? JsonPrimitive)?.booleanOrNull
private fun JsonObject.string(key: String) = (get(key) as? JsonPrimitive)?.contentOrNull
private fun JsonObject.count(key: String) = (get(key) as? JsonPrimitive)?.longOrNull?.coerceAtLeast(0) ?: 0L
private fun duration(seconds: Long): String = when {
    seconds < 60 -> "${seconds}s"
    else -> minutesText(seconds / 60)
}
internal fun statPercentage(amount: Long, denominator: Long) =
    if (denominator <= 0) "—" else "${(amount * 100.0 / denominator).roundToInt()}%"

private fun periods() = listOf(
    "today" to tr("Today"), "7d" to daText("7 giorni", "7 days"),
    "30d" to daText("30 giorni", "30 days"), "12m" to daText("12 mesi", "12 months"),
    "all" to daText("Tutto", "All time"),
)

internal fun statsDevices(data: JsonObject?, local: String): List<Pair<String, String>> {
    val devices = linkedMapOf("" to daText("Tutti i dispositivi", "All devices"),
        local to daText("Questo dispositivo", "This device"))
    for (entry in data?.get("devices") as? JsonArray ?: emptyList()) {
        val row = entry.obj ?: continue
        val id = row.string("id")?.takeIf(statsDevicePattern::matches) ?: continue
        if (id in devices && id != local) continue
        val name = row.string("name")?.trim()?.takeIf { it.isNotBlank() }?.take(48) ?: daText("Dispositivo", "Device")
        val here = if (id == local) " · " + daText("Questo dispositivo", "This device") else ""
        devices[id] = "$name$here"
    }
    return devices.toList()
}

internal fun statsQuery(period: String, device: String): String {
    require(periods().any { it.first == period })
    require(device.isEmpty() || statsDevicePattern.matches(device))
    return "?period=$period" + if (device.isEmpty()) "" else "&device=$device"
}

/** Check the account before the request and again before publishing any returned data. */
private suspend fun requestStats(app: AppState, s: Settings, period: String?, enabled: Boolean? = null, device: String = "", alias: String? = null): JsonObject {
    val owner = checkNotNull(StatsConsent.account(s))
    val endpoint = checkNotNull(app.sync.endpoint())
    fun sameAccount() = !app.store.incognito.value && StatsConsent.account(app.store.settings.value) == owner &&
        app.sync.endpoint() == endpoint
    require(sameAccount())
    val (base, headers) = endpoint
    val url = "$base/api/p/yt/stats"
    val result = when {
        alias != null -> Net.post(url, deviceAliasRequest(owner.third, device, alias).toString(), headers)
        enabled != null -> Net.post(url, buildJsonObject { put("account", owner.third); put("enabled", enabled) }.toString(), headers)
        else -> Net.get(if (period == null) "$url?control=1" else url + statsQuery(period, device), headers)
    }
    val data = checkNotNull(parse(result).obj)
    check(sameAccount() && data.string("account") == owner.third)
    val active = checkNotNull(data.flag("enabled"))
    if (alias != null) check(data.flag("ok") == true)
    else if (enabled != null) check(active == enabled)
    else if (period != null) check(data.string("period") == period && data.string("device").orEmpty() == device && data["totals"].obj != null)
    StatsConsent.update(s, active)
    return data
}

@Composable
internal fun ReminderOption(app: AppState, s: Settings, title: String, daily: Boolean = false,
                            content: @Composable () -> Unit) {
    val owner = StatsConsent.account(s)
    val privateTab by app.store.incognito.collectAsState()
    val reason = when {
        owner == null || !app.sync.connected -> daText("Accedi con il profilo principale per usare i promemoria.",
            "Sign in with the main profile to use reminders.")
        privateTab -> daText("Esci dalla modalità in incognito per usare i promemoria.",
            "Leave incognito mode to use reminders.")
        daily && s.historyOff -> daText("Riattiva la cronologia per contare il tempo di visione.",
            "Resume watch history to count watch time.")
        daily -> {
            var message by remember(owner) { mutableStateOf<String?>(daText("Verifica delle statistiche…", "Checking statistics…")) }
            LaunchedEffect(owner, s.serverToken, s.serverPass, s.serverHeaders) {
                message = try {
                    val control = requestStats(app, s, null)
                    when {
                        control.flag("enabled") != true -> daText("Attiva le statistiche dell’account in I tuoi dati.",
                            "Enable account statistics in Your data.")
                        control["todaySeconds"] == null -> daText("Aggiorna il server per usare il totale giornaliero.",
                            "Update the server to use daily totals.")
                        else -> null
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    daText("Impossibile verificare il tempo di visione dell’account.",
                        "Could not check the account’s watch time.")
                }
            }
            message
        }
        else -> null
    }
    if (reason == null) key(owner) { content() }
    else Box(Modifier.alpha(0.7f).semantics { disabled() }) { SItem(title, reason) }
}

@Composable
private fun StatsSession(app: AppState, s: Settings, content: @Composable () -> Unit) {
    val owner = StatsConsent.account(s)
    val privateTab by app.store.incognito.collectAsState()
    when {
        privateTab -> Note(daText("Statistiche non disponibili in incognito.", "Statistics are unavailable in incognito."))
        owner == null || !app.sync.connected -> Note(daText("Accedi con il profilo principale per vedere le statistiche dell’account.",
            "Sign in with the main profile to view account statistics."))
        else -> key(owner) { content() }
    }
}

@Composable
internal fun StatsPrivacy(app: AppState, s: Settings) = StatsSession(app, s) {
    var enabled by remember { mutableStateOf<Boolean?>(null) }
    var requested by remember { mutableStateOf<Boolean?>(null) }
    var pending by remember { mutableStateOf(true) }
    var failed by remember { mutableStateOf(false) }
    LaunchedEffect(pending) {
        if (!pending) return@LaunchedEffect
        failed = false
        try {
            enabled = requestStats(app, s, null, requested).flag("enabled")
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            failed = true
        } finally {
            requested = null
            pending = false
        }
    }
    Column {
        Toggle(daText("Raccogli statistiche dell’account", "Collect account statistics"),
            daText("Vale su tutti i dispositivi. Le sessioni in incognito sono escluse.",
                "Applies across devices. Incognito sessions are excluded."),
            enabled ?: false, enabled = !pending && enabled != null) { requested = it; pending = true }
        if (failed) SItem(daText("Impossibile verificare la preferenza", "Could not verify preference"), tr("Retry")) {
            pending = true
        }
    }
}

internal fun deviceAliasRequest(account: String, device: String, name: String): JsonObject {
    require(statsDevicePattern.matches(device) && name.length <= 48)
    return buildJsonObject {
        put("account", account)
        put("device", device)
        put("alias", name.trim())
    }
}

@Composable
internal fun DeviceAliasEditor(name: String, save: suspend (String) -> Unit) {
    val title = daText("Rinomina dispositivo", "Rename device")
    var editing by remember { mutableStateOf(false) }
    TextButton(onClick = { editing = true }) { Text(title) }
    if (!editing) return
    var value by remember { mutableStateOf(name) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf(false) }
    val scope = rememberQuietScope()
    AlertDialog(
        onDismissRequest = { if (!busy) editing = false },
        title = { Text(title) },
        text = {
            OutlinedTextField(value, { if (it.length <= 48) value = it }, Modifier.tvField(), enabled = !busy, singleLine = true,
                label = { Text(daText("Nome nelle statistiche", "Name in statistics")) },
                isError = error,
                supportingText = {
                    Text(if (error) daText("Nome non salvato. Riprova.", "Could not save name. Try again.")
                    else daText("Lascia vuoto per ripristinare il nome automatico.", "Leave blank to restore the automatic name."))
                })
        },
        confirmButton = {
            TextButton(enabled = !busy, onClick = {
                busy = true
                scope.launch {
                    try {
                        save(value.trim())
                        editing = false
                    } catch (e: CancellationException) {
                        throw e
                    } catch (_: Exception) {
                        error = true
                    } finally {
                        busy = false
                    }
                }
            }) { Text(tr("Save")) }
        },
        dismissButton = { TextButton(enabled = !busy, onClick = { editing = false }) { Text(tr("Cancel")) } },
    )
}

@Composable
internal fun HomeStatistics(app: AppState, s: Settings) = StatsSession(app, s) {
    var tab by rememberSaveable { mutableStateOf("overview") }
    var period by rememberSaveable { mutableStateOf("7d") }
    var retry by remember { mutableIntStateOf(0) }
    val local = remember { app.store.statsDevice(s.server, checkNotNull(s.recAccount)) }
    var device by remember { mutableStateOf("") }
    var devices by remember { mutableStateOf(statsDevices(null, local)) }
    var result by remember(period, device, retry) { mutableStateOf<JsonObject?>(null) }
    var failed by remember(period, device, retry) { mutableStateOf(false) }
    LaunchedEffect(period, device, retry) {
        try {
            val report = requestStats(app, s, period, device = device)
            devices = statsDevices(report, local)
            result = report
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            failed = true
        }
    }
    Column(Modifier.fillMaxWidth()) {
        SettingsTabs(tab, listOf("overview" to daText("Panoramica", "Overview"), "habits" to daText("Abitudini", "Habits"),
            "channels" to tr("Channels"), "algorithm" to daText("Algoritmo", "Algorithm"),
            "features" to daText("Funzionalità", "Features"))) { tab = it }
        Choice(daText("Periodo", "Period"), periods().first { it.first == period }.second, periods()) { period = it }
        Choice(daText("Dispositivo", "Device"), devices.firstOrNull { it.first == device }?.second
            ?: daText("Dispositivo", "Device") + " · " + device.take(4), devices) { device = it }
        val model = result
        when {
            failed -> SItem(daText("Statistiche non disponibili", "Statistics unavailable"), tr("Retry")) { retry++ }
            model == null -> Note(daText("Caricamento…", "Loading…"))
            else -> {
                if (model.flag("enabled") != true) Note(daText(
                    "Raccolta disattivata. Restano visibili i dati precedenti. Per riattivarla, vai in I tuoi dati → Privacy.",
                    "Collection is off. Previous activity remains visible. To resume, go to Your data → Privacy.",
                ))
                val selected = (model["devices"] as? JsonArray).orEmpty().firstOrNull {
                    device.isNotEmpty() && it.obj?.string("id") == device
                }?.obj
                if (selected != null) key(device) {
                    DeviceAliasEditor(selected.string("name").orEmpty()) { name ->
                        requestStats(app, s, null, device = device, alias = name)
                        retry++
                    }
                }
                StatsReport(model, tab)
            }
        }
    }
}

@Composable
private fun Metric(label: String, value: String) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 7.dp)) {
        Text(label, Modifier.weight(1f).padding(end = 12.dp), style = MaterialTheme.typography.bodyMedium)
        Text(value, style = MaterialTheme.typography.titleSmall)
    }
}

private fun JsonObject.statValues(key: String, size: Int): List<Double> {
    val values = get(key) as? JsonArray
    return List(size) { ((values?.getOrNull(it) as? JsonPrimitive)?.longOrNull ?: 0L).coerceAtLeast(0L).toDouble() }
}

internal fun dailyTimeBlocks(data: JsonObject): List<Double> {
    val days = data.count("days").coerceAtLeast(1)
    return data.statValues("hours", 24).chunked(4).map { it.sum() / days }
}

internal fun weekdayTimes(data: JsonObject): List<Double?> {
    val totals = data.statValues("weekdays", 7)
    // Older servers only supply totals. Use the server's calendar, not the device clock.
    if (data["weekdayCounts"] !is JsonArray) return totals
    return totals.zip(data.statValues("weekdayCounts", 7)) { total, count ->
        if (count > 0) total / count else null
    }
}

internal fun chartDuration(value: Double?): String {
    val seconds = value?.roundToLong() ?: return "—"
    val minutes = seconds / 60 % 60
    return when {
        seconds >= 3600 -> "${seconds / 3600} h $minutes min"
        minutes > 0 -> "$minutes min ${seconds % 60} s"
        else -> "$seconds s"
    }
}

@Composable
private fun TimeBars(label: String, labels: List<String>, values: List<Double?>) {
    Group(label)
    val max = (values.filterNotNull().maxOrNull() ?: 0.0).coerceAtLeast(1.0)
    values.forEachIndexed { i, seconds ->
        Metric(labels[i], chartDuration(seconds))
        Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp).height(5.dp).background(MaterialTheme.colorScheme.surfaceVariant)) {
            Box(Modifier.fillMaxWidth(((seconds ?: 0.0) / max).toFloat()).fillMaxHeight().background(accent))
        }
    }
}

private fun recommendationLabel(key: String) = when (key) {
    "all" -> daText("Tutti", "All")
    "group" -> daText("Gruppi", "Groups")
    "recent" -> daText("Caricati di recente", "Recently uploaded")
    "new" -> daText("Nuovi per te", "New to you")
    "discover" -> daText("Scopri", "Discover")
    "subscriptions" -> tr("Subscriptions")
    "interests" -> daText("Interessi", "Interests")
    "related" -> daText("Correlati", "Related")
    "discovery" -> daText("Canali affini", "Similar channels")
    "explore" -> daText("Esplorazione", "Exploration")
    "trending" -> daText("Tendenze", "Trending")
    "continue" -> daText("Riprendi", "Resume")
    "unknown" -> daText("Sconosciuta", "Unknown")
    else -> key.replaceFirstChar { it.uppercase() }
}

@Composable
private fun RecommendationReport(records: JsonArray) {
    Group(daText("Consigli in Home · misurazione uniforme", "Home recommendations · unified measurement"))
    val rows = remember(records) { records.mapNotNull { it.obj }.filter { it.count("shown") > 0 }.sortedByDescending { it.count("shown") } }
    if (rows.isEmpty()) {
        Note(daText("Nessuna apparizione valida per questa selezione.", "No qualifying impressions for this selection."))
        return
    }
    Note(daText("Almeno metà scheda visibile per un secondo. Una sola apparizione per account, video e scheda in 20 minuti.",
        "At least half the card visible for one second. One impression per account, video and tab per 20 minutes."))
    val choices = listOf("" to daText("Tutte le combinazioni", "All combinations")) + rows.mapIndexed { i, record ->
        i.toString() to listOf("surface", "source", "platform", "format", "algorithm").joinToString(" · ") {
            recommendationLabel(record.string(it).orEmpty())
        }
    }
    var selected by remember(records) { mutableStateOf("") }
    Choice(daText("Scheda e fonte", "Tab and source"), choices.first { it.first == selected }.second, choices) { selected = it }
    val subset = selected.toIntOrNull()?.let { listOf(rows[it]) } ?: rows
    fun sum(key: String) = subset.sumOf { it.count(key) }
    val shown = sum("shown")
    fun share(n: Long) = "$n · ${statPercentage(n, shown)}"
    Metric(daText("Apparizioni valide", "Qualifying impressions"), shown.toString())
    Metric(daText("Ripetizioni entro 48 ore", "Repeats within 48 hours"), share(sum("repeat")))
    Metric(daText("Aperture", "Opens"), share(sum("opened")))
    Metric(daText("Tempo di visione attribuito", "Attributed watch time"), duration(sum("seconds")))
    Metric(daText("Posizione media", "Mean position"), ((sum("positionSum") * 10.0 / shown).roundToInt() / 10.0).toString())
    Metric(daText("Fonte sconosciuta", "Unknown source"), share(subset.filter { it.string("source") == "unknown" }.sumOf { it.count("shown") }))
}

@Composable
private fun StatsReport(data: JsonObject, tab: String) {
    val t = data["totals"].obj ?: return
    fun pct(part: String, total: String) = statPercentage(t.count(part), t.count(total))
    val seconds = t.count("seconds")
    when (tab) {
        "overview" -> {
            Metric(tr("Watch time"), duration(seconds))
            val days = data.count("days")
            if (days > 0) Metric(tr("A day on average"), duration(seconds / days))
            Metric(daText("Riproduzioni avviate", "Playback starts"), t.count("views").toString())
            Metric(daText("Visti almeno all’80%", "Watched at least 80%"), pct("finished", "views"))
            Metric(daText("Sessioni", "Sessions"), t.count("sessions").toString())
            Metric(tr("Videos"), duration(t.count("video")))
            Metric("Shorts", duration(t.count("shorts")))
            data["previous"].obj?.let { Metric(daText("Tempo nel periodo precedente", "Previous period watch time"), duration(it.count("seconds"))) }
        }
        "habits" -> {
            Note(daText("Fuso orario di Roma. Dopo 30 minuti di pausa inizia una nuova sessione.",
                "Rome time. A 30-minute break starts a new session."))
            TimeBars(daText("Media giornaliera per fascia oraria", "Daily average by time of day"),
                listOf("00–04", "04–08", "08–12", "12–16", "16–20", "20–24"), dailyTimeBlocks(data))
            val weekdayTitle = if (data["weekdayCounts"] is JsonArray)
                daText("Media per giorno della settimana", "Average by day of the week")
            else daText("Totale per giorno della settimana", "Total by day of the week")
            TimeBars(weekdayTitle, listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun").map { tr(it) },
                weekdayTimes(data))
        }
        "channels" -> {
            Metric(daText("Canali distinti", "Distinct channels"), t.count("channels").toString())
            Metric(daText("Nuovi canali", "New channels"), t.count("newChannels").toString())
            Metric(tr("Subscriptions"), duration(t.count("subscribedSeconds")))
            Metric(daText("Altri canali", "Other channels"), duration(t.count("otherSeconds")))
            Group(daText("Più guardati · solo video", "Most watched · videos only"))
            val top = (data["channels"] as? JsonArray).orEmpty()
            if (top.isEmpty()) Note(daText("Nessuna visione video distinta per canale nel periodo.", "No video-only channel data for this period."))
            for (record in top.take(25)) {
                val channel = record.obj ?: continue
                val name = channel.string("name")?.takeIf { it.isNotBlank() } ?: channel.string("id") ?: continue
                Metric(name.take(120), duration(channel.count("seconds")))
            }
        }
        "algorithm" -> {
            (data["recommendations"] as? JsonArray)?.let {
                RecommendationReport(it)
                Group(daText("Totali incluse le versioni precedenti", "Totals including earlier versions"))
            }
            Metric(daText("Video mostrati", "Impressions"), t.count("shown").toString())
            Metric(daText("Aperti", "Opened"), pct("opened", "shown"))
            Metric(daText("Riproposti", "Repeated"), pct("repeat", "shown"))
            Metric(daText("Ignorati", "Ignored"), pct("ignored", "shown"))
            Metric(daText("Shorts saltati prima del 20%", "Shorts skipped before 20%"), pct("skipped", "shortViews"))
            Group(daText("Origine dei suggerimenti", "Suggestion sources"))
            Metric(tr("Subscriptions"), t.count("subscriptions").toString())
            Metric(daText("Correlati", "Related"), t.count("related").toString())
            Metric(daText("Interessi", "Interests"), t.count("interests").toString())
            Metric(daText("Scoperta", "Discovery"), t.count("discovery").toString())
            Metric(daText("Esplora", "Explore"), t.count("explore").toString())
            if (data.string("device").isNullOrEmpty()) data["recent"].obj?.let { recent ->
                Group(daText("Home · ultime 48 ore", "Home · last 48 hours"))
                for ((label, value) in homeMetricRows(recent)) Metric(label, value)
            }
        }
        "features" -> {
            Metric(daText("Tempo risparmiato con SponsorBlock", "Time saved with SponsorBlock"), duration(t.count("sponsor")))
            Metric(daText("Titoli DeArrow", "DeArrow titles"), t.count("titles").toString())
            Metric(daText("Miniature richieste", "Thumbnail requests"), t.count("attempts").toString())
            Metric(daText("Miniature DeArrow mostrate", "DeArrow thumbnails shown"), t.count("images").toString())
            Metric(daText("Miniature riuscite", "Successful thumbnails"), pct("images", "attempts"))
        }
    }
}
