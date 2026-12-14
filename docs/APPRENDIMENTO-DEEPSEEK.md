# Categorie della Home e degli Shorts

Il catalogo va attivato per singolo account con i profili separati. La prima lettura del profilo dopo la pubblicazione azzera le preferenze, le esclusioni e i punteggi per parola in entrambi i formati. I canali nascosti, la lingua, la cronologia e i feedback sui video restano disponibili. Gli account privi di catalogo continuano a usare il sistema precedente.

## Cosa determina il punteggio

Il modello associa un video a una sottocategoria del catalogo. Il Raspberry calcola separatamente il punteggio della sottocategoria e quello della categoria madre.

1. La cronologia dà un contributo iniziale solo da tre video distinti in poi. Il valore è il minore tra 3 e 0,45 volte il logaritmo naturale di uno più il numero di video.
2. Una nuova visione vale da −0,5 a +0,5 secondo il tempo visto e le reazioni. Rivedere lo stesso video sostituisce il segnale precedente. Il peso dei segnali recenti cala del 3% al giorno. Ogni profilo conserva al massimo 2.000 segnali.
3. Per ordinare un candidato la sottocategoria pesa il 75% e la categoria il 25% della componente tematica. Restano attivi i segnali del canale, le quote della Home e le penalità per ripetizioni. Un candidato senza classificazione può ricevere una stima attenuata da parole associate allo stesso tema in almeno cinque esempi con coerenza dell’85%, oppure da un canale con almeno tre esempi e coerenza del 70%. Le stime non alimentano l’apprendimento.
4. Mettere in pausa una categoria sospende il suo contributo e quello delle sottocategorie. Ripristinare gli interessi azzera anche il contributo storico. Non cancella la classificazione dei video.

## Attività del Raspberry

Il servizio utente esegue un controllo ogni 15 minuti. Invia a DeepSeek solo i titoli e i nomi dei canali dei video nuovi in coda, con un indice temporaneo e la tassonomia condivisa. I titoli stessi possono rivelare interessi personali. La chiave resta sul Raspberry. La riproduzione non attende il modello.

La coda conserva fino a 500 elementi per formato. Ogni esecuzione elabora al massimo 50 video e 50 Shorts. La risposta 0 indica un video non classificabile. Il servizio non crea nuovi temi automaticamente. Le risposte valide entrano nella cache del formato e le nuove graduatorie le leggono dopo la pubblicazione. Se manca la connessione, rimane disponibile il catalogo precedente.

Il limite mensile di 5 USD copre il servizio di classificazione continua, non altre applicazioni che usano la stessa chiave. Il registro locale prenota un importo prudenziale prima di ogni chiamata e usa i token restituiti alle tariffe di punta del 14 dicembre 2026. Se una risposta manca, la prenotazione resta conteggiata. Ricontrollare le [tariffe DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/) prima di cambiare modello.

## Gestione

Eseguire gli script sul Raspberry in una cartella privata per account contenente i dati della prova e la sottocartella shorts con le sue classificazioni. Preparare il catalogo con `python3 topics_service.py ACCOUNT --prepare`. Dopo un backup del profilo, pubblicarlo con `python3 topics_service.py ACCOUNT --publish`. Il timer esegue `python3 topics_service.py ACCOUNT --tick`. Per fermare le richieste automatiche disattivare l’apprendimento o il timer. L’API non viene chiamata durante i test unitari.
