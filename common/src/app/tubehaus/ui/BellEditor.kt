package app.tubehaus.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.tubehaus.data.channelRules
import app.tubehaus.data.withBell

@Composable
internal fun BellManager(app: AppState) {
    var open by remember { mutableStateOf(false) }
    TextButton(onClick = { open = true }) { Text(tr("Channel notifications")) }
    if (!open) return
    val library by app.store.lib.state.collectAsState()
    val settings by app.store.settings.state.collectAsState()
    val rules = settings.channelRules()
    var selected by remember { mutableStateOf<String?>(null) }
    selected?.let { id ->
        BellEditor(app, id, library.subs[id]?.name ?: id, rules[id] ?: "all", true) { selected = null }
        return
    }
    AlertDialog(
        onDismissRequest = { open = false },
        title = { Text(tr("Channel notifications")) },
        text = {
            LazyColumn(Modifier.heightIn(max = 360.dp)) {
                items(library.subs.entries.sortedBy { it.value.name.lowercase() }, key = { it.key }) { (id, sub) ->
                    val label = when (rules[id]) {
                        "none" -> "None"
                        null, "all" -> "All notifications"
                        else -> "Personalized alerts"
                    }
                    TextButton(onClick = { selected = id }) { Text(sub.name + " · " + tr(label)) }
                }
            }
        },
        confirmButton = { TextButton(onClick = { open = false }) { Text(tr("Close")) } },
    )
}

@Composable
internal fun BellEditor(app: AppState, id: String, name: String, rule: String, choose: Boolean = false, close: () -> Unit) {
    val filters = rule.substringAfter("auto:", "|")
    var include by remember(id) { mutableStateOf(filters.substringBefore('|')) }
    var exclude by remember(id) { mutableStateOf(filters.substringAfter('|')) }
    fun save(value: String) {
        app.store.settings.update { it.withBell(id, value) }
        close()
    }
    fun valid(s: String) = s.length <= 120 && s.none { it == '|' || it < ' ' }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(name, maxLines = 2) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (choose) {
                    TextButton(onClick = { save("all") }) { Text(tr("All notifications")) }
                    TextButton(onClick = { save("none") }) { Text(tr("None")) }
                }
                Text(tr("Personalized alerts"), style = MaterialTheme.typography.titleMedium)
                Text(tr("Leave includes blank for recurring topics in your history. Separate title phrases with commas. Exclusions win."))
                OutlinedTextField(include, { if (valid(it)) include = it }, singleLine = true,
                    label = { Text(tr("Include only")) })
                OutlinedTextField(exclude, { if (valid(it)) exclude = it }, singleLine = true,
                    label = { Text(tr("Exclude")) })
            }
        },
        confirmButton = { TextButton(onClick = { save("auto:"+include.trim()+"|"+exclude.trim()) }) { Text(tr("Save personalized alerts")) } },
        dismissButton = { TextButton(onClick = close) { Text(tr("Cancel")) } },
    )
}
