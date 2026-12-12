# TubeHaus server, part "rec_words": loaded by tubehaus_server.py into its one namespace, in order
# ---------- a title's own words, for the recommendations (shorts_rec, home_rec) ----------
import unicodedata

# A title's own words cut exactly as the apps cut them: the same keys either way
REC_STOP = {"shorts", "short", "youtubeshorts", "viral", "fyp", "trending", "video", "youtube", "new", "official"}
# Everyday words that say nothing about a video (the years too, as in the apps)
REC_GENERIC = {
    "the", "and", "for", "with", "you", "your", "this", "that", "from", "are", "was", "how", "what", "why", "who", "when",
    "best", "top", "full", "part", "episode", "ep", "vs", "feat", "ft", "live", "music", "mv", "lyrics", "lyric", "audio",
    "hd", "4k", "1080p", "2024", "2025", "2026", "2027", "day", "time", "first", "last", "most", "ever", "all", "can", "will",
    "about", "just", "out", "not", "but", "one", "two", "my", "me", "we", "our", "his", "her", "they", "it", "is", "in", "on",
    "of", "to", "a", "an", "at", "by", "or", "be", "do", "so", "no", "up", "if", "as",
    "공식", "영상", "라이브", "풀버전", "하이라이트", "모음", "최신", "오늘", "이번", "그리고", "진짜", "너무", "정말", "가장",
    "하는", "있는", "없는", "되는", "하기", "보기", "합니다", "입니다", "ㅋㅋ", "ㅋㅋㅋ", "eng", "sub", "kor",
}
# Automatic topics only. Match whole tokens, including elisions such as "dell’".
# Explicit topics and multiword expressions are maintained separately.
REC_IT_STOP = frozenset("""il lo la i gli le un uno una l dell all dall nell sull coll quest quell anch com dov cos senz gliel
di a da in con su per tra fra del dello della dei degli delle al allo alla ai agli alle
dal dallo dalla dai dagli dalle nel nello nella nei negli nelle sul sullo sulla sui sugli sulle
col coi pel pei senza verso contro entro presso durante mediante tramite nonostante sotto sopra oltre
io tu lui lei noi voi loro egli ella esso essa essi esse me te sé mi ti ci vi si ne se
glielo gliela glieli gliele gliene ce ve chi che cui quale quali quanto quanta quanti quante
mio mia miei mie tuo tua tuoi tue suo sua suoi sue nostro nostra nostri nostre vostro vostra vostri vostre
questo questa questi queste quello quel quella quelli quei quelle quegli costui costei costoro colui colei coloro
chiunque ciascuno ciascuna nessuno nessuna qualcuno qualcuna qualcosa ognuno ognuna qualunque qualsiasi altro altra altri altre
tale tali tutto tutta tutti tutte ciò stesso stessa stessi stesse
essere sono sei è siamo siete ero eri era eravamo eravate erano fui fosti fu fummo foste furono
sarò sarai sarà saremo sarete saranno sarei saresti sarebbe saremmo sareste sarebbero
sia siano siate fossi fosse fossimo fossero sii essendo stato stata stati state
avere ho hai ha abbiamo avete hanno avevo avevi aveva avevamo avevate avevano ebbi avesti ebbe avemmo aveste ebbero
avrò avrai avrà avremo avrete avranno avrei avresti avrebbe avremmo avreste avrebbero
abbia abbiano abbiate avessi avesse avessimo avessero abbi avendo avuto avuta avuti avute
dovere devo devi deve dobbiamo dovete devono debbo debbono debba debbano dovevo dovevi doveva dovevamo dovevate dovevano
dovrò dovrai dovrà dovremo dovrete dovranno dovrei dovresti dovrebbe dovremmo dovreste dovrebbero
dovessi dovesse dovessimo doveste dovessero dovuto dovuta dovuti dovute dovendo
non ma ed oppure anche come dove quando perché perchè cosa più già sempre ancora solo allora quindi però qui qua così""".split())


def _video_word_tables():
    # One packaged lexicon across the server, Android and desktop. No runtime network access.
    path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "lexicon", "video-topics.txt")
    with open(path, encoding="utf-8") as f:
        sections = {key: frozenset(words) for key, *words in
                    (line.split() for line in f if not line.startswith("#"))}
    endings = sections["endings"]
    return (sections["words"], sections["bases"],
            {n: {s for s in endings if len(s) == n} for n in sorted(set(map(len, endings)))})


_VIDEO_WORDS, _VIDEO_BASES, _VIDEO_ENDINGS = _video_word_tables()
_VIDEO_DETERMINERS = frozenset("a an the my our your their his her to not".split())


def _rec_generic_interest(word):
    """Match complete words, including an inflected verb with an attached pronoun."""
    term = unicodedata.normalize("NFC", word.strip(" #.,:;!?…‘’'\"()[]").lower())
    if " " in term:
        # Compound tenses and generic phrases should not evade the single-word
        # filter. One specific word is enough to preserve a complete topic.
        return all(t in REC_IT_STOP or t in _VIDEO_DETERMINERS or _rec_generic_interest(t)
                   for t in term.split())
    if term in _VIDEO_WORDS:
        return True
    return any(term[-n:] in endings and term[:-n] in _VIDEO_BASES
               for n, endings in _VIDEO_ENDINGS.items())


def _rec_it_stop(word, *, stored=False):
    # Older profiles lowercased the acronym AI and the preposition ai alike.
    if word == "AI" or (stored and word == "ai"):
        return False
    return word.strip(" #.,:;!?…‘’'\"()[]").lower() in REC_IT_STOP


def _rec_video_filter(state):
    """Video topics only. A manual adjustment (even zero or paused) keeps its
    learned base score. Explicitly removed topics cannot accumulate new scores.
    """
    personal = state.get(PERSONAL_SCOPE) or {}
    manual = personal.get("long", {})
    removed = set(personal.get("removed_long", ()))

    def accept(word):
        key = word.lower()
        return key not in removed and (key in manual or not _rec_generic_interest(word))

    return accept


def _rec_short_filter(state):
    removed = set(state.get(PERSONAL_SCOPE, {}).get("removed_short", ()))
    return lambda word: word.lower() not in removed


def _rec_filter_automatic(state):
    """Filter previous learned scores on read. Normal saves retire them from disk.
    Do not touch the user's manual choices, hidden items, history or channel scores.
    """
    def clean(bucket, accept=None):
        if isinstance(bucket, dict) and isinstance(bucket.get("kw"), dict):
            bucket["kw"] = {k: v for k, v in bucket["kw"].items()
                            if not _rec_it_stop(k, stored=True) and (accept is None or accept(k))}

    clean(state)
    profiles = state.get(FORMAT_KEY)
    if isinstance(profiles, dict):
        history = profiles.get("history")
        for kind in ("long", "short"):
            accept = _rec_video_filter(state) if kind == "long" else _rec_short_filter(state)
            clean(profiles.get(kind), accept)
            if isinstance(history, dict):
                clean(history.get(kind), accept)


REC_PARTICLES = ("에서", "으로", "까지", "부터", "에게", "한테", "의", "를", "을", "이", "가", "은", "는", "에", "와", "과", "도", "로")


def _rec_runs(s):
    """The runs of letters and digits, as Learn.letterRuns: one Kotlin Char is one UTF-16 unit, so a
    character past U+FFFF is neither and ends a run."""
    out, run = [], []
    for c in s:
        if c <= "\uffff" and unicodedata.category(c) in ("Lu", "Ll", "Lt", "Lm", "Lo", "Nd"):
            run.append(c)
        elif run:
            out.append("".join(run))
            run = []
    if run:
        out.append("".join(run))
    return out


def _rec_word(w):
    """A Korean word without its particle: "아이유의", "아이유를" are "아이유"."""
    if not any("\uac00" <= c <= "\ud7a3" for c in w):
        return w
    p = next((p for p in REC_PARTICLES if len(w) > len(p) + 1 and w.endswith(p)), None)
    return w[:-len(p)] if p else w


def _rec_words(title, *, accept=None):
    """A title's own words (its #hashtags are tokens already): lower case, particles and everyday words left out.
    As Learn.words in rec/Recommend.kt on the android-app branch."""
    t = re.sub(r"#[^ \t\n\x0b\f\r#]+", " ", str(title or ""))     # (\s in Kotlin is ASCII only)
    ws = (_rec_word(w.lower()) for w in _rec_runs(t) if not _rec_it_stop(w))
    return list(dict.fromkeys(w for w in ws if len(w) >= 2 and w not in REC_GENERIC and w not in REC_STOP
                              and not all(unicodedata.category(c) == "Nd" for c in w)
                              and (accept is None or accept(w))))[:12]
