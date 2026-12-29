"""Independent Italian topic anchors and title-only embeddings for ordinary videos."""

from research.goal90.offline_goal90_host import D, ROOT
from research.goal90.offline_goal90_qwen import CATEGORIES
from research.goal90.offline_goal90_cues import clean
from research.offline.offline_e5 import vectors
from sklearn.preprocessing import normalize
from scipy.special import softmax
from threadpoolctl import threadpool_limits
import re
import json
import numpy as np

# One line per family. No channel IDs, no video IDs, no observed scores.
CONCEPTS = """cani gatti animali domestici e cuccioli|veterinaria allevamento cavalli salute equina|fauna selvatica uccelli insetti mammiferi mare|natura ecologia biodiversità foreste ambiente e sostenibilità
giardino piante orto coltivazione|arredamento interni ristrutturazione casa|fai da te bricolage legno riparazioni domestiche|manutenzione pulizia pavimenti mobili
film cinema cortometraggi registi attori|cartoni animati storie animate fiabe episodi|serie televisive fiction streaming trailer recensioni|anime manga cinema di animazione
battute barzellette spettacoli comici stand up|sketch divertenti risate parodie satira politica|sfide scherzi divertimento meme video virali
cucina ricette preparazioni chef fornelli|dolci pasta pizza pane pasticceria|ristoranti street food prodotti alimentari vini
collezionisti giocattoli fumetti modellini|cultura pop fandom nostalgia anni ottanta novanta|supereroi cosplay action figure merchandising
divulgazione scientifica fisica astronomia esplorazione dello spazio|storia antica contemporanea archeologia civiltà imperi guerre del passato|geologia dinosauri genetica biologia evoluzione|matematica logica teoremi problemi scientifici e ingegneria
investimenti titoli azionari mercati trading borsa|economia imprese banche inflazione tassi e macroeconomia|risparmio finanziamenti pensioni fisco tasse|bitcoin criptovalute blockchain
lezioni corsi scuola didattica studenti università|imparare italiano inglese vocabolario grammatica lingue straniere|curiosità quiz cultura generale metodi di studio
fotografia obiettivi luce immagini fotoritocco sviluppo digitale|disegno illustrazione arte digitale pittura artisti musei|artigianato bambole modellismo lavoretti creativi miniature ricamo
genitori famiglia figli bambini maternità neonati|educazione dei bambini crescita adolescenza|relazioni amorose coppia marito moglie matrimonio
giochi da tavolo regolamento carte da gioco|scacchi dama tornei strategie mosse|giochi di ruolo dadi avventure fantasy miniature
carte collezionabili Pokémon pacchetti bustine|magic the gathering yugioh tornei tcg
intelligenza artificiale modelli linguistici chatbot e prompt|agenti automazione e strumenti generativi AI|reti neurali apprendimento automatico impatto della IA
lavoro carriera curriculum colloqui e assunzioni|stipendio contratti professioni dipendenti|imprenditori freelance organizzazione e produttività
vestiti moda sfilate stile accessori|bellezza trucco cosmetici capelli abbigliamento
auto moto motori meccanica manutenzione automobili|trasporti veicoli bici mobilità elettrica benzina
musica brani canzoni cantante album concerto musicale|strumenti musicali chitarra pianoforte|danza teatro musical balletti
poker texas hold em strategie tornei mani carte|casinò scommesse gioco d'azzardo
medicina clinica malattie diagnosi trattamento pazienti ospedali prevenzione|salute mentale psicologia emozioni ansia depressione|diete nutrizione alimentazione benessere salute
politica governo parlamento partiti elezioni|geopolitica conflitti paesi relazioni internazionali guerre in corso|cronaca attualità giornalismo società religione|diritto legge reati cittadinanza tribunali
calcio pallone squadra gol campionato|tennis basket sport competizioni olimpiadi|gran premio formula uno corse automobilistiche motociclismo gare|palestra allenamento esercizi fitness
tecnologia computer smartphone hardware dispositivi elettronici|informatica software programmi codice applicazioni sistemi operativi|rete internet sicurezza informatica privacy server
viaggi turismo itinerari destinazioni vacanze vita all'estero|geografia stati capitali mappe confini paesi e regioni|isole montagne continenti esplorazione luoghi mondo
videogiochi gameplay multiplayer console giochi elettronici|gaming videogame retrogaming videogiochi online speedrun""".splitlines()


def encode(rows):
    assert len(CONCEPTS) == 25
    groups = [row.split("|") + [CATEGORIES[i].split("|")[0]] for i, row in enumerate(CONCEPTS)]
    anchors = sum(groups, [])
    ids = np.repeat(np.arange(25), [len(r) for r in groups])
    titles = [r[0] for r in rows]
    authors = [r[1] for r in rows]
    unique = list(dict.fromkeys(authors))
    mapping = {r: j for j, r in enumerate(unique)}
    z = vectors([[v, ""] for v in anchors + unique + titles])
    assert np.isfinite(z).all()
    # Only the fixed topic definitions determine the common origin.
    z = normalize(z - z[: len(ids)].mean(axis=0))
    proto = z[: len(ids)]
    mean = normalize(np.stack([proto[ids == j].mean(axis=0) for j in range(25)]))
    out = {}
    for source, arr in [
        ("title", z[-len(rows) :]),
        ("author", z[len(ids) + np.array([mapping[v] for v in authors])]),
    ]:
        sim = arr @ proto.T
        out[source + "_max"] = np.column_stack([sim[:, ids == j].max(axis=1) for j in range(25)])
        out[source + "_avg"] = arr @ mean.T
        out[source + "_emb"] = arr
    return out


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        pool = json.loads((D / "public.json").read_bytes())
        assert len(pool) == 2000
        data = encode(pool)
        np.savez_compressed(D / "anchors.npz", **data)
        print("completed", len(pool))
