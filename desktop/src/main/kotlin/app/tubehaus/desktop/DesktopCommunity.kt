package app.tubehaus.desktop

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import app.tubehaus.ui.AppState
import app.tubehaus.ui.Community
import app.tubehaus.ui.L
import app.tubehaus.ui.Sym
import app.tubehaus.ui.tr
import kotlinx.coroutines.delay

/** Only the desktop build includes the link, timer and localized invitation. */
internal object DesktopCommunity : Community {
    override val url = "https://discord.gg/GX88xUZMgm"

    @Composable
    override fun Invitation(app: AppState) {
        if (app.extra || app.platform.tv) return
        var visible by remember(app) { mutableStateOf(false) }
        LaunchedEffect(app) {
            val settings = app.store.settings.value
            if (settings.discordAsked || settings.kids) return@LaunchedEffect
            delay(60_000)
            val lib = app.store.lib.value
            val now = app.store.settings.value
            if (now.discordAsked || now.kids || (lib.hist.size < 10 && lib.subs.size < 10)) return@LaunchedEffect
            if (app.update != null || app.whatsNew != null || app.reminder != null) return@LaunchedEffect
            visible = true
        }
        if (!visible) return
        val done = { visible = false; app.store.settings.update { it.copy(discordAsked = true) } }
        val first = remember { FocusRequester() }
        LaunchedEffect(Unit) { repeat(5) { delay(120); if (runCatching { first.requestFocus() }.isSuccess) return@LaunchedEffect } }
        val (title, body) = invitationText[L.lang] ?: invitationText.getValue("en")
        AlertDialog(
            onDismissRequest = done,
            icon = { Icon(Sym.Comment.outline, null) },
            title = { Text(title) },
            text = { Text(body) },
            confirmButton = { TextButton(onClick = { done(); app.platform.openExternal(url) }) { Text(tr("Join")) } },
            dismissButton = { TextButton(onClick = done, modifier = Modifier.focusRequester(first)) { Text(tr("No thanks")) } },
        )
    }
}

private val invitationText = mapOf(
    "en" to ("Join us on Discord" to "TubeHaus has a Discord server: ask for help, report a bug, suggest a feature and hear about new versions first. It's still small, so what you say there shapes the app."),
    "ko" to ("디스코드에서 만나요" to "TubeHaus 디스코드 서버가 있어요. 도움을 묻고, 버그를 알리고, 기능을 제안하고, 새 버전 소식을 먼저 들을 수 있어요. 아직 작은 곳이라 거기서 하는 말이 앱을 바꿔요."),
    "es" to ("Únete a nosotros en Discord" to "TubeHaus tiene un servidor de Discord: pide ayuda, informa de un error, sugiere una función y entérate antes que nadie de las nuevas versiones. Todavía es pequeño, así que lo que digas allí da forma a la app."),
    "ja" to ("Discordに参加しませんか" to "TubeHausにはDiscordサーバーがあります。質問、バグ報告、機能の提案ができ、新しいバージョンの情報もいち早く届きます。まだ小さなコミュニティなので、そこでの声がアプリを形作ります。"),
    "de" to ("Komm zu uns auf Discord" to "TubeHaus hat einen Discord-Server: Hilfe bekommen, Fehler melden, Funktionen vorschlagen und als Erste von neuen Versionen hören. Er ist noch klein, also prägt, was du dort sagst, die App."),
    "zh" to ("加入我们的 Discord" to "TubeHaus 有一个 Discord 服务器：寻求帮助、报告错误、提出功能建议，并第一时间了解新版本。社区还很小，你在那里说的话会影响这个应用。"),
    "pt" to ("Junte-se a nós no Discord" to "O TubeHaus tem um servidor no Discord: peça ajuda, relate um erro, sugira um recurso e saiba das novas versões antes de todos. Ainda é pequeno, então o que você diz lá molda o app."),
    "fr" to ("Rejoignez-nous sur Discord" to "TubeHaus a un serveur Discord : demandez de l'aide, signalez un bug, proposez une fonction et découvrez les nouvelles versions en premier. Il est encore petit, alors ce que vous y dites façonne l'app."),
    "ru" to ("Присоединяйтесь к нам в Discord" to "У TubeHaus есть сервер в Discord: спросите совета, сообщите об ошибке, предложите функцию и первыми узнавайте о новых версиях. Он пока небольшой, поэтому ваши слова там влияют на приложение."),
    "hi" to ("Discord पर हमसे जुड़ें" to "TubeHaus का एक Discord सर्वर है: मदद माँगें, बग बताएँ, फ़ीचर सुझाएँ और नए वर्शन की खबर सबसे पहले पाएँ। यह अभी छोटा है, इसलिए वहाँ आपकी बात ऐप को आकार देती है।"),
    "id" to ("Gabung dengan kami di Discord" to "TubeHaus punya server Discord: minta bantuan, laporkan bug, usulkan fitur, dan dengar kabar versi baru lebih dulu. Masih kecil, jadi apa yang kamu sampaikan di sana ikut membentuk aplikasi ini."),
    "tr" to ("Discord'da bize katılın" to "TubeHaus'un bir Discord sunucusu var: yardım isteyin, hata bildirin, özellik önerin ve yeni sürümlerden ilk siz haberdar olun. Henüz küçük, bu yüzden orada söyledikleriniz uygulamayı şekillendiriyor."),
    "bn" to ("Discord-এ আমাদের সাথে যোগ দিন" to "TubeHaus-এর একটি Discord সার্ভার আছে: সাহায্য চান, বাগ জানান, ফিচারের পরামর্শ দিন আর নতুন সংস্করণের খবর সবার আগে পান। এটা এখনও ছোট, তাই সেখানে আপনার কথা অ্যাপটিকে গড়ে তোলে।"),
    "uk" to ("Приєднуйтеся до нас у Discord" to "У TubeHaus є сервер Discord: питайте про допомогу, повідомляйте про помилки, пропонуйте функції й першими дізнавайтеся про нові версії. Він поки невеликий, тож те, що ви там скажете, впливає на застосунок."),
    "vi" to ("Tham gia Discord cùng chúng tôi" to "TubeHaus có một server Discord: hỏi đáp trợ giúp, báo lỗi, đề xuất tính năng và nghe tin về phiên bản mới đầu tiên. Server còn nhỏ, nên những gì bạn nói ở đó sẽ định hình ứng dụng."),
    "pl" to ("Dołącz do nas na Discordzie" to "TubeHaus ma serwer na Discordzie: możesz poprosić o pomoc, zgłosić błąd, zaproponować funkcję i jako pierwszy dowiadywać się o nowych wersjach. Jest jeszcze mały, więc to, co tam napiszesz, kształtuje aplikację."),
    "ar" to ("انضم إلينا على Discord" to "لدى TubeHaus خادم على Discord: اطلب المساعدة، أبلغ عن خطأ، اقترح ميزة واعرف بالإصدارات الجديدة أولًا. ما زال صغيرًا، لذا فإن ما تقوله هناك يشكّل التطبيق."),
    "zh-TW" to ("加入我們的 Discord" to "TubeHaus 有一個 Discord 伺服器：尋求幫助、報告錯誤、提出功能建議，並第一時間瞭解新版本。社群還很小，你在那裡說的話會影響這個應用。"),
    "it" to ("Unisciti a noi su Discord" to "Sul server Discord di TubeHaus puoi chiedere aiuto, segnalare problemi, proporre funzioni e scoprire in anteprima le nuove versioni. Siamo ancora in pochi e le tue idee possono guidare lo sviluppo dell’app."),
)
