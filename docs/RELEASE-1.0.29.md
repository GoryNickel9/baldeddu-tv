# Baldeddu TV 1.0.29

Versione locale basata su `app-v1.0.28` (`eb8db37a`), con codice versione Android 23.

## Interventi

1. **Stabilità delle schermate** ([#523](https://github.com/biolend83/tubehaus/pull/523), `6c97032f`). Se un’attività in background fallisce, le altre possono proseguire e la finestra continua ad aggiornarsi. Quando si lascia la schermata, l’app annulla le attività associate. La scelta del profilo mostra gli errori di salvataggio. Se non riesce a leggere una cache, l’app può recuperare i dati. Un errore durante uno screenshot o lo spostamento dei download sblocca i comandi.
2. **Dettagli video** ([#542](https://github.com/biolend83/tubehaus/pull/542), `f8ce0e88`). Se la pagina del video non si carica, «Riprova» richiede nuovamente i dettagli senza riavviare la riproduzione. Chiudere il player o aprire un video annulla la richiesta precedente, anche quando si riapre lo stesso video. Restano attivi i filtri di Baldeddu TV sui suggerimenti.
3. **Server video alternativi** ([#540](https://github.com/biolend83/tubehaus/pull/540), `2b8b6303`). Per le richieste video idonee l’app usa solo i nodi indicati nell’URL di Google Video. Se il primo server è irraggiungibile o risponde con un errore 5xx, l’app prova il successivo. Dopo due secondi senza risposta può interrogarne un secondo in parallelo. Conserva l’intervallo di byte richiesto. Le richieste con intestazioni di autenticazione, cookie o host esplicito seguono il percorso originale.
4. **Telecomando TV** ([#549](https://github.com/biolend83/tubehaus/pull/549), `75cda7aa`). Le frecce verticali spostano il focus fuori dal campo di testo. Le frecce orizzontali muovono il cursore. La modifica copre anche i campi specifici di Baldeddu TV, tra cui categorie, statistiche e DeArrow.
5. **Cartella dei download** ([#559](https://github.com/biolend83/tubehaus/pull/559), `6de24aaa`). Se Android non riesce ad aprire il selettore di cartelle, l’app spiega perché la destinazione non può cambiare e conserva quella attuale.

Il server, il client web e la configurazione di deploy restano invariati. La lettura anticipata sul server (#529) resta disattivata.

## Validazione locale

| Ambiente | Risultato |
| --- | --- |
| Gradle su Windows | Build di debug riuscita. Android ha superato 290 test e ne ha saltato uno. Desktop ha superato 310 test e ne ha saltati due. |
| Java 21 su Linux | Superati 60 test, inclusi i controlli sui permessi saltati su Windows. |
| Android 16 offline | Superati sei test su emulatore, compresi il movimento fra campi in modalità TV, la modifica del nome dispositivo, la rotazione della Home e la diagnostica Media3. |
| Server | Superati 645 test Python su Linux. Windows ha superato tutti i 12 test sui proxy, inclusi i tre che Linux ha saltato per l’assenza di Caddy. |
| Web | Superati 79 test Node e il controllo rigoroso delle 807 chiavi di traduzione. |

I 22 test di rete usano server locali. Verificano anche le risposte parziali, gli errori 403 e 503, i ritardi, l’annullamento e le richieste con credenziali. La prima esecuzione Linux ha mostrato una dipendenza del test dall’ordine delle risposte. Ora il test coordina i due server simulati prima di verificare il caso di rifiuto. La prova Android dell’editor del nome usa lo stesso contesto di piattaforma della schermata reale.

I quattro test dei dettagli coprono il nuovo tentativo dopo un errore, la chiusura del player, la riapertura dello stesso video e un errore tardivo dopo il cambio di video. I test delle traduzioni verificano i messaggi dei selettori in tutte le lingue dell’app.

Restano da provare lo streaming su una rete reale, un telecomando fisico e un dispositivo Android privo di selettore di cartelle.
