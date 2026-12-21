"""Shared presentation and playback settings for an authenticated account."""
PREF_SWITCHES = frozenset("""
    autoplay calm captions sponsor dislikes heatmap dearrow dearrowThumbs
    hideShorts homeShorts homeContinue homeRelated soundNorm soundVideo
    homeTrending homeFocused homeOff subsHideAll homeGreeting hideComments hideRelated hideThumbs
    resume autoTranslate
    daTitles daCrowd daOriginal daFormatOriginal daFormatCustom daEmoji daUntranslated daAvatar
    daNoAB daHide daCasual daCasualThumb daCasualFormat daRemember daHover daAlways
""".split())
PREF_CHOICES = {
    "lang": "ko en ja zh es pt fr de ru hi id tr bn vi pl uk it ar".split(),
    "homeStart": ["all", "discover", "new", "recent"],
    "theme": ["light", "dark", "spatial"],
    "fpsPref": ["", "res"],
    "quality": "auto 4320 2160 1440 1080 720 480 360 240 144".split(),
    "daFormat": "none sentence title words lower first".split(),
    "daFallback": "random original blank start middle end".split(),
    "daService": ["all", "lists", "off"],
}
PREF_SPONSOR = "sponsor selfpromo interaction intro outro preview music_offtopic filler poi_highlight".split()
PREF_THRESHOLDS = ("funny", "creative", "clever", "descriptive", "other")
_pref_lock = threading.Lock()


def _pref_valid(key, v):
    if key == "bellRules":
        return (isinstance(v, dict) and len(v) <= 5000 and
                all(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", cid) and isinstance(rule, str)
                    and (rule in ("all", "none") or re.fullmatch(r"auto:[^|\x00-\x1f]{0,120}\|[^|\x00-\x1f]{0,120}", rule))
                    for cid, rule in v.items()))
    if key in PREF_SWITCHES:
        return type(v) is bool
    if key in PREF_CHOICES:
        return isinstance(v, str) and v in PREF_CHOICES[key]
    if key in ("audioLang", "capLang"):
        return isinstance(v, str) and (v == "" or bool(re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,2}", v)))
    if key in ("breakMinutes", "dailyMinutes"):
        return type(v) is int and 0 <= v <= 1440
    if key == "speed":
        return type(v) in (float, int) and 0.1 <= v <= 5
    if key == "capSize":
        return type(v) is int and v in (50, 75, 100, 150, 200)
    if key in ("capBg", "daSaturation"):
        return type(v) is int and 0 <= v <= 100
    if key == "daLines":
        return type(v) is int and 1 <= v <= 6
    if key in ("sponsorCats", "sponsorIgnore"):
        return (isinstance(v, list) and len(v) <= len(PREF_SPONSOR)
                and all(c in PREF_SPONSOR for c in v) and len(set(v)) == len(v))
    if key == "daThresholds":
        return isinstance(v, dict) and all(c in PREF_THRESHOLDS and type(n) is int and 1 <= n <= 100
                                          for c, n in v.items())
    if key == "fx":
        return (isinstance(v, dict) and set(v) == {"eq", "gains", "width", "balance", "night"}
                and type(v["eq"]) is bool and type(v["night"]) is bool
                and type(v["width"]) is int and 0 <= v["width"] <= 200
                and type(v["balance"]) is int and -100 <= v["balance"] <= 100
                and isinstance(v["gains"], list) and len(v["gains"]) == 10
                and all(type(n) in (int, float) and -12 <= n <= 12 for n in v["gains"]))
    return False


def sync_preferences(body):
    # Never select an account from the request body. A stale tab must not write after a login change.
    user = _uid()
    directory = _udir(user)
    if not directory or user != body.get("account"):
        return 403, {"error": "Sign in to the same account"}
    seed, changes = body.get("seed", {}), body.get("changes", {})
    # Older apps may still send the ambient switch or follow-system setting.
    # Never let either override a selected theme or block other preferences.
    def supported(fields):
        return {k: v for k, v in fields.items()
                if k not in ("homeMusic", "hideMusic") and not (k == "ambient" and type(v) is bool or k == "theme" and v == "system")}

    if not isinstance(seed, dict) or not isinstance(changes, dict):
        return 400, {"error": "Invalid preferences"}
    seed, changes = supported(seed), supported(changes)
    for fields in (seed, changes):
        if not all(_pref_valid(k, v) for k, v in fields.items()):
            return 400, {"error": "Invalid preferences"}
    path = os.path.join(directory, "preferences.json")
    with _pref_lock:
        previous = jload(path, {})
        # A new device fills missing options only. Subsequent writes replace just the edited keys.
        retained = {k: v for k, v in previous.items() if _pref_valid(k, v)}
        current = {**seed, **retained, **changes}
        # Devices send only edited channels. Keep explicit "all" to override legacy mutes.
        if "bellRules" in current:
            rules = {**seed.get("bellRules", {}), **retained.get("bellRules", {}), **changes.get("bellRules", {})}
            if len(rules) > 5000:
                return 400, {"error": "Too many channel preferences"}
            current["bellRules"] = rules
        # An explicit request to show originals switches DeArrow off. Older
        # devices can seed inconsistent values, which must not reveal originals.
        if current.get("dearrow"):
            if changes.get("hideThumbs") is False and changes.get("dearrow") is not True:
                current["dearrow"] = False
            else:
                current["hideThumbs"] = True
        if current != previous:
            jsave(path, current)
    return 200, {"account": user, "values": current}
