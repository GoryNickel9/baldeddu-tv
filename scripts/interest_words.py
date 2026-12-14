"""Build a finite Italian/English vocabulary for automatic topic extraction.

Offline, with no user input or external dictionaries. Export the sets in sorted
order. Match whole tokens only, never words inside a phrase or a manual topic.
The paradigms cover common verbs, not every possible verb or regional form.
"""

CLITICS = frozenset("mi ti ci vi si gli lo la li le ne".split()) | frozenset(
    first + second
    for first in ("me", "te", "ce", "ve", "se", "glie")
    for second in ("lo", "la", "li", "le", "ne")
)


def _italian():
    forms = set()
    bases = set()

    def add(stem, endings):
        forms.update(stem + ending for ending in endings.split())

    def future(stem):
        add(stem, "ò ai à emo ete anno ei esti ebbe emmo este ebbero")

    def participle(word):
        add(word[:-1], "o a i e")

    def verb(inf, pp=None, past=None, *, pres=None, subj=None, fut=None,
             imperative=None, root=None, isc=False, stressed_i=False):
        # A few contracted infinitives retain an older stem in the imperfect.
        stem = root or inf[:-3]
        vowel = "e" if root else inf[-3]
        base = stem + vowel
        if pres:
            present = pres.split()
            conjunctive = subj.split()
        elif vowel == "a":
            # paghi, cerchi, cambi, studiamo, invii, inviamo
            hard = stem + "h" if stem.endswith(("c", "g")) else stem
            joined = hard.removesuffix("i")
            second = (hard if stressed_i else joined) + "i"
            present = [stem + "o", second, base, joined + "iamo", base + "te", base + "no"]
            conjunctive = [second, present[3], joined + "iate", second + "no"]
        else:
            singular = stem + "isc" if isc else stem
            present = [singular + "o", singular + "i", singular + "e",
                       stem + "iamo", base + "te", singular + "ono"]
            conjunctive = [singular + "a", present[3], stem + "iate", singular + "ano"]
        forms.update(present)
        forms.update(conjunctive)
        add(base, "vo vi va vamo vate vano")
        # Strong remote pasts replace only the first and third persons.
        if past:
            forms.update(past.split())
            add(base, "sti mmo ste")
        else:
            add(base, "i sti mmo ste rono")
            forms.add(stem + {"a": "ò", "e": "é", "i": "ì"}[vowel])
            if vowel == "e":
                add(stem, "etti ette ettero")
        add(base, "ssi sse ssimo ste ssero")
        if not fut:
            if vowel == "a":
                radical = stem[:-1] if stem.endswith(("ci", "gi")) else stem
                if stem.endswith(("c", "g")):
                    radical += "h"
                fut = radical + "er"
            else:
                fut = base + "r"
        future(fut)
        participle(pp or stem + {"a": "ato", "e": "uto", "i": "ito"}[vowel])
        add(stem, "ante anti" if vowel == "a" else "ente enti")
        gerund = stem + ("ando" if vowel == "a" else "endo")
        # fare -> farlo, iscrivere -> iscriversi
        short = inf[:-1]
        forms.update((inf, short, gerund))
        bases.update((short, gerund))
        commands = ([present[2 if vowel == "a" else 1], present[3], present[4]]
                    if imperative is None else imperative.split())
        forms.update(commands)
        bases.update(commands)

    for word in """
        accettare accompagnare acquistare aggiustare aiutare alzare amare
        annunciare arrivare ascoltare aspettare attaccare aumentare ballare bastare
        bloccare buttare cambiare camminare cantare caricare cercare chiamare cliccare
        cominciare commentare comprare confermare consigliare consumare
        contare continuare controllare costare creare cucinare diventare dimenticare
        dimostrare disinfettare domandare donare durare entrare evitare fermare filmare
        analizzare funzionare girare giocare guardare guidare imparare incontrare indovinare
        insegnare iniziare interessare inventare invitare lasciare lavare lavorare
        mandare mangiare mancare migliorare mostrare organizzare parlare passare pagare
        pensare portare preparare presentare provare pubblicare raccontare
        registrare regalare restare ricercare ricordare
        ringraziare ritornare ritrovare rovinare salvare sbagliare scaricare
        sembrare spiegare sperare studiare superare tagliare tornare trovare usare
        utilizzare viaggiare visitare votare volare
        credere ricevere ripetere vendere temere
        dormire sentire servire seguire
    """.split():
        verb(word)
    for word in "capire finire definire preferire pulire colpire costruire fornire reagire unire".split():
        verb(word, isc=True)
    for word in "inviare avviare".split():
        verb(word, stressed_i=True)

    # Infinitive, masculine singular past participle, strong remote past.
    for row in (
        "accendere acceso accesi accese accesero",
        "aggiungere aggiunto aggiunsi aggiunse aggiunsero",
        "aprire aperto aprii aprì aprirono",
        "attendere atteso attesi attese attesero",
        "chiedere chiesto chiesi chiese chiesero",
        "chiudere chiuso chiusi chiuse chiusero",
        "condividere condiviso condivisi condivise condivisero",
        "conoscere conosciuto conobbi conobbe conobbero",
        "correre corso corsi corse corsero",
        "crescere cresciuto crebbi crebbe crebbero",
        "decidere deciso decisi decise decisero",
        "difendere difeso difesi difese difesero",
        "discutere discusso discussi discusse discussero",
        "esistere esistito esistei esisté esisterono",
        "iscrivere iscritto iscrissi iscrisse iscrissero",
        "leggere letto lessi lesse lessero",
        "mettere messo misi mise misero",
        "nascere nato nacqui nacque nacquero",
        "nascondere nascosto nascosi nascose nascosero",
        "offrire offerto offrii offrì offrirono",
        "perdere perso persi perse persero",
        "prendere preso presi prese presero",
        "raggiungere raggiunto raggiunsi raggiunse raggiunsero",
        "rendere reso resi rese resero",
        "ridere riso risi rise risero",
        "rispondere risposto risposi rispose risposero",
        "rompere rotto ruppi ruppe ruppero",
        "scendere sceso scesi scese scesero",
        "scoprire scoperto scoprii scoprì scoprirono",
        "scrivere scritto scrissi scrisse scrissero",
        "sorridere sorriso sorrisi sorrise sorrisero",
        "spendere speso spesi spese spesero",
        "succedere successo successi successe successero",
        "vincere vinto vinsi vinse vinsero",
    ):
        inf, pp, past = row.split(" ", 2)
        verb(inf, pp, past)
    participle("perduto")
    add("esist", "etti ette ettero")

    forms.update("""
        essere esser essendo sono sei è siamo siete ero eri era eravamo eravate erano
        fui fosti fu fummo foste furono sia siano siate fossi fosse fossimo fossero sii
        debbo debbono debba debbano
    """.split())
    bases.update("esser essendo sii siamo siate".split())
    future("sar")
    participle("stato")
    verb("avere", "avuto", "ebbi ebbe ebbero", fut="avr",
         pres="ho hai ha abbiamo avete hanno", subj="abbia abbiamo abbiate abbiano",
         imperative="abbi abbiamo abbiate")
    verb("andare", fut="andr", pres="vado vai va andiamo andate vanno",
         subj="vada andiamo andiate vadano", imperative="andiamo andate")
    for inf, pres, subj, fut, past, strong in (
        ("dare", "do dai dà diamo date danno", "dia diamo diate diano", "dar",
         "diedi diede diedero detti dette dettero", "de"),
        ("stare", "sto stai sta stiamo state stanno", "stia stiamo stiate stiano", "star",
         "stetti stette stettero", "ste"),
    ):
        forms.update(pres.split() + subj.split() + past.split())
        add(strong, "sti mmo ste ssi sse ssimo ssero")
        add(inf[:-2], "vo vi va vamo vate vano")
        participle(inf[:-2] + "to")
        future(fut)
        gerund = inf[:-2] + "ndo"
        forms.update((inf, inf[:-1], gerund))
        bases.update((inf[:-1], gerund, *pres.split()[3:5]))
    verb("fare", "fatto", "feci fece fecero", root="fac", fut="far",
         pres="faccio fai fa facciamo fate fanno", subj="faccia facciamo facciate facciano",
         imperative="facciamo fate")
    verb("dire", "detto", "dissi disse dissero", root="dic", fut="dir",
         pres="dico dici dice diciamo dite dicono", subj="dica diciamo diciate dicano",
         imperative="diciamo dite")
    verb("bere", "bevuto", "bevvi bevve bevvero", root="bev", fut="berr")
    verb("dovere", fut="dovr", pres="devo devi deve dobbiamo dovete devono",
         subj="deva dobbiamo dobbiate devano", imperative="")
    verb("potere", fut="potr", pres="posso puoi può possiamo potete possono",
         subj="possa possiamo possiate possano", imperative="")
    verb("volere", "voluto", "volli volle vollero", fut="vorr",
         pres="voglio vuoi vuole vogliamo volete vogliono", subj="voglia vogliamo vogliate vogliano",
         imperative="vogli vogliamo vogliate")
    verb("sapere", "saputo", "seppi seppe seppero", fut="sapr",
         pres="so sai sa sappiamo sapete sanno", subj="sappia sappiamo sappiate sappiano",
         imperative="sappi sappiamo sappiate")
    verb("vedere", "visto", "vidi vide videro", fut="vedr")
    participle("veduto")
    verb("vivere", "vissuto", "vissi visse vissero", fut="vivr")
    verb("valere", "valso", "valsi valse valsero", fut="varr",
         pres="valgo vali vale valiamo valete valgono", subj="valga valiamo valiate valgano")
    verb("venire", "venuto", "venni venne vennero", fut="verr",
         pres="vengo vieni viene veniamo venite vengono", subj="venga veniamo veniate vengano")
    verb("tenere", "tenuto", "tenni tenne tennero", fut="terr",
         pres="tengo tieni tiene teniamo tenete tengono", subj="tenga teniamo teniate tengano")
    verb("rimanere", "rimasto", "rimasi rimase rimasero", fut="rimarr",
         pres="rimango rimani rimane rimaniamo rimanete rimangono", subj="rimanga rimaniamo rimaniate rimangano")
    verb("uscire", pres="esco esci esce usciamo uscite escono", subj="esca usciamo usciate escano")
    verb("piacere", "piaciuto", "piacqui piacque piacquero",
         pres="piaccio piaci piace piacciamo piacete piacciono", subj="piaccia piacciamo piacciate piacciano")
    verb("scegliere", "scelto", "scelsi scelse scelsero",
         pres="scelgo scegli sceglie scegliamo scegliete scelgono", subj="scelga scegliamo scegliate scelgano")
    verb("togliere", "tolto", "tolsi tolse tolsero",
         pres="tolgo togli toglie togliamo togliete tolgono", subj="tolga togliamo togliate tolgano")
    verb("morire", "morto", fut="morir", pres="muoio muori muore moriamo morite muoiono",
         subj="muoia moriamo moriate muoiano")
    # Short commands double the initial consonant, except for gli/glie.
    for command in ("da", "di", "fa", "sta", "va"):
        for suffix in CLITICS:
            forms.add(command + ("" if suffix.startswith("gli") else suffix[0]) + suffix)
    return forms, bases


def _english():
    forms = set("""
        be am is are was were been being can cannot could may might must ought
        shall should will would
    """.split())
    # Past and past participle, including common British/American alternatives.
    irregular = {
        "become": "became", "beat": "beat beaten", "begin": "began begun",
        "break": "broke broken", "bring": "brought", "build": "built", "buy": "bought",
        "catch": "caught", "choose": "chose chosen", "come": "came", "cost": "cost",
        "cut": "cut", "deal": "dealt", "do": "did done", "draw": "drew drawn",
        "drink": "drank drunk", "drive": "drove driven", "eat": "ate eaten",
        "fall": "fell fallen", "feel": "felt", "fight": "fought", "find": "found",
        "fly": "flew flown", "forget": "forgot forgotten", "get": "got gotten",
        "give": "gave given", "go": "went gone", "grow": "grew grown", "have": "had",
        "hear": "heard", "hide": "hid hidden", "hit": "hit", "hold": "held",
        "keep": "kept", "know": "knew known", "lead": "led", "learn": "learned learnt",
        "leave": "left", "let": "let", "lie": "lay lain lied", "lose": "lost", "make": "made", "mean": "meant",
        "meet": "met", "pay": "paid", "put": "put", "read": "read", "ride": "rode ridden",
        "run": "ran run", "say": "said", "see": "saw seen", "sell": "sold", "send": "sent",
        "set": "set", "show": "showed shown", "sing": "sang sung", "sit": "sat",
        "sleep": "slept", "speak": "spoke spoken", "spend": "spent", "stand": "stood",
        "take": "took taken", "teach": "taught", "tell": "told", "think": "thought",
        "throw": "threw thrown", "understand": "understood", "wake": "woke woken",
        "wear": "wore worn", "win": "won", "write": "wrote written",
    }
    regular = """
        accept add agree allow answer appear arrive ask believe call care carry change
        check clean click close comment compare continue copy count cover create cry
        dance decide describe die discover disinfect download drop end enjoy enter expect
        explain fail finish fix follow guess happen hate help hope imagine improve include
        join jump laugh like listen live look love miss move need notice offer open order
        pass pick plan play post prefer promise push reach react record remember repeat
        reply return review save search seem share start stay stop study subscribe suggest
        support talk test travel try turn upload use visit wait walk want wash watch work
        worry
    """.split()
    doubled = set("begin cut drop forget get hit let plan prefer put run set sit stop win".split())
    for word in regular + list(irregular):
        forms.add(word)
        glide = word.endswith("y") and word[-2] not in "aeiou"
        if word == "have":
            forms.add("has")
        elif glide:
            forms.add(word[:-1] + "ies")
        else:
            forms.add(word + ("es" if word.endswith(("ch", "sh", "s", "x", "o")) else "s"))
        stem = word + word[-1] if word in doubled else word
        if word in irregular:
            forms.update(irregular[word].split())
        elif glide:
            forms.add(word[:-1] + "ied")
        else:
            forms.add(stem + ("d" if word.endswith("e") else "ed"))
        if stem.endswith("ie"):
            forms.add(stem[:-2] + "ying")
        else:
            forms.add((stem if stem.endswith("ee") else stem.removesuffix("e")) + "ing")
    forms.update(("travelling", "travelled"))
    return forms


GENERIC_NOUNS = frozenset("""
spettacolo spettacoli live evento eventi contenuto contenuti
    persona persone gente individuo individui essere esseri umano umana umani umane
    uomo uomini donna donne maschio maschi femmina femmine adulto adulta adulti adulte
    giovane giovani anziano anziana anziani anziane bambino bambina bambini bambine
    bimbo bimba bimbi bimbe neonato neonata neonati neonate ragazzino ragazzina
    ragazzini ragazzine ragazzo ragazza ragazzi ragazze tizio tizia tizi tizie
    tipo tipa tipi tipe signore signora signori signor signorina signorine
    amico amica amici amiche amicizia amicizie collega colleghi colleghe conoscente
    conoscenti compagno compagna compagni compagne coppia coppie fidanzato fidanzata
    fidanzati fidanzate partner marito mariti moglie mogli coniuge coniugi amore amori
    relazione relazioni famiglia famiglie familiare familiari parente parenti
    genitore genitori madre madri padre padri mamma mamme papà papa babbo babbi
    figlio figlia figli figlie fratello fratelli sorella sorelle nonno nonna nonni
    nonne nipote nipoti zio zia zii zie cugino cugina cugini cugine
    cosa cose caso casi modo modi vita vite nome nomi domanda domande risposta risposte
    problema problemi situazione situazioni motivo motivi idea idee esempio esempi
    prova prove volta volte giorno giorni anno anni mese mesi settimana settimane
    person persons people human humans man men woman women male males female females
    adult adults kid kids child children baby babies boy boys girl girls guy guys
    dude dudes lady ladies gentleman gentlemen friend friends friendship friendships
    buddy buddies couple couples partner partners boyfriend boyfriends girlfriend
    girlfriends husband husbands wife wives spouse spouses love relationship relationships
    family families relative relatives parent parents mother mothers father fathers
    mom moms mum mums dad dads son sons daughter daughters brother brothers sister sisters
    sibling siblings grandparent grandparents grandmother grandmothers grandfather
    grandfathers grandma grandmas grandpa grandpas grandson grandsons granddaughter
    granddaughters grandchild grandchildren uncle uncles aunt aunts cousin cousins
    nephew nephews niece nieces thing things way ways life lives name names question
    questions answer answers problem problems situation situations reason reasons
    idea ideas example examples day days week weeks month months year years
""".split())

_forms, _bases = _italian()
VERBS = frozenset(_forms | _english())
CLITIC_BASES = frozenset(_bases)
del _forms, _bases


def is_verb(word: str) -> bool:
    """Whole token or Italian enclitic, never a free suffix match."""
    word = word.lower()
    return word in VERBS or any(
        word.endswith(suffix) and word[:-len(suffix)] in CLITIC_BASES
        for suffix in CLITICS
    )
