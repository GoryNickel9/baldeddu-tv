package app.tubehaus.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.PrimaryScrollableTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRowDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.tubehaus.engine.Item
import app.tubehaus.engine.Video
import app.tubehaus.engine.YouTube
import kotlinx.coroutines.launch

/**
 * YouTube's own topic pages, the ones its app opens from the tabs at the top (Music, Live) and from
 * "More": each is a channel of YouTube's whose first tab is one flat list of videos and playlists.
 * What they hold depends on the region (News is empty in some), so an empty page says so.
 */
val TOPICS = linkedMapOf(
    "Music" to "UC-9-kyTW8ZkZNDHQJ6FgpwQ",
    "Live" to "UC4R8DWoMoI7CAwX8_LjQHig",
    "News" to "UCYfdidRxbB8Qhf0Nx7ioOYw",
    "Sports" to "UCEgdi0XIXXZ-qJOFPf4JSKw",
    "Learning" to "UCtFRv9O2AHqOZjjynzrv-xg",
    "Gaming" to "UCOpNcN46UbXVtpKMrmU4Abg",
    "Fashion & beauty" to "UCrpQ4p1Ql_hG8rKXIKM1MOQ",
)

/** the topics that are tabs at the top on a phone; the rest are under "More" */
val TOP_TOPICS = listOf("Live")

/** the screens the phone's top tabs switch between, all under Home in the bottom bar */
fun Screen.underHome(): Boolean = this == Screen.Home || this == Screen.Subs || (this is Screen.Topic && key in TOP_TOPICS)

@Composable
fun TopicScreen(app: AppState, key: String) {
    val id = TOPICS[key] ?: return
    val scope = rememberCoroutineScope { Quiet }
    val pager = rememberPager("topic:$key", { YouTube.channel(id, null as String?).items }, { YouTube.browseMore(it) })
    val noShorts = app.noShorts
    val items: List<Item> = pager.items.filter { !(noShorts && it is Video && it.short) && !(it is Video && it.members) }
    // a topic opened from "More" has a title above it; the top tabs already say which one is open
    val titled = key !in TOP_TOPICS || app.platform.tv
    when {
        items.isEmpty() && pager.error != null -> Problem(pager.error!!) { scope.launch { pager.load() } }
        // grey shapes while the first page comes, as on YouTube
        items.isEmpty() && (pager.loading || !pager.started) -> Skeleton()
        items.isEmpty() && pager.started && !pager.loading -> Column {
            if (titled) SectionTitle(tr(key))
            Empty(tr("YouTube shows nothing here for your region"))
        }
        else -> ItemGrid(
            items, app, loading = pager.loading, onEnd = { pager.loadMore() },
            header = { if (titled) SectionTitle(tr(key)) },
        )
    }
}

@Composable
private fun HomeFilters(app: AppState) {
    val lib by app.store.lib.state.collectAsState()
    val choices = remember(lib.groups) { homeChoices(lib.groups) }
    val state = rememberLazyListState()
    val selected = app.homeChoice
    LaunchedEffect(choices, selected) {
        val index = choices.indexOf(selected)
        if (index >= 0 && state.layoutInfo.visibleItemsInfo.none { it.index == index }) state.scrollToItem(index)
    }
    LazyRow(Modifier.fillMaxWidth(), state = state, horizontalArrangement = Arrangement.spacedBy(8.dp),
        contentPadding = PaddingValues(horizontal = if (LocalCompact.current) 12.dp else 16.dp, vertical = 6.dp)) {
        items(choices, key = { if (it.group == null) "mode:${it.mode}" else "group:${it.group}" }) { choice ->
            Chip(selected == choice, onClick = { HomeCtl.show(app, choice) }, label = choice.label())
        }
    }
}

@Composable
private fun TopicMenu(app: AppState, includeTop: Boolean, close: () -> Unit, create: () -> Unit) {
    for (topic in TOPICS.keys) if ((includeTop || topic !in TOP_TOPICS) &&
        (topic != "Music" || app.showMusic)) DropdownMenuItem(
        text = { Text(tr(topic)) }, onClick = { close(); app.go(Screen.Topic(topic)) },
        modifier = Modifier.padding(end = 24.dp),
    )
    for (feed in app.store.settings.value.feeds) DropdownMenuItem(
        text = { Text(feed.name) }, leadingIcon = { Icon(Sym.Feed.outline, null) },
        onClick = { close(); app.go(Screen.Feed(feed.name)) },
    )
    DropdownMenuItem(text = { Text(tr("New custom feed")) }, leadingIcon = { Icon(Sym.Add.outline, null) },
        onClick = { close(); create() })
}

/** Keep topics, feeds, region and profile reachable without mixing them into Home filters. */
@Composable
internal fun HomeActions(app: AppState) {
    var open by remember { mutableStateOf(false) }
    var create by remember { mutableStateOf(false) }
    if (create) FeedDialog(app, null) { create = false }
    Box {
        IconButton(onClick = { open = true }) { Icon(Sym.Tune.outline, daText("Azioni Home", "Home actions")) }
        DropdownMenu(open, onDismissRequest = { open = false }) {
            DropdownMenuItem(text = { Text(tr("Refresh")) }, leadingIcon = { Icon(Sym.Replay.outline, null) },
                onClick = { open = false; HomeCtl.fresh() })
            Row(Modifier.padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (app.platform.name != "android") RegionPicker(app) { open = false; HomeCtl.changed() }
                ProfilePicker(app) { open = false; HomeCtl.changed() }
            }
            HorizontalDivider()
            TopicMenu(app, includeTop = true, close = { open = false }, create = { create = true })
        }
    }
}

/** Home has subscription filters. Other topic pages keep their navigation tabs. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TopTabs(app: AppState, rail: Boolean = false) {
    val root = app.stack.firstOrNull() ?: Screen.Home
    val discover = !app.store.settings.value.homeOff
    if (root == Screen.Home && discover && !app.store.settings.value.kids) {
        HomeFilters(app)
        return
    }
    val screens = buildList<Pair<Screen, String>> {
        // beside the side menu, Home and Subscriptions are in the menu already: not twice (#225)
        if (!rail) add(Screen.Home to tr("Home"))
        if (!LocalCompact.current && !rail) add(Screen.Subs to tr("Subscriptions"))
        if (discover) for (k in TOP_TOPICS) add(Screen.Topic(k) to tr(k))
    }
    var more by remember { mutableStateOf(false) }
    var newFeed by remember { mutableStateOf(false) }
    if (newFeed) FeedDialog(app, null) { newFeed = false }
    val open = screens.indexOfFirst { it.first == root }.let { if (rail && it < 0) -1 else it.coerceAtLeast(0) }
    if (screens.isEmpty() && !discover) return
    // pills in a row that scrolls sideways, the open one filled (the web 1.0's tabs)
    androidx.compose.foundation.layout.Row(
        Modifier.fillMaxWidth().horizontalScroll(androidx.compose.foundation.rememberScrollState())
            .padding(horizontal = if (LocalCompact.current) 12.dp else 16.dp, vertical = 6.dp),
        horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp),
        verticalAlignment = androidx.compose.ui.Alignment.CenterVertically,
    ) {
        screens.forEachIndexed { i, (s, label) -> TopTab(i == open, label) { app.go(s) } }
        if (discover) Box {
            TopTab(false, tr("More")) { more = true }
            DropdownMenu(more, onDismissRequest = { more = false }) {
                TopicMenu(app, includeTop = false, close = { more = false }, create = { newFeed = true })
            }
        }
    }
}

/** one of the top tabs: a pill, the open one filled with the text colour */
@Composable
private fun TopTab(selected: Boolean, label: String, onClick: () -> Unit) {
    Chip(selected, onClick = onClick, label = label, icon = null)
}
