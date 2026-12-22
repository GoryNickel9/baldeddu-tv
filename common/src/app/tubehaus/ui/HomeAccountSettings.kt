package app.tubehaus.ui

import app.tubehaus.data.ServerSync

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import app.tubehaus.data.RecSync
import app.tubehaus.data.Settings
import app.tubehaus.engine.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*
import kotlin.math.roundToInt

internal val homeSources = listOf("interests", "subscriptions", "related", "discovery", "explore")

internal fun validMix(shares: Map<String, Int>) = shares.keys == homeSources.toSet() &&
    shares.values.all { it in 0..100 && it % 5 == 0 } && shares.values.sum() == 100

internal fun mixRequest(enabled: Boolean, shares: Map<String, Int>) = buildJsonObject {
    require(!enabled || validMix(shares))
    put("mixEnabled", enabled)
    if (enabled) putJsonObject("homeMix") { for ((key, n) in shares) put(key, n) }
}

@Composable
private fun Share(label: String, n: Int, enabled: Boolean, update: (Int) -> Unit) {
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp)) {
        Text("$label · $n%")
        Slider(n.toFloat(), { update((it / 5).roundToInt() * 5) }, enabled = enabled, steps = 19, valueRange = 0f..100f)
    }
}

@Composable
private fun PersonalizationHeader(title: String, icon: Symbol, summary: String, open: Boolean? = null, select: () -> Unit) {
    ListItem(
        modifier = Modifier.clickable(onClick = select),
        colors = ListItemDefaults.colors(containerColor = Color.Transparent),
        headlineContent = { Text(title, style = MaterialTheme.typography.titleSmall) },
        supportingContent = { Text(summary, style = MaterialTheme.typography.bodySmall) },
        leadingContent = { Icon(icon.outline, null, tint = accent) },
        trailingContent = {
            val arrow = when (open) {
                true -> Sym.KeyboardArrowUp
                false -> Sym.KeyboardArrowDown
                null -> Sym.ChevronRight
            }
            Icon(arrow.outline, null)
        },
    )
}

@Composable
private fun PersonalizationGroup(title: String, icon: Symbol, summary: String, content: @Composable () -> Unit) {
    var open by rememberSaveable { mutableStateOf(false) }
    PersonalizationHeader(title, icon, summary, open) { open = !open }
    if (open) Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp)) { content() }
}

@Composable
private fun ResetHiddenItems(app: AppState) {
    val taste by app.store.taste.state.collectAsState()
    val videos = taste.hiddenVideos.size
    val channels = taste.hiddenChannels.size
    var confirm by remember { mutableStateOf(false) }
    var choose by remember { mutableStateOf(false) }
    val resetVideos = daText("Ripristina «Non mi interessa» ($videos)", "Reset “Not interested” ($videos)")
    val showChannels = daText("Ripristina canali nascosti ($channels)", "Restore hidden channels ($channels)")
    val settings by app.store.settings.state.collectAsState()
    val synced = settings.hiddenSentTo.isNotEmpty() && settings.hiddenSentTo == ServerSync.normalize(settings.server)
    SItem(resetVideos, if (synced) daText("Su tutti i dispositivi dello stesso account.", "On all devices using this account.")
        else daText("Solo su questo dispositivo.", "On this device only.")) {
        if (videos > 0) confirm = true
    }
    SItem(showChannels, daText("Scegli quali canali mostrare di nuovo.", "Choose which channels to show again.")) {
        if (channels > 0) choose = true
    }
    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text(resetVideos) },
        text = { Text(daText("I video potranno riapparire nei suggerimenti. I punteggi degli interessi resteranno invariati.",
            "These videos may appear again in recommendations. Interest scores will stay the same.")) },
        confirmButton = { TextButton(onClick = {
            app.store.restoreHiddenVideos()
            app.rec.clearCache()
            clearHome()
            confirm = false
        }) { Text(daText("Ripristina", "Reset")) } },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text(tr("Cancel")) } },
    )
    if (choose) AlertDialog(
        onDismissRequest = { choose = false },
        title = { Text(showChannels) },
        text = {
            LazyColumn(Modifier.heightIn(max = 360.dp)) {
                if (channels == 0) item { Text(tr("Nothing yet")) }
                items(taste.hiddenChannels, key = { it }) { id ->
                    HiddenChannel(app, id, taste.names[id] ?: id)
                }
            }
        },
        confirmButton = { TextButton(onClick = { choose = false }) { Text(tr("Done")) } },
    )
}

@Composable
private fun InterestsAndResets(app: AppState) {
    PersonalizationHeader(daText("I miei interessi", "My interests"), Sym.Favorite, tr("See and change what your recommendations are based on")) {
        app.go(Screen.Learned)
    }
    PersonalizationGroup(daText("Ripristina preferenze", "Reset preferences"), Sym.Replay,
        daText("Video e canali nascosti su questo dispositivo", "Videos and channels hidden on this device")) {
        ResetHiddenItems(app)
    }
}

/** Server preferences stay attached to the signed-in account. Never persist a second copy in Settings. */
@Composable
internal fun HomeAccountSettings(app: AppState, s: Settings) {
    if (!RecSync.on(s) || !s.recLearn || s.kids) {
        Column { InterestsAndResets(app) }
        return
    }
    key(s.server, s.recAccount, s.profile) {
        var model by remember { mutableStateOf<JsonObject?>(null) }
        var busy by remember { mutableStateOf(false) }
        var failed by remember { mutableStateOf(false) }
        var confirmOff by remember { mutableStateOf(false) }
        var seed by remember { mutableStateOf(false) }
        val scope = rememberQuietScope()
        fun exchange(body: JsonObject? = null) {
            if (busy) return
            val (base, headers) = app.sync.endpoint() ?: run { failed = true; return }
            busy = true
            failed = false
            scope.launch {
                try {
                    if (body != null) {
                        Net.post("$base/api/p/yt/rec", body.toString(), headers)
                        clearHome()
                        app.rec.clearCache()
                        app.sync.syncNow()
                        app.toast(daText("Preferenze della Home salvate", "Home preferences saved"))
                    }
                    val result = parse(Net.get("$base/api/p/yt/rec", headers)).obj
                    if (result == null || result["learn"] == null) failed = true else model = result
                } catch (e: CancellationException) { throw e }
                catch (_: Exception) { failed = true }
                finally { busy = false }
            }
        }
        LaunchedEffect(Unit) { exchange() }
        Column {
            if (failed) SItem(daText("Impossibile aggiornare le preferenze", "Could not update preferences"), tr("Retry")) { exchange() }
            else if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            val data = model
            val active = data?.get("separateProfiles").bool
            if (data != null && !active) SItem(
                daText("Composizione della Home e lingue", "Home mix and languages"),
                daText("Attiva i profili separati in Gestione dati per personalizzare queste opzioni.",
                    "Enable separate profiles in Data management to customize these options."))
            val mix = data?.get("homeMix").obj
            if (data != null && active && mix != null) {
                val labels = listOf(daText("Interessi", "Interests"), tr("Subscriptions"), daText("Correlati", "Related"),
                    daText("Canali affini", "Similar channels"), daText("Esplorazione casuale", "Random picks"))
                var enabled by remember(data["mixEnabled"]) { mutableStateOf(data["mixEnabled"].bool) }
                var shares by remember(mix) { mutableStateOf(homeSources.associateWith { mix[it].int ?: 0 }) }
                PersonalizationGroup(daText("Composizione della Home", "Home mix"), Sym.Home,
                    daText("Scegli il peso di ciascuna fonte", "Set the share of each source")) {
                    Toggle(daText("Personalizza le percentuali", "Customize percentages"),
                        daText("Ogni 5% vale un video su 20.", "5% is one video in 20."), enabled, !busy) { enabled = it }
                    if (enabled) {
                        homeSources.forEachIndexed { index, id ->
                            Share(labels[index], shares.getValue(id), !busy) { shares = shares + (id to it) }
                        }
                        Text(daText("Totale ", "Total ") + shares.values.sum() + "% / 100%", Modifier.padding(horizontal = 16.dp))
                    }
                    Button(onClick = { exchange(mixRequest(enabled, shares)) }, enabled = !busy && (!enabled || validMix(shares))) {
                        Text(daText("Salva composizione", "Save mix"))
                    }
                }
            }
            val language = data.at("personal.settings").obj
            if (active && language != null) {
                var cfg by remember(language) { mutableStateOf(language.toMap()) }
                PersonalizationGroup(daText("Lingua e suggerimenti", "Language and recommendations"), Sym.Language,
                    daText("Lingua dei video e doppiaggi", "Video language and dubbing")) {
                    Share(daText("Italiano nella Home", "Italian on Home"), cfg["long"].int ?: 0, !busy) { cfg = cfg + ("long" to JsonPrimitive(it)) }
                    Share(daText("Italiano negli Shorts", "Italian in Shorts"), cfg["short"].int ?: 0, !busy) { cfg = cfg + ("short" to JsonPrimitive(it)) }
                    for ((id, title) in listOf("dub" to daText("Includi doppiaggi italiani","Include Italian dubs"),
                        "unknown" to daText("Includi lingua sconosciuta","Include unknown languages"))) {
                        Toggle(title, "", cfg[id].bool, !busy) { cfg = cfg + (id to JsonPrimitive(it)) }
                    }
                    Button(onClick = {
                        exchange(buildJsonObject { putJsonObject("personal") { put("action", "settings"); put("settings", JsonObject(cfg)) } })
                    }, enabled = !busy && cfg != language) { Text(daText("Salva lingue", "Save languages")) }
                }
            }
            InterestsAndResets(app)
            if (data != null) PersonalizationGroup(daText("Gestione dati", "Data management"), Sym.Person,
                daText("Profili separati per video e Shorts", "Separate profiles for videos and Shorts")) {
                if (!active) Toggle(daText("Usa la cronologia già salvata", "Use existing history"),
                    daText("Solo alla prima attivazione dei profili.", "Only when enabling profiles."), seed, !busy) { seed = it }
                Toggle(daText("Profili separati per video e Shorts", "Separate profiles for videos and Shorts"),
                    daText("Si applica all’account sul server.", "Applies to this server account."), active, !busy) {
                    if (!it) confirmOff = true
                    else exchange(buildJsonObject { put("separateProfiles", true); put("useHistory", seed) })
                }
                if (confirmOff) AlertDialog(onDismissRequest = { confirmOff = false },
                    title = { Text(daText("Disattivare i profili?", "Disable profiles?")) },
                    text = { Text(daText("Eliminerai i profili separati, le quote e le relative statistiche su tutti i dispositivi.", "This removes separate profiles, their mix and statistics on every device.")) },
                    confirmButton = { TextButton(onClick = {
                        confirmOff = false
                        exchange(buildJsonObject { put("separateProfiles", false) })
                    }) { Text(daText("Disattiva", "Disable")) } },
                    dismissButton = { TextButton(onClick = { confirmOff = false }) { Text(tr("Cancel")) } })
            }
        }
    }
}
