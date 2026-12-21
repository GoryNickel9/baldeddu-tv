package app.tubehaus.data

import app.tubehaus.engine.ArrowPolicy
import app.tubehaus.engine.SponsorBlock
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.floatOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

/** Explicit wire format shared with web/y/preferences.js. Never serialize the entire Settings instance. */
internal object AccountPreferences {
    private val languages = "ko en ja zh es pt fr de ru hi id tr bn vi pl uk it ar".split(" ")
    private val starts = listOf("all", "discover", "new", "recent")
    private val heights = listOf(144, 240, 360, 480, 720, 1080, 1440, 2160, 4320)
    private val sponsorKeys = SponsorBlock.CATS.map { it.key }
    private val hideable = sponsorKeys + SponsorBlock.HIGHLIGHT
    private val language = Regex("[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,2}")

    fun snapshot(s: Settings) = buildJsonObject {
        put("bellRules", JsonObject(s.channelRules().mapValues { JsonPrimitive(it.value) }))
        if (s.lang in languages) put("lang", s.lang)
        AppTheme.fromId(s.dark)?.let { put("theme", it.wire) }
        put("hideShorts", s.hideShorts)
        put("homeShorts", "shorts" !in s.homeHidden)
        put("homeRelated", "related" !in s.homeHidden)
        put("homeContinue", s.continueHome)
        put("homeGreeting", "greeting" !in s.homeHidden)
        put("homeStart", starts.getOrElse(s.homeStart) { "all" })
        put("homeTrending", s.homeTrending)
        put("homeFocused", s.homeFocused)
        put("homeOff", s.homeOff)
        put("subsHideAll", s.subsHideAll)
        put("hideComments", s.hideComments)
        put("hideRelated", s.hideRelated)
        put("hideThumbs", s.hideThumbs)
        put("autoTranslate", s.autoTranslate)
        put("resume", s.resumePlayback)
        put("breakMinutes", s.breakMinutes)
        put("dailyMinutes", s.dailyMinutes)
        put("calm", s.calm)
        put("heatmap", s.heatmap)
        put("autoplay", s.autoplay)
        put("speed", s.speed)
        put("quality", if (s.maxHeight == 0) "auto" else s.maxHeight.toString())
        put("fpsPref", s.fpsPref)
        put("captions", s.captions)
        put("capSize", s.captionSize)
        put("capBg", s.captionBg)
        if (language.matches(s.captionLang) || s.captionLang.isEmpty()) put("capLang", s.captionLang)
        if (language.matches(s.audioLang) || s.audioLang.isEmpty()) put("audioLang", s.audioLang)
        put("soundNorm", s.soundNorm)
        put("soundVideo", s.soundVideo)
        put("fx", buildJsonObject {
            put("eq", s.eqOn)
            put("gains", JsonArray(List(10) { JsonPrimitive(s.eqGains.getOrNull(it) ?: 0f) }))
            put("balance", s.soundBalance)
            put("width", s.soundWidth)
            put("night", s.nightSound)
        })
        put("sponsor", s.sponsor)
        put("sponsorIgnore", JsonArray(s.sponsorIgnore.distinct()
            .filter { it in hideable && it !in s.sponsorCats }.map { JsonPrimitive(it) }))
        put("sponsorCats", JsonArray(s.sponsorCats.distinct().filter { it in sponsorKeys }.map { JsonPrimitive(it) }))
        put("dislikes", s.showDislikes)
        put("dearrow", s.dearrow)
        put("dearrowThumbs", s.dearrowThumbs)
        with(s.arrow) {
            put("daTitles", titles)
            put("daCrowd", crowd)
            put("daOriginal", original)
            put("daFormat", format)
            put("daFormatOriginal", formatOriginal)
            put("daFormatCustom", formatCustom)
            put("daEmoji", emoji)
            put("daUntranslated", untranslated)
            put("daLines", lines)
            put("daFallback", fallback)
            put("daAvatar", avatar)
            put("daNoAB", noAB)
            put("daHide", hide)
            put("daSaturation", saturation)
            put("daService", service)
            put("daCasual", casual)
            put("daCasualThumb", casualThumb)
            put("daCasualFormat", casualFormat)
            put("daRemember", remember)
            put("daHover", hover)
            put("daAlways", always)
            put("daThresholds", JsonObject(thresholds.mapValues { JsonPrimitive(it.value) }))
        }
    }

    fun request(account: String, sent: JsonObject, baseline: JsonObject?) = buildJsonObject {
        put("account", account)
        if (baseline == null) put("seed", sent)
        else {
            // New options on an upgraded device are defaults, not user edits.
            val seed = sent.filterKeys { it !in baseline }
            if (seed.isNotEmpty()) put("seed", JsonObject(seed))
            val changes = sent.filter { (k, v) -> k in baseline && baseline[k] != v }.toMutableMap()
            val old = baseline["bellRules"] as? JsonObject
            if (old != null && "bellRules" in changes) {
                changes["bellRules"] = JsonObject((sent.getValue("bellRules") as JsonObject).filter { (id, v) -> old[id] != v })
            }
            put("changes", JsonObject(changes))
        }
    }

    /** Reject a late response for another person and retain edits made during the request. */
    fun merge(current: Settings, sent: JsonObject, received: JsonObject): Settings {
        val now = snapshot(current)
        // A single tap can change both switches. Do not apply half of a stale response.
        fun arrowSwitch(k: String) = k == "dearrow" || k == "hideThumbs"
        val pairEdited = now["dearrow"] != sent["dearrow"] || now["hideThumbs"] != sent["hideThumbs"]
        fun sponsorSwitch(k: String) = k == "sponsorCats" || k == "sponsorIgnore"
        val sponsorEdited = now["sponsorCats"] != sent["sponsorCats"] || now["sponsorIgnore"] != sent["sponsorIgnore"]
        val changed = received.filter { (k, value) ->
            k != "bellRules" && k in sent && value != sent[k] && now[k] == sent[k] && !(pairEdited && arrowSwitch(k)) &&
                !(sponsorEdited && sponsorSwitch(k))
        }
        val result = if (changed.isEmpty()) current else apply(current, JsonObject(changed))
        val after = snapshot(result)
        // Use the device's representation (e.g. 1.0 instead of 1) to avoid echoing the same change.
        val baseline = JsonObject(sent.mapValues { (k, v) ->
            // Keep the server's actual pair so the next request also corrects legacy contradictions.
            if (k == "bellRules" || arrowSwitch(k) || sponsorSwitch(k) || now[k] != v) received[k] ?: v else after[k] ?: v
        })
        val remote = received["bellRules"] as? JsonObject ?: return result.copy(preferenceBaseline = baseline)
        val before = sent["bellRules"] as? JsonObject
        val pending = current.channelRules().filter { (id, rule) -> before?.get(id) != JsonPrimitive(rule) }
        val rules = remote.mapNotNull { (id, v) -> (v as? JsonPrimitive)?.content?.let { id to it } }.toMap()
        return result.copy(preferenceBaseline = baseline, bellRules = rules + pending, bellMuted = emptyList())
    }

    private fun apply(s: Settings, d: JsonObject): Settings {
        fun flag(k: String, old: Boolean) = (d[k] as? JsonPrimitive)?.booleanOrNull ?: old
        fun number(k: String, old: Int, range: IntRange) =
            (d[k] as? JsonPrimitive)?.intOrNull?.takeIf { it in range } ?: old
        fun text(k: String) = (d[k] as? JsonPrimitive)?.takeIf { it.isString }?.content
        fun lang(k: String, old: String) = text(k)?.takeIf { it.isEmpty() || language.matches(it) } ?: old
        val fx = d["fx"] as? JsonObject
        val gains = (fx?.get("gains") as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.floatOrNull }
        val cats = (d["sponsorCats"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.content }
            ?.filter { it in sponsorKeys }?.distinct()
        val ignored = (d["sponsorIgnore"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.content }
            ?.filter { it in hideable }?.distinct()
        val hidden = s.homeHidden.toMutableList()
        for ((key, row) in listOf("homeShorts" to "shorts", "homeRelated" to "related", "homeGreeting" to "greeting")) {
            if (key in d) {
                if (flag(key, row !in hidden)) hidden.remove(row) else if (row !in hidden) hidden.add(row)
            }
        }
        val a = s.arrow
        return s.copy(
            lang = text("lang")?.takeIf { it in languages } ?: s.lang,
            dark = AppTheme.entries.firstOrNull { it.wire == text("theme") }?.id ?: s.dark,
            hideShorts = flag("hideShorts", s.hideShorts),
            homeHidden = hidden, continueHome = flag("homeContinue", s.continueHome),
            homeStart = starts.indexOf(text("homeStart")).takeIf { it >= 0 } ?: s.homeStart,
            homeTrending = flag("homeTrending", s.homeTrending),
            homeOff = flag("homeOff", s.homeOff), subsHideAll = flag("subsHideAll", s.subsHideAll),
            homeFocused = flag("homeFocused", s.homeFocused), hideComments = flag("hideComments", s.hideComments),
            hideOriginals = flag("dearrow", s.dearrow) || flag("hideThumbs", s.hideThumbs),
            hideRelated = flag("hideRelated", s.hideRelated),
            autoTranslate = flag("autoTranslate", s.autoTranslate), resumePlayback = flag("resume", s.resumePlayback),
            breakMinutes = number("breakMinutes", s.breakMinutes, 0..1440),
            dailyMinutes = number("dailyMinutes", s.dailyMinutes, 0..1440),
            calm = flag("calm", s.calm), heatmap = flag("heatmap", s.heatmap),
            autoplay = flag("autoplay", s.autoplay),
            speed = (d["speed"] as? JsonPrimitive)?.floatOrNull?.takeIf { it in 0.1f..5f } ?: s.speed,
            maxHeight = if (text("quality") == "auto") 0 else text("quality")?.toIntOrNull()?.takeIf { it in heights } ?: s.maxHeight,
            fpsPref = text("fpsPref")?.takeIf { it == "" || it == "res" } ?: s.fpsPref,
            captions = flag("captions", s.captions), captionLang = lang("capLang", s.captionLang),
            captionSize = number("capSize", s.captionSize, 50..200), captionBg = number("capBg", s.captionBg, 0..100),
            audioLang = lang("audioLang", s.audioLang), soundNorm = flag("soundNorm", s.soundNorm),
            soundVideo = flag("soundVideo", s.soundVideo),
            soundBalance = (fx?.get("balance") as? JsonPrimitive)?.intOrNull?.coerceIn(-100, 100) ?: s.soundBalance,
            soundWidth = (fx?.get("width") as? JsonPrimitive)?.intOrNull?.coerceIn(0, 200) ?: s.soundWidth,
            eqOn = (fx?.get("eq") as? JsonPrimitive)?.booleanOrNull ?: s.eqOn,
            nightSound = (fx?.get("night") as? JsonPrimitive)?.booleanOrNull ?: s.nightSound,
            eqGains = gains?.takeIf { it.size == 10 && it.all { g -> g in -12f..12f } } ?: s.eqGains,
            sponsor = flag("sponsor", s.sponsor), sponsorCats = cats ?: s.sponsorCats,
            sponsorIgnore = (ignored ?: s.sponsorIgnore) - (cats ?: s.sponsorCats).toSet(),
            showDislikes = flag("dislikes", s.showDislikes),
            dearrow = flag("dearrow", s.dearrow), dearrowThumbs = flag("dearrowThumbs", s.dearrowThumbs),
            arrow = a.copy(
                titles = flag("daTitles", a.titles), crowd = flag("daCrowd", a.crowd),
                original = flag("daOriginal", a.original),
                format = text("daFormat")?.takeIf { it in listOf("none", "sentence", "title", "words", "lower", "first") } ?: a.format,
                formatOriginal = flag("daFormatOriginal", a.formatOriginal), formatCustom = flag("daFormatCustom", a.formatCustom),
                emoji = flag("daEmoji", a.emoji), untranslated = flag("daUntranslated", a.untranslated),
                lines = number("daLines", a.lines, 1..6),
                fallback = text("daFallback")?.takeIf { it in listOf("random", "original", "blank", "start", "middle", "end") } ?: a.fallback,
                avatar = flag("daAvatar", a.avatar), noAB = flag("daNoAB", a.noAB), hide = flag("daHide", a.hide),
                saturation = number("daSaturation", a.saturation, 0..100),
                service = text("daService")?.takeIf { it in listOf("all", "lists", "off") } ?: a.service,
                casual = flag("daCasual", a.casual), casualThumb = flag("daCasualThumb", a.casualThumb),
                casualFormat = flag("daCasualFormat", a.casualFormat), remember = flag("daRemember", a.remember),
                hover = flag("daHover", a.hover), always = flag("daAlways", a.always),
                thresholds = (d["daThresholds"] as? JsonObject)?.mapNotNull { (k, v) ->
                    (v as? JsonPrimitive)?.intOrNull?.takeIf { k in ArrowPolicy.categories && it in 1..100 }?.let { k to it }
                }?.toMap() ?: a.thresholds,
            ),
        )
    }
}
