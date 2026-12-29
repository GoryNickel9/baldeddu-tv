"""Taxonomy cues only. No channel names or identifiers. Runs in Raspberry lab."""

from research.goal90.offline_goal90_host import D
from research.goal90.offline_goal90_qwen import CATEGORIES
import json
import re
import unicodedata
import numpy as np

# Each expression is anchored to the beginning of a word. International variants
# also cover translated titles and common English technical vocabulary.
CUES = [
    r"animali?|natur[ae]|animal|wildlife|selvatic|fauna|biodivers|can[ei]\b|gatt|dog[s]?\b|cat[s]?\b|cucciol|zoolog|lup[oi]|uccell|rettil|predator|pesci|felin|serpent|insett|acquari|squal|pet[s]?\b|veterinar|ambiental|ecosistem|climatic|sostenibil|inquinament|foreste|ecologi",
    r"bricolage|casa|casaling|fai da te|diy|arred|giardin|ortic|orto|piante|potatur|coltiv|home decor|interior|ristruttur|falegnam|restaur|mobili|pulizi|idraulic|edilizi|manutenzion",
    r"cinema|cinematograf|film|serie tv|tv series|episod|netflix|trailer|teaser|movie|anime|manga|recap|stagione|doppiagg|attor|attric|regist[ai]|hollywood|cortometr|colonna sonora|saga|horror|documentar|pellicol|fiction|scena|spoiler|sitcom|telenovela|cartoni animati",
    r"comici|comicita|commedia|comedy|sketch|parodi|satir|stand up|cabaret|meme|scherz|prank|barzellett|umorism|risate|ridere|divertent|funny|challenge|sfida|battute|fail|assurdi",
    r"cucin|gastronom|food|cooking|ricett|recipe|chef|pranz|cen[ae]|dolc[ei]|mangi|ristorant|impast|pizz[ae]|pizzaio|pasta|gnocchi|risott|riso|pane|focacci|tort[ae]|carne|gelat|nutella|panin|patat|sals[ae]|parmigian|birr[ae]|vino|vini|cocktail|tradizione culinaria|friggitr|biscott|pasticcer|cioccolat",
    r"pop cultur|cultura pop|fumett|comics|collezion|giocattol|toy[s]?|action figure|merchandis|cosplay|nostalgi|anni 90|anni 80|fandom|nerd|lego|transformers|supereroi",
    r"scienz|scientific|science|scientist|fisic[ao]|astronom|cosmolog|universo|pianet|astrofisic|quantistic|spazio|chimic|genetic|biologi|dinosaur|evoluzion|geologi|vulcan|terremot|matematic|ingegner|esperiment|divulg|stori[ac]|history|histor|medioev|archeolog|antich|impero|battaglia|romani|egizi|seconda guerra|prima guerra|rinasciment|filosofi",
    r"econom|finanz|invest|borsa|stock|mercati|trading|azion[ie]|fondo|etf|banche|banca|risparmi|mutu[oi]|pension|patrimoni|soldi|denaro|inflazion|crypto|cripto|bitcoin|blockchain|fiscal|fisco|tasse|tribut|impost[ae]|partita iva|business|imprese|bilanci|pil\b|prezz[io]|tassi|debito|immobiliar",
    r"scuol|esame|esami|liceo|universit|istruzion|student|didattic|professor|maturita|insegn|impara|learn|lesson|lezion|corso|lingua|inglese|francese|spagnolo|tedesco|grammatic|english|italian[oa] per|in italian|italian language|vocab|parlare|studiare|metodo di studio|curiosita|cultura generale|quiz",
    r"fotograf|photograph|fotoritocc|fotocamer|obiettiv[oi]|reflex|mirrorless|lightroom|photoshop|canon|nikon|fuji|camera|lens|photo|disegn|arte|artistic|pittur|dipin|illustr|drawing|painting|acquerell|pennell|ritratt|scultur|modellism|artigian|uncinett|creativ|grafic[ao]|galler[yi]|museo|stampa 3d",
    r"genitor|famigli|parenting|mamm[ae]|papa|bambin|bimb|figli|neonat|gravidanz|allattament|adolescen|materni|coppia|relazion[ei] di coppia|fidanzat|amore|matrimoni|marito|moglie|fratell|sorell|educare|bab[yi]|family|infanzia|separazione",
    r"scacch|chess|gambett|scaccomatt|partita a dama|dama|gioco da tavolo|giochi da tavolo|board ?game|wargame|puzzle|rompicapo|dungeons|d d\b|gdr|tabletop|roleplaying|gioco di ruolo|giochi di ruolo|giochi di carte|carte da gioco|sudoku|strategia da tavolo",
    r"tcg|pokemon|pokémon|yugioh|yu gi oh|magic the gathering|mtg|carte collezionabili|booster|spacchett|pacchett[io]|bustin[ae]|charizard|lorcana",
    r"intelligenza artificiale|artificial intelligence|ai\b|ia\b|chatgpt|openai|gpt|claude|gemini|llama|deepseek|copilot|agent[ei] ai|midjourney|llm|machine learning|deep learning|reti neurali|prompt|automazion|generativ|modelli linguistici|chatbot|robotica",
    r"lavor[oi]|carriera|cv\b|curriculum|recruit|stipend|assunz|colloqui[oi]|freelanc|imprenditor|produttivita|organizzarsi|motivazion|gestione del tempo|contratt[oi] di lavoro|mestiere|profession[ie]|disoccup|job[s]?|career",
    r"moda|fashion|stile|outfit|abbigliament|vestit|guardaroba|scarpe|sneaker|tendenz|trucco|make ?up|beauty|cosmet|skincare|capelli|acconciatur|bellezza|borse|profum|sfilat|gioiell|unghie",
    r"motor[ei]|auto\b|automobil|moto\b|motocicl|scooter|veicol|macchin[ae]|car[s]?\b|guidare|benzina|diesel|carburant|elettric[ao]|ibride|tesla|volkswagen|fiat|bmw|mercedes|toyota|suv|mobilita|trasport|biciclett|ciclism|bici|camion|meccanic|pneumatic",
    r"music|concert|song|canzon|cantant|cantautor|cantare|album|playlist|live at|official video|videoclip|video ufficiale|official audio|strumental|remix|karaoke|cover|lyrics|reggaeton|pianoforte|guitar|chitarra|violino|jazz|ballo|danza|teatro|musical|ballet",
    r"poker|texas hold|omaha|gto\b|cash game|all in|casin[oò]|scommess|azzardo|betting|blackjack|roulette|slot machine|lotteria|gratta e vinci",
    r"salute|health|benessere|medic|clinica|malatti|sintom|patologi|diagnos|terapi|prevenzion|pazient|dolor|tumor|cancro|chirurg|ospedal|farmac|dottor|psicolog|psichiat|mental|ansia|depression|stress|disturb|autostima|narcisis|alimentazion|nutrizion|dieta|dimagri|diabet|vitamin|sonno|cervello",
    r"societ|sociale|attualita|politic|notizi|news|cronaca|giornal|telegiornal|tg\b|geopolitic|internazional|diritt|legge|giuridic|avvocat|giustizia|reato|tribunal|costituzion|parlament|elezion|president|ministr|govern|senato|congresso|partit[oi] politic|guerra|ucrain|russia|israel|palestin|gaza|trump|meloni|salvini|protest|europa|immigrazion|mafia|religion|vaticano|chiesa|cattolic",
    r"sport|calcio|campionat|partit[ae]|gol\b|goal|squadra|tifos|champions|serie a|serie b|mondiali|juventus|inter\b|milan\b|napoli|basket|tennis|sinner|pallavolo|fitness|palestra|workout|allenament|bodybuilding|maratona|running|atletica|olimpi|formula 1|f1\b|motogp|gran premio|motorsport|gara\b|boxe|mma\b|karate|rugby|football|soccer",
    r"tecnologi|tech|hardware|software|computer|pc\b|notebook|laptop|smartphone|android|iphone|apple|samsung|windows|linux|nvidia|gpu|cpu|amd\b|intel|server|internet|informatica|cyber|password|hacker|privacy|programmazion|coding|python|javascript|app\b|gadget|recensione tech|wifi|cloud|console|tablet|elettronica|stampant",
    r"viagg|geograf|travel|touris|turism|turist|vacanz|destinazion|itinerari|visitare|hotel|vlog|camper|all estero|vivere in|trasferirsi|esplorar|tour\b|avventur|aeroport|volo\b|capitali|confini|mapp[ae]|trekking|cammino|spiagg|borg[oh]|cosa vedere|luoghi",
    r"videogioc|videogame|video game|gameplay|gaming|gamer|minecraft|fortnite|roblox|gta\b|nintendo|xbox|ps[345]|playstation|steam|retrogam|speedrun|multiplayer|fps\b|rpg\b|walkthrough|let s play|game\b|games\b|esport|valorant|warzone|call of duty|fifa|league of legends|zelda",
]


def clean(text):
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    text = unicodedata.normalize("NFKD", text).casefold()
    return re.sub("[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c)))


def features(rows, names):
    assert [c.split("|")[0] for c in CATEGORIES[:-1]] == list(names)
    pats = [re.compile(r"\b(?:" + rule + r")") for rule in CUES]
    assert len(pats) == len(names)
    result = []
    for field in [0, 1]:
        a = np.array(
            [
                [len(pat.findall(cleaned)) for pat in pats]
                for cleaned in (clean(r[field]) for r in rows)
            ],
            dtype=float,
        )
        result.append(a)
    return result


if __name__ == "__main__":
    d = np.load(D / "signals.npz")
    title, author = features(json.loads((D / "public.json").read_bytes()), d["names"])
    print("matches", (title.max(1) > 0).sum(), (author.max(1) > 0).sum())
