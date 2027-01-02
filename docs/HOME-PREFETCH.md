# Preparazione dei video della Home

Il server prepara i candidati solo per un account con pilota attivo, cronologia, apprendimento, Home personalizzata e anteprima abilitati. La preparazione usa il profilo esistente in sola lettura. Non genera aperture, impressioni o richieste valide per aumentare la percentuale del pilota.

1. Ogni 20 minuti il server consulta le fonti della Home. Alterna i risultati delle iscrizioni, dei canali affini, dei correlati, degli interessi e delle tendenze abilitate.
2. Quando le statistiche accettano secondi di riproduzione di video ordinari, il server può anticipare un altro ciclo. Attende almeno 5 minuti fra i cicli. Gli invii duplicati e gli Shorts non attivano questa preparazione.
3. Ogni risposta reale alimenta la coda in base alle posizioni restituite dal server. Hanno precedenza le posizioni 1–20, poi 21–40, le pubblicazioni recenti delle iscrizioni, le posizioni 41–120, la preparazione durante la visione e quella periodica. Un ID compare una sola volta nella coda e può salire di priorità. I lavori scadono dopo un’ora.
4. SQLite conserva fino a 50.000 esiti per 30 giorni. Un cambio di revisione del modello o delle etichette invalida gli esiti al riavvio del servizio. Il server legge solo gli ID candidati da un indice sostituito atomicamente. Se manca l’indice, se è illeggibile o se il segnale del servizio ha almeno 120 secondi, resta disponibile il calcolo precedente.
5. Il server osserva ogni 5 secondi il feed delle iscrizioni già disponibile. Cerca i video pubblicati nelle ultime 24 ore con durata nota superiore a tre minuti. Il momento di rilevamento dipende dal normale aggiornamento del feed.

## Esercizio sul Raspberry

Il programma `scripts/v7_prefetch.py` si installa accanto a `pilot/service.py` e riusa il trasporto, il registro API, il classificatore e il fallback esistenti. È necessario un solo processo attivo. Prima si distribuisce il server compatibile con entrambi i formati, poi si cambia il comando dell’unità di sistema. Per tornare al servizio precedente si ripristina il comando originale senza ripristinare una copia vecchia del registro API.

Il servizio riserva ciascuna richiesta prima della connessione, compresi i tentativi falliti. Il limite è 200 richieste in 24 ore mobili. Le ultime 45 sono riservate ai lavori urgenti. Il servizio raggruppa al massimo 40 ID e li classifica in blocchi da 20. Il server rinnova ogni 30 secondi il permesso di elaborare nuovi lavori, valido per 90 secondi. Una revoca esplicita svuota i lavori in sospeso. I processi V7 mantengono il limite di 1 GB per macchina.

## Avanzamento del pilota

Per passare dal 10% al 25% servono almeno 24 ore nella fase, 30 richieste Home distinte e 20 richieste in cui V7 ha contribuito all'ordinamento. La preparazione in background non conta come richiesta Home.

Se IONOS non risponde e il Raspberry completa la classificazione, il pilota conserva tempo e contatori. Se anche il Raspberry fallisce durante l'indisponibilità di IONOS, riparte il conteggio della fase corrente. Gli errori di recupero dei metadati o di scrittura restano nei log e il servizio attende cinque minuti prima di riprovare. A ogni passaggio di fase i contatori ripartono da zero.

## Misura

La tabella `first_block` di `pilot/cache.db` conserva per 30 giorni i conteggi delle prime 20 posizioni delle risposte reali. Il rapporto fra la somma di `ready` e la somma di `eligible` misura quante posizioni idonee avevano già una categoria nella cache al momento dell’ordinamento. Senza posizioni idonee la misura è indisponibile. Il client può riordinare i risultati. La disponibilità di una categoria non dimostra che V7 l’abbia utilizzata, che l’utente abbia visto il video o che la classificazione fosse corretta.
