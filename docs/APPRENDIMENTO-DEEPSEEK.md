# Categorie della Home e degli Shorts

Il catalogo va attivato per singolo account con i profili separati. La prima lettura del profilo dopo la pubblicazione azzera le preferenze, le esclusioni e i punteggi per parola in entrambi i formati. I canali nascosti, la lingua, la cronologia e i feedback sui video restano disponibili. Gli account privi di catalogo continuano a usare il sistema precedente.

## Cosa determina il punteggio

Il Raspberry consulta prima le classificazioni salvate. Per i contenuti sconosciuti cerca una sottocategoria con il modello locale. Se gli indizi sono insufficienti o discordanti, delega il caso a DeepSeek. Il Raspberry calcola separatamente il punteggio della sottocategoria e quello della categoria madre.

1. La cronologia dà un contributo iniziale solo da tre video distinti in poi. Il valore è il minore tra 3 e 0,45 volte il logaritmo naturale di uno più il numero di video.
2. Una nuova visione vale da −0,5 a +0,5 secondo il tempo visto e le reazioni. Rivedere lo stesso video sostituisce il segnale precedente. Il peso dei segnali recenti cala del 3% al giorno. Ogni profilo conserva al massimo 2.000 segnali.
3. Per ordinare un candidato la sottocategoria pesa il 75% e la categoria il 25% della componente tematica. Restano attivi i segnali del canale, le quote della Home e le penalità per ripetizioni. Un candidato senza classificazione può ricevere una stima attenuata da parole associate allo stesso tema in almeno cinque esempi con coerenza dell’85%, oppure da un canale con almeno tre esempi e coerenza del 70%. Le stime non alimentano l’apprendimento.
4. Mettere in pausa una categoria sospende il suo contributo e quello delle sottocategorie. Ripristinare gli interessi azzera anche il contributo storico. Non cancella la classificazione dei video.

## Attività del Raspberry

Il servizio utente esegue un controllo ogni 15 minuti. Invia a DeepSeek solo i titoli e i nomi dei canali dei casi ambigui e delle voci da riesaminare, con un indice temporaneo e la tassonomia condivisa. I titoli stessi possono rivelare interessi personali. La chiave resta sul Raspberry. La riproduzione non attende il modello.

La coda conserva fino a 500 elementi per formato. Ogni esecuzione elabora al massimo 50 video e 50 Shorts. La risposta 0 indica un video non classificabile. Il servizio rilegge la cronologia prima di ogni invio. Richiede il consenso esplicito, la Home e l’apprendimento attivi, profili separati e almeno una voce idonea nella cronologia dello stesso account. Esclude Music. Se si svuota la cronologia il server sospende l’uso del catalogo. Le risposte valide entrano nella cache del formato e le nuove graduatorie le leggono dopo la pubblicazione. Se manca la connessione, rimane disponibile il catalogo precedente.

## Classificazione locale

Il Raspberry costruisce regole separate per video e Shorts dalle etichette del campione storico, escludendo gli ID attribuiti solo a YouTube Music. Le previsioni locali non diventano esempi di addestramento. Titoli e canali identici contano una volta. Si considerano parole, coppie di parole adiacenti, canali e coppie canale-parola. Una regola richiede almeno tre esempi concordi e il 75% di accordo. Per decidere con le sole regole servono più tipi di indizio, almeno una regola con quattro esempi e il 90% di accordo, e nessuna regola contraria. Il solo canale non basta.

Il server usa subito la previsione locale per il filtro e per l’ordinamento, con peso tematico del 90%. Per i candidati ambigui continua a usare indizi attenuati in attesa del ciclo remoto. Il servizio ripete il controllo locale prima di inviare le voci in coda e prima di classificare la cronologia. Anche a budget esaurito può salvare le decisioni locali. La scoperta di nuovi argomenti resta affidata a DeepSeek.

Copiare `server/parts/topic_local.py` e `scripts/topics_train.py` accanto a `topics_service.py` sul Raspberry. Nella cartella privata, con il timer sospeso e una copia del catalogo, eseguire `python3 topics_train.py --evaluate` per confrontare le previsioni con le etichette storiche in cinque gruppi disgiunti per titolo. Poi eseguire `python3 topics_service.py ACCOUNT --train --publish` e riattivare il timer. Il servizio ricalcola le regole quando cambia il campione iniziale o l’insieme delle nuove visioni confermate da DeepSeek ancora in cronologia. Le regole basate sulla cronologia restano separate dal modello statistico.

## TF-IDF e regressione logistica

Con `linearOptIn` attivo il Raspberry conserva in `topics.examples.json` fino a 20.000 esempi recenti per formato oltre al campione iniziale. Registra ID, titolo e canale ripuliti e codice assegnato da DeepSeek anche per i candidati ignorati. Esclude le risposte senza etichetta e le proprie previsioni. Questi esempi rimangono nella cartella privata del servizio e non aggiungono preferenze, visualizzazioni o punteggi. La cancellazione della coda dopo 24 ore non elimina il corpus di addestramento.

Per ogni formato, il servizio addestra una regressione logistica uno contro tutti su caratteristiche TF-IDF binarie normalizzate in norma L2. Usa parole, coppie di parole e nomi di canali. Limita il vocabolario a 12.000 elementi presenti in almeno due documenti. Se il modello contraddice una regola o il punteggio è debole, il Raspberry lascia la decisione a DeepSeek. Può decidere anche dove le regole da sole si astengono se almeno due indizi concordano, quattro per gli Shorts, e il distacco dalla seconda ipotesi supera la soglia del formato. Per i video verifica anche il punteggio senza il canale.

Il servizio ripete l’addestramento dopo 200 nuovi esempi etichettati. Confronta il sistema precedente e quello nuovo in cinque gruppi disgiunti per titolo normalizzato. Ogni previsione di verifica usa un modello addestrato sugli altri quattro gruppi. Per abilitare il modello di un formato servono almeno 100 decisioni locali e una concordanza con DeepSeek almeno pari sia alle regole sullo stesso campione sia al riferimento storico di 804/885 per i video o 236/254 per gli Shorts. La verifica misura la concordanza tra le decisioni prese, non la correttezza semantica dei suggerimenti futuri. Se la verifica fallisce, restano le regole e il ricorso a DeepSeek.

Per installare il trainer copiare anche `scripts/topics_linear.py` accanto al servizio e installare `scikit-learn==1.6.1` in un ambiente Python 3.13 privato denominato `hybrid-env`. Il servizio invoca il trainer solo dopo il consenso e il controllo della cronologia. Per la verifica manuale eseguire `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 hybrid-env/bin/python -B topics_linear.py` su una copia privata del corpus e del catalogo. Il file `topics.linear.json` include coefficienti a 32 bit, vocabolario, metriche e proprietario. Il server controlla l’impronta SHA-256 prima di usarlo e non richiede scikit-learn.

## Candidati ed esclusioni per account

Il proprietario può autorizzare separatamente la classificazione dei suggerimenti. Con `preview: true` nel catalogo privato, il server accoda anche titoli e canali dei candidati ambigui ancora da vedere nella Home, negli Shorts e nei correlati. Ogni coda conserva fino a 500 candidati per formato. Dopo 24 ore il servizio ignora le voci e il prossimo aggiornamento della coda le elimina. I dati dei correlati vengono filtrati dopo la lettura della cache condivisa.

Il servizio elabora prima la cronologia, poi fino a 50 candidati per formato ogni 15 minuti. Una prima visualizzazione della pagina può precedere la classificazione. Nel frattempo il server usa gli indizi locali. Le ultime 20.000 classificazioni preventive per formato restano nel catalogo privato. Un suggerimento da solo non modifica il profilo. Se il video entra in cronologia, il servizio riusa la classificazione. Quando il registro mensile raggiunge 4 USD, il servizio sospende le chiamate preventive per lasciare almeno 1 USD alle altre operazioni nel limite complessivo di 5 USD.

Il campo `excluded` contiene i codici delle sottocategorie escluse. Le loro visualizzazioni non contribuiscono neppure alla categoria madre. Il filtro vale anche dopo un azzeramento delle preferenze. Per i candidati ancora sconosciuti usa gli indizi del titolo, con possibili falsi positivi e negativi. Ricerca e pagina Iscrizioni restano accessibili. Il campo `musicOnly` identifica le voci storiche attribuibili solo a YouTube Music nel Takeout originale.

## Nuove categorie

Una volta per settimana ISO e per formato, il servizio può riesaminare fino a 250 voci senza tema ancora presenti nella cronologia. Salta un campione identico all’ultimo esaminato. DeepSeek propone fino a sei gruppi e verifica le proposte in una seconda chiamata. Il server accetta solo gli indici confermati in entrambe le risposte.

Una sottocategoria richiede almeno cinque video di almeno due canali. Una categoria nuova richiede almeno due nuove sottocategorie e tre canali complessivi. Video e Shorts condividono i nomi ma raccolgono prove e punteggi separati. Il catalogo cresce fino a 45 categorie e 250 sottocategorie. Le soglie limitano gli errori ma il modello può ancora confondere temi affini.

Il registro privato `reviews.json` riserva la settimana anche in caso di errore. Il limite mensile di 5 USD copre la classificazione continua e la ricerca di nuovi temi, non altre applicazioni che usano la stessa chiave. Il registro locale prenota un importo prudenziale prima di ogni chiamata e usa i token restituiti alle tariffe di punta del 14 dicembre 2026. Se una risposta manca, la prenotazione resta conteggiata. Ricontrollare le [tariffe DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/) prima di cambiare modello.

## Gestione

Eseguire gli script sul Raspberry in una cartella privata per account contenente i dati della prova e la sottocartella shorts con le sue classificazioni. Preparare il catalogo con `python3 topics_service.py ACCOUNT --prepare`. Dopo un backup del profilo, pubblicarlo con `python3 topics_service.py ACCOUNT --publish`. Copiare anche `topics_discovery.py` accanto al servizio. Solo dopo il consenso, salvare nel file privato `consent` il nome esatto dell’account autorizzato. Rimuoverlo per interrompere gli invii. Il timer esegue `python3 topics_service.py ACCOUNT --tick`. Per fermare le richieste automatiche disattivare l’apprendimento o il timer. L’API non viene chiamata durante i test unitari.
