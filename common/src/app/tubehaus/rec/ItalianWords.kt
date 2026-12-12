package app.tubehaus.rec

import app.tubehaus.data.Taste

// Keep the list and the AI exception in sync with REC_IT_STOP in server/parts/rec_words.py.
private val italianStopWords = """il lo la i gli le un uno una l dell all dall nell sull coll quest quell anch com dov cos senz gliel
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
non ma ed oppure anche come dove quando perché perchè cosa più già sempre ancora solo allora quindi però qui qua così""".split(' ', '\n').toSet()

internal fun italianStopWord(word: String, stored: Boolean = false): Boolean {
    // Older profiles lowercased the preposition and the acronym alike.
    if (word == "AI" || (stored && word == "ai")) return false
    return word.trim { it in " #.,:;!?…‘’'\"()[]" }.lowercase() in italianStopWords
}

/** Old kw entries have no provenance. Keep their scores offline so a manual choice can restore them.
 * Time and search weights have always been learned automatically. */
internal fun Taste.filterItalianWords(): Taste {
    val removed = kw.filterKeys { it !in manualTopics && italianStopWord(it, stored = true) }
    return copy(
        kw = kw - removed.keys,
        manualTopics = manualTopics.intersect(kw.keys),
        archivedTerms = if (removed.isEmpty()) archivedTerms else archivedTerms + removed,
        kwTime = kwTime.mapValues { it.value.withoutItalianStops() },
        searched = searched.withoutItalianStops(),
    )
}

internal fun Map<String, Double>.withoutItalianStops() = filterKeys { !italianStopWord(it, stored = true) }
