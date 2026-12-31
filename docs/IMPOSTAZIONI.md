# Impostazioni di Baldeddu TV

## Come funziona la sincronizzazione

1. Accedi con lo stesso account sul web e nell’app Android collegata al server. Sul telefono usa il profilo principale. La modalità ospite e i server senza account non condividono le preferenze.
2. Il primo dispositivo imposta i valori iniziali. Gli altri ricevono le scelte già presenti e aggiungono quelle mancanti. Se due dispositivi modificano opzioni diverse, il server conserva entrambe. Per la stessa opzione prevale l’ultima modifica ricevuta.
3. Le modifiche partono dopo una breve pausa. Con l’app e la scheda aperte il controllo periodico avviene ogni minuto. Il browser controlla anche quando torni sulla scheda. Se sei offline, le modifiche locali restano sul dispositivo fino al prossimo scambio riuscito.
4. Per escludere un dispositivo disattiva **Impostazioni → I tuoi dati → Account e sincronizzazione → Sincronizza impostazioni**. Quando lo riattivi, il dispositivo riprende le preferenze dell’account. La libreria continua a sincronizzarsi separatamente.

## Barra della Home

1. Crea i gruppi nelle **Iscrizioni** e scegli i canali da includere. Sul web puoi aprire **Gestisci gruppi** anche dalla barra della Home. Un canale può appartenere a più gruppi.
2. In Home, dopo **Tutti**, trovi una scheda per gruppo. Seguono **Caricati di recente**, **Nuovi per te** e **Scopri**. La modalità tranquilla sul web mostra direttamente le iscrizioni.
3. Seleziona un gruppo per limitare la Home ai video di quei canali. Il filtro dei video già visti rimane attivo. I gruppi non cambiano il peso dei canali nei consigli.
4. Sul web la griglia mostra fino a quattro video per riga. In **Tutti** gli Shorts, se attivi, seguono la seconda riga o l’ultimo video se le righe sono meno di due. Da 1200 pixel di larghezza il menu laterale si apre a fianco della Home e il browser ricorda se lo richiudi.
5. La Home mostra al massimo quattro Shorts dopo aver escluso quelli già visti o bloccati. Apri **Shorts** per vedere il feed completo. Sui telefoni Android con finestra sotto i 600 dp, l’anteprima segue i primi due video. Da 600 dp l’app usa la griglia e può mostrare prima il saluto e gli interessi.

## Video già visti

La Home, le righe Shorts e i suggerimenti automatici escludono sempre i video già visti. Il filtro vale anche per le dirette già in cronologia e per la scelta del prossimo video suggerito. Puoi riaprire un video dalla cronologia, da una playlist, dalla coda o da un link.

1. Un video segnato come visto o riprodotto per almeno il 93% conta come visto. Se manca una durata valida, fa fede la cronologia, compresa quella importata da Google Takeout.
2. Una posizione di ripresa parziale prevale sulla sola presenza in cronologia. **Continua a guardare** esclude gli Shorts riconosciuti e i brani di YouTube Music. Un video già presente resta visibile all’80% ed esce appena superi questa soglia. Puoi riaprirlo dalla cronologia e riprendere dalla posizione salvata. Il sistema di raccomandazione può escludere prima altri video quasi terminati.
3. La ricerca diretta e le Iscrizioni mantengono i video già visti e mostrano il tag **Guardato**. Il tag compare anche sulla pagina del canale. I suggerimenti restano filtrati.
4. Per far tornare un video tra i candidati, scegli **Segna come non visto**. Il server comunica la modifica agli altri dispositivi alla sincronizzazione della libreria. Senza connessione l’app usa i dati locali.

## Statistiche → Algoritmo → Consigli in Home

La misurazione uniforme inizia con il web aggiornato e Android 1.0.14. Per confrontare due dispositivi, accedi allo stesso account e abilita le statistiche. Le vecchie versioni alimentano solo i totali generali. Non è possibile ricostruire le posizioni o le fonti mancanti del passato.

1. Un’apparizione richiede almeno il 50% della scheda visibile per un secondo continuo con la finestra attiva. Un tocco prima della soglia può avviare la riproduzione, ma non crea un’apparizione né un’apertura attribuita.
2. La prima apparizione ricevuta dal server apre una finestra di 20 minuti per account, video e sezione. Altre apparizioni nello stesso intervallo non prolungano la finestra. Dopo 20 minuti una nuova apparizione conta come ripetizione se ce n’è una precedente nelle ultime 48 ore. L’ordine di ricezione può differire da quello di visualizzazione quando la rete è lenta.
3. Il report separa Tutti, Nuovi per te, Caricati di recente, Scopri, gruppi e riga Shorts della Home. I gruppi condividono una categoria senza trasmettere il nome. La posizione parte da uno nella lista o riga. La fonte indica da dove arriva il video, anche quando la scheda ha un altro nome. Se manca, resta sconosciuta. La sigla v1 identifica la prima versione misurata.
4. La prima apparizione determina giorno, dispositivo, piattaforma, fonte e posizione. Se dopo cinque minuti apri sul telefono la stessa proposta vista sul PC nella stessa sezione, il report dei consigli attribuisce l’apertura al PC. Il tempo generale per dispositivo continua a indicare il telefono. L’apertura conta una sola volta nella finestra. Il tempo attribuito include i secondi di riproduzione collegati alle aperture, senza sommarli di nuovo alla panoramica. Una nuova scheda del browser non eredita il collegamento.
5. Ospiti, incognito e raccolta sospesa restano esclusi. Le nuove apparizioni usano un’impronta SHA-256 del video legata all’account e un codice casuale per il collegamento. Il server elimina i riferimenti al primo accesso alle statistiche dopo 48 ore o alla sospensione. Restano gli aggregati. Il registro di personalizzazione e i pesi dei consigli rimangono separati.

Per valutare la copertura, controlla **Fonte sconosciuta** dopo sette giorni di attività. L’obiettivo è meno del 5%. Gli elementi già in cache possono avere una fonte sconosciuta fino all’aggiornamento della Home.

## Ridurre le ripetizioni nei consigli

Con **Riduci i video mostrati e ignorati**, apprendimento, Home personalizzata e statistiche attivi, il server usa le apparizioni misurate dal web aggiornato e da Android 1.0.14 o successivi. La regola riguarda i consigli automatici di Tutti, Nuovi per te e la riga Shorts. Non modifica ricerca, gruppi, Iscrizioni, Guarda più tardi, Continua a guardare o le dirette.

| Apparizioni senza apertura | Effetto sul singolo contenuto |
|---|---|
| Una | Nessuna penalità |
| Almeno due negli ultimi 14 giorni | Il punteggio diminuisce del 30% del suo valore assoluto |
| Tre in 24 ore | Escluso per 24 ore |
| Cinque in 7 giorni | Escluso per 72 ore |
| Otto in 14 giorni | Escluso per 14 giorni |

Si applica la pausa più lunga raggiunta. La pausa parte dall’apparizione che fa scattare la soglia e dura fino alla scadenza, anche quando le prime apparizioni escono dalla finestra di conteggio. Dopo la scadenza rimane la riduzione del punteggio se ci sono ancora almeno due apparizioni recenti. L’apertura collegata alla proposta cancella la serie precedente. I normali filtri sui video visti restano attivi.

Per il filtro, lo stesso contenuto conta al massimo una volta ogni 20 minuti anche passando da Tutti a Nuovi per te o cambiando dispositivo. Video e Shorts hanno serie separate. Il server conserva per 14 giorni un’impronta distinta per formato, l’istante dell’apparizione e la scadenza. Elimina le voci scadute al successivo accesso ai dati. Sospendere la raccolta, disattivare la riduzione o azzerare le esposizioni cancella queste serie. I riferimenti alle singole aperture delle statistiche continuano a scadere dopo 48 ore.

Il conteggio parte con l’aggiornamento. Le statistiche precedenti non vengono convertite. I risultati già in cache possono restare visibili fino al prossimo caricamento. Se la raccolta è disattivata, il profilo può ancora usare il precedente contatore di personalizzazione. Il motore locale di emergenza non applica le nuove sospensioni.

## Sotto il video sui tablet Android

Apri **Impostazioni → Contenuti e pause**. Nella sezione **Modalità immersiva**, la scelta **Sotto il video** vale anche con il tablet in orizzontale.

1. **Tutto** mostra le voci attive sotto il video. Puoi nascondere singolarmente il titolo, i dati del canale e i pulsanti. Se lo spazio è ridotto, scorri i dettagli lasciando il video in vista.
2. **Solo il titolo** lascia il titolo sotto il video. Nel layout a due colonne puoi aprire **Dettagli** nel pannello laterale.
3. **Solo il player** nasconde le informazioni sotto il video e la scheda **Dettagli**. Le preferenze per i correlati e i commenti restano indipendenti.

## Playlist e Correlati nel player

Per rimuovere un video dalla playlist aperta, usa il cestino accanto al titolo sul web o la **×** su Android. Se rimuovi il video che stai guardando, la riproduzione continua. La modifica vale solo per la lista aperta. In **Video piaciuti** togli anche il Mi piace.

Puoi modificare **Guarda più tardi**, i video che ti piacciono e le playlist che hai creato. Per saltare un video solo durante questa sessione, usa il comando per rimuoverlo dalla coda su Android.

Sul web, **Correlati** mostra al massimo 50 video per ogni video aperto, anche se continui a scorrere. Il limite non si applica alle playlist o all'app Android.

## Iscrizioni, playlist e dirette

1. In **Iscrizioni**, se hai creato gruppi, **Senza gruppo** raccoglie i canali che non hai ancora assegnato.
2. Per importare una playlist, salva un collegamento video per riga in un file TXT. Il nome del file diventa il titolo. Usa **Video piaciuti.txt** o **Guarda più tardi.txt** per le due raccolte personali.
3. Un nuovo import aggiorna la playlist con lo stesso identificativo. Senza identificativo, serve un unico elenco omonimo con almeno un video in comune. Le copie identiche vengono ignorate. Ogni playlist conserva fino a 5.000 video.
4. Sul web apri **Chat dal vivo** o **Replay della chat** per leggere i messaggi disponibili. Chiudi il pannello per interrompere le richieste. Se hai nascosto i commenti, anche la chat rimane nascosta.
5. Su Android i download interrotti dalla chiusura dell’app ripartono dall’inizio alla riapertura. Se li hai avviati su una rete senza limiti di consumo, attendono una rete dello stesso tipo. Un download annullato manualmente resta annullato.

## Segnalare un segmento a SponsorBlock

1. Sul web apri lo **scudo con la i**, subito a sinistra di **Riproduzione automatica**. Attiva SponsorBlock e scegli **Segnala segmento**. Su Android tocca **SponsorBlock** tra i comandi del video.
2. Scegli la categoria e inserisci inizio e fine in secondi. **Qui** copia la posizione del player. Sul web puoi anche premere lo scudo con il triangolo quando inizia il segmento e quello con il quadrato quando finisce. Sugli schermi stretti trovi gli stessi comandi nel pannello.
3. Usa **Anteprima** per rivedere il tratto e correggi i tempi se necessario. Controlla le [linee guida di SponsorBlock](https://wiki.sponsor.ajay.app/w/Guidelines).
4. Conferma l’invio per condividere il segmento con la comunità. Per segnalarne un altro, riapri il pannello.

Nel pannello web puoi aggiornare l’elenco, raggiungere un segmento, nasconderlo per la riproduzione corrente e votarlo. La rotella apre le categorie. Per ciascuna puoi scegliere il salto automatico, il pulsante manuale o nessun intervento. Se disattivi SponsorBlock per il canale, la scelta resta nel browser.

La ricerca dei segmenti usa i primi quattro caratteri dell’hash dell’ID video. Quando confermi una segnalazione, l’app invia direttamente a SponsorBlock l’ID completo del video, la durata, i tempi, la categoria, la versione del client e un identificativo casuale conservato nel browser o nell’app. Le segnalazioni sono pubbliche. Confermando un voto invii il voto, l’ID del segmento e il tuo identificativo casuale. Voti e segnalazioni sono disattivati in incognito e durante le dirette.

## Menu del profilo sul web

Fai clic su **Cronologia**, **Gestisci iscrizioni** o **Impostazioni** per aprirle nella scheda corrente. Premi la rotella del mouse sul collegamento per aprirlo in una nuova scheda.

## Home e Iscrizioni

**Iscrizioni → Tutti** e i gruppi escludono gli Shorts anche quando sono attivi nella Home. I video brevi in formato normale restano visibili.

Su Android le dirette in corso compaiono in alto. Per gli altri video l’app usa la data di pubblicazione del feed RSS. Se il feed di un canale non risponde, l’app prova la sua scheda **Video** e stima la data da indicazioni come «23 ore fa». A parità di data alterna i canali. I video senza data compaiono in fondo, anch’essi alternati per canale.

1. **Home solo ricerca** sostituisce le righe della Home con la ricerca. Le scelte sulle righe restano salvate.
2. **Solo i miei gruppi in Iscrizioni** nasconde Tutti quando esiste almeno un gruppo. Se il gruppo scelto scompare, si apre il primo disponibile. Entrambe le preferenze seguono la sincronizzazione dell’account.
3. Sul web, in **Contenuti e pause**, puoi nascondere la campanella o mostrare solo i canali in Iscrizioni. Queste due scelte restano nel browser.
4. Su Android le notifiche dei video e delle dirette usano le preferenze delle miniature al momento dell’invio. Se DeArrow è attivo, una sostituzione assente o troppo lenta lascia la notifica senza immagine. Le notifiche già consegnate conservano il loro aspetto.

## Impostazioni su web e Android

Se l’app si chiude mentre consulti le Iscrizioni, riaprila e scegli **Impostazioni → Informazioni → Copia registro errori**. Il registro include gli errori della sessione e l’ultimo rapporto di arresto salvato sul dispositivo, anche se hai già chiuso l’avviso. Controlla la data del rapporto prima di condividerlo. Su Android 11 o successivo l’app cerca anche la chiusura anomala più recente tra le ultime dieci chiusure degli ultimi sette giorni. Il sistema può indicare il motivo senza fornire dettagli sul punto del codice.

Su Android usa **Cerca nelle impostazioni** per trovare un’opzione in tutte le categorie. In **Aspetto → Generale** trovi lingua, tema, dimensioni del testo e animazione iniziale. **Schede** regola le liste, gli angoli e i suggerimenti accanto al lettore. **Navigazione** regola la visibilità degli Shorts, le barre e i collegamenti. La regione segue la lingua dell’app. Italiano usa IT, inglese US e portoghese PT. Per il cinese semplificato la regione è HK e per quello tradizionale TW. **Audio** e **Sottotitoli** hanno ciascuno una propria pagina. Per controllare la versione installata apri **Informazioni**.

**Aspetto Home** raccoglie la schermata iniziale, il saluto e le righe visibili. **Contenuti** raccoglie le fonti. La Home mirata esclude le tendenze dalla vista Tutti. In **Consigli personalizzati** scegli come usare la tua attività. In **I tuoi dati → Personalizzazione** puoi aprire separatamente **Composizione della Home**, **Lingua e suggerimenti**, **I miei interessi** e **Ripristina preferenze**. In fondo trovi **Gestione dati**. Le opzioni di personalizzazione dipendono dalle funzioni attive per il profilo.

### Interessi dei video

In **I tuoi dati → Personalizzazione → I miei interessi** puoi escludere un argomento con **Elimina**. Per i video, il filtro agisce sui nuovi segnali, sui punteggi precedenti e sulla cronologia importata. Un elenco condiviso tra app e server riconosce le forme dei verbi più comuni in italiano e inglese, anche con pronomi come in «dimmelo», e nomi generici come «amiche» e «figlio». Una frase specifica come «amici di scuola» resta disponibile. Il filtro considera le parole intere e non distingue tutti i significati possibili. Se un termine coincide con una forma verbale, puoi aggiungerlo a mano. Il profilo Shorts rimane indipendente.

### Come cambiano gli interessi Shorts

Tra il 20% e l’80% di visione, ogni tag guadagna da 0 a 0,50 punti in modo lineare. A metà video guadagna 0,25 punti. Le parole del titolo valgono il 30% di un tag. Le ripetizioni complete e i voti espliciti possono superare questi valori.

Sotto il 20%, senza voti, il canale perde un punto. Il tag perde 0,10 punti a partire dal terzo Short diverso saltato. Una visione di almeno il 20% o un voto interrompe la sequenza per quel tag. Il profilo conserva al massimo tre identificativi per termine e 500 termini per questa verifica. Un «Non mi piace» sottrae subito quattro punti al segnale del canale e due a quello del tag, oltre al contributo della visione.

### Filtri e riproduzione

In **Contenuti e pause → Filtri video** trovi **Traduci i titoli** e il conteggio dei Non mi piace. **Tempo di visione** conserva i promemoria. **SponsorBlock** gestisce i segmenti da saltare. In **Modalità TV** puoi configurare la navigazione con il telecomando e, sui dispositivi compatibili, la ricezione.

Su Android, se il lato corto della finestra touch misura meno di 600 dp, l’app usa la navigazione touch anche in orizzontale. In **Modalità TV** trovi ancora i comandi di trasmissione. Il selettore per il telecomando ricompare quando c’è spazio e conserva la scelta precedente. Sui dispositivi senza touchscreen il selettore resta disponibile a qualsiasi risoluzione.

In **DeArrow → Generale** trovi due interruttori. Attivando DeArrow, attivi anche **Nascondi miniature**. Disattivando **Nascondi miniature** spegni anche DeArrow. L’immagine alternativa appare dopo il caricamento. Se manca o il caricamento fallisce, resta il titolo. Quando disattivi DeArrow, puoi scegliere se tenere nascoste le miniature originali. Le schede Titoli, Miniature, Community e Avanzate sono accessibili solo con DeArrow attivo.

In **Riproduci** puoi scegliere Generale, Qualità, Controlli o Funzioni avanzate. **I tuoi dati** separa account e sincronizzazione, cronologia, personalizzazione, importazione ed esportazione e privacy.

Il design rimane **Baldeddu TV** per tutti e tre i temi. Chi usava il tema automatico conserva l’aspetto del sistema al primo avvio. Il vecchio Vetro chiaro diventa Vetro. In **Scuro** lo sfondo attorno al video rimane nero, anche quando cambiano i colori della scena. In **Chiaro** e **Vetro** il bagliore si attiva quando il lettore può campionare i fotogrammi. Sul web resta escluso per HDR e risoluzioni oltre 1440p.

### Amministrazione e accessi

Sul web il proprietario trova **Impostazioni del server** e **Usa queste impostazioni come predefinite per i nuovi dispositivi** in **Admin**. Sui server senza account protetti da password, Admin permette di aprire la pagina di sblocco. Le impostazioni predefinite si applicano ai browser che aprono per la prima volta quel server.

**Accessi recenti** conserva fino a 20 eventi dell’account. Una sessione già aperta e le richieste dell’app con credenziali salvate possono non produrre nuovi eventi. Anche un accesso precedente alla disconnessione può restare nel registro.

### Interessi automatici

L’app usa la cronologia iniziale quando scegli di importarla e aggiorna gli interessi durante la visione se è attivo l’apprendimento. I video normali richiedono anche i consigli personalizzati in Home. L’opzione di raccolta delle statistiche è indipendente.

Con **Profili separati per video e Shorts** attivo, ciascuna visione aggiorna gli interessi del proprio formato. Le aperture da YouTube Music restano fuori dai consigli. Un video musicale visto sul sito normale di YouTube può comunque influire sulla Home.

Google Takeout conserva gli ID visti anche oltre le 20.000 aperture per cui l’app importa i dettagli. Le aperture da YouTube Music non occupano posti in questa finestra. Per distinguere gli Shorts l’app usa i dati del video, il percorso `/shorts/`, i formati già riconosciuti e gli hashtag come `#Shorts`. La sola durata non basta. Senza questi indizi, un video breve può comparire tra i video normali.

Il filtro italiano scarta parole comuni come «siamo», «devi» e «delle» sia dai nuovi suggerimenti sia dai punteggi automatici già salvati. Il filtro considera parole intere. Conserva le espressioni composte e le preferenze che hai impostato a mano nell’account. La sigla «AI» resta distinta dalla preposizione «ai» nei nuovi titoli. Le vecchie chiavi «ai» rimangono perché l’archivio non conservava le maiuscole.

### Promemoria e limite Bambini

In **Contenuti e pause → Tempo di visione** puoi attivare i promemoria dopo l’accesso. In incognito sono sospesi. La pausa dopo una visione continua usa il tempo della sessione corrente in memoria. L’orario per andare a dormire si imposta nell’app.

Il promemoria giornaliero usa il tempo totale confermato dal server per l’account a partire dalla mezzanotte di Roma. Richiede la raccolta delle statistiche attiva. Le attività in attesa di invio contano dopo la conferma. Ogni dispositivo ricorda la data dell’ultimo avviso per evitare di ripeterlo sullo stesso dispositivo. È un avviso e puoi continuare la riproduzione.

Il limite **Bambini** rimane attivo anche senza account e senza connessione. L’app conserva per ciascuna persona solo il tempo necessario al limite di oggi, secondo l’ora del dispositivo. Se il limite era già attivo, l’aggiornamento mantiene il tempo consumato oggi.

### Statistiche dell’account

1. Apri **Statistiche** e scegli Panoramica, Abitudini, Canali, Algoritmo o Funzionalità. Puoi confrontare il tempo di riproduzione con quello del periodo precedente. I periodi seguono il fuso orario di Roma e comprendono la giornata in corso. L’opzione per l’intero storico parte dalla prima attività registrata.
2. In **I tuoi dati → Privacy** puoi sospendere **Raccogli statistiche dell’account** su tutti i dispositivi. Le statistiche precedenti restano consultabili. In incognito e come ospite la raccolta rimane sospesa.
3. Il server somma il tempo di riproduzione dei dispositivi collegati, anche quando due riproduzioni avvengono contemporaneamente. Dopo 30 minuti di inattività inizia una nuova sessione. Una riproduzione conta come completata all’80%. Per il filtro dei video già visti vale la soglia distinta del 93%.
4. I dati dei canali includono solo le riproduzioni per cui è disponibile un identificativo del canale. L’app raggruppa i canali in base alle iscrizioni attuali. Le apparizioni senza apertura sono una stima. Le metriche della personalizzazione delle ultime 48 ore restano separate e continuano a dipendere dall’apprendimento dei consigli.
5. Il filtro **Dispositivo** permette di scegliere **Tutti i dispositivi**, **Questo dispositivo** o un’altra installazione dell’account. Due browser sullo stesso computer contano come due installazioni. Il selettore mostra i nomi dei dispositivi. Il codice casuale resta interno e distinto per account. Cancellare i dati dell’app o del browser genera un nuovo codice.

Sul web, su Android e su Android TV, in **Abitudini**, la **Media giornaliera per fascia oraria** divide il tempo di riproduzione di ogni fascia di quattro ore per il numero di giorni del periodo. La **Media per giorno della settimana** divide il totale di ciascun giorno per quante volte ricorre nel periodo. Per esempio, 15 ore di visione distribuite su cinque lunedì danno una media di 3 ore. Entrambe le medie includono i giorni senza attività. Il trattino indica che quel giorno manca dal periodo selezionato.

In **Statistiche → Dispositivo**, scegli un’installazione che ha già inviato attività, poi **Rinomina dispositivo**. Puoi cambiare anche il nome di un altro dispositivo del tuo account. Per riconoscere due telefoni con lo stesso nome, apri Statistiche su ciascuno e cerca **Questo dispositivo**. Salva il campo vuoto per tornare al nome automatico. Il nome vale per le statistiche e lascia invariato il nome del ricevitore TV.

In **Canali**, la classifica **Più guardati** ordina i canali per tempo di visione dei video normali. A parità di tempo conta il numero di avvii. Il server ha iniziato a distinguere i formati per canale con questo aggiornamento. I vecchi totali misti restano nei riepiloghi e sono esclusi dalla classifica.

Le statistiche provengono esclusivamente dall’account. Al primo avvio della versione aggiornata ogni dispositivo elimina il vecchio storico dei contatori locali senza sommarlo ai dati del server. La cronologia dei video e le posizioni di ripresa rimangono disponibili. Google Takeout registra le aperture senza specificare il tempo di visione. La chiusura forzata o un periodo offline prolungato possono far perdere le ultime attività in attesa di invio.

## Opzioni condivise

| Area | Preferenze |
|---|---|
| Aspetto e Home | Lingua esplicita compatibile, tema Chiaro, Scuro o Vetro, visibilità degli Shorts, schermata iniziale, righe Shorts, saluto, Continua a guardare, Home mirata, video correlati e Tendenze |
| Riproduzione | Modalità tranquilla, riproduzione automatica, ripresa, velocità predefinita, qualità, priorità tra risoluzione e frequenza dei fotogrammi, parti più riviste |
| Audio e sottotitoli | Lingue audio e sottotitoli, traduzione automatica dei sottotitoli, sottotitoli attivi, dimensioni e sfondo, normalizzazione, equalizzatore a dieci bande, ampiezza stereo, bilanciamento, modalità notte ed effetti sui video |
| Contenuti e pause | Miniature, commenti, suggerimenti, intervallo tra le pause e promemoria giornaliero |
| Integrazioni | SponsorBlock e azione per categoria, conteggio dei Non mi piace |
| DeArrow | Attivazione, titoli e miniature, proposte della comunità, originali, formato ed emoji, traduzioni, numero di righe, scelta della miniatura mancante, avatar, test A/B, caricamento, saturazione, generazione remota, modalità Casual e soglie, memorizzazione dei voti, confronto al passaggio del mouse e visibilità del pulsante |

Restano sul dispositivo le parole bloccate e l’attivazione del filtro AiSList e della traduzione dei titoli. Le quote e le lingue dei consigli usano direttamente il profilo sul server.

La lingua automatica del browser resta locale. Sul web alcune scelte, tra cui la lingua, diventano visibili al ricaricamento. La preferenza per memorizzare i voti DeArrow si sincronizza. I voti effettivi, l’identificativo del votante, le eccezioni per canale, le opzioni in incognito e gli indirizzi personalizzati dei servizi restano locali. Lo scambio delle preferenze esclude credenziali, certificati, PIN, cronologia e dati dei video.

## Controlli che cambiano tra le piattaforme

La tabella confronta le schermate delle impostazioni. Alcune voci dipendono dal dispositivo, dalla modalità TV e dai permessi dell’account.

| Area | Solo sul web | Solo nell’app Android |
|---|---|---|
| Aspetto | Lingua automatica del browser | Regione derivata dalla lingua, caratteri, angoli, elenco compatto, barre di sistema e di navigazione, animazione iniziale |
| Player | Buffer in secondi, risparmio dati, player nativo su iPhone e iPad | Navigazione per capitoli con pressioni configurabili, gesti, vibrazione, rotazione, riproduzione in background, Picture-in-Picture, riproduzione dopo la chiusura, memoria del buffer in MB, codec, qualità con dati mobili e qualità audio |
| Home e filtri | Azzeramento delle statistiche e delle esposizioni | Righe delle iscrizioni, possibilità di nascondere singoli elementi sotto il video |
| Audio, video e integrazioni | Nome del ricevitore nel browser | Posizione dei sottotitoli, momenti dai commenti, collegamenti YouTube, salto al momento saliente |
| Dispositivo e account | Scorciatoie da tastiera, gestione degli accessi e delle sessioni, impostazioni del server e valori iniziali dei nuovi browser per il proprietario | Notifiche di sistema, download intelligenti, dispositivi vicini e sincronizzazione Wi-Fi con frase, persone sul dispositivo, modalità bambini, controllo aggiornamenti, aggiornamento del motore e registro errori |

Modalità TV, mini player e invio a un altro schermo esistono su entrambe le piattaforme. Ogni dispositivo mantiene le proprie scelte per queste funzioni.

## Prestazioni del server

1. Apri **Impostazioni → Impostazioni del server → Prestazioni** con l’account proprietario. Se il server usa una password amministrativa, inseriscila e premi **Aggiorna** per ogni lettura. Senza account né credenziali amministrative, la diagnostica resta disabilitata.
2. Scegli **15 min** o **60 min**. Con **Tutti i client** la tabella affianca i dati di Browser e App Android per Video, Shorts e Dirette. Seleziona un client per vederne i grafici. La pagina si aggiorna ogni 5 secondi con l’account proprietario. Il browser invia gli eventi ogni 20 secondi circa. L’app attende 3 secondi prima di inviare un gruppo di eventi. Servono un account con statistiche attive e la modalità normale. L’app esclude anche i profili locali, la modalità bambini e la cronologia disattivata.
3. Confronta **Avvio medio** e **Avvio al 95° percentile**. Il tempo va dalla richiesta del video o dall’attivazione dello Short al primo evento di riproduzione. Entrambi i valori riguardano solo gli avvii riusciti. Il buffering conta le attese che terminano con la ripresa del video, escluse le pause e le ricerche nella barra di avanzamento.
4. Scegli **Solo SABR** per isolare gli avvii e le interruzioni con metodo SABR. Le vecchie pagine web inviano interruzioni senza metodo, visibili solo in **Tutti i metodi**. L’app Android 1.0.18 e le versioni precedenti non inviano dati diagnostici. Aggiorna sia il server sia l’app. Un browser su Android compare in **Browser**.
5. Leggi i grafici delle risorse sugli ultimi 5 minuti, indipendentemente dai filtri. Su Linux CPU e RAM si riferiscono all’host. La rete esclude il traffico locale di loopback e, con Docker in modalità bridge, misura solo il container del server. Lo spazio libero riguarda il volume dei dati. Un trattino indica una misura non disponibile.

Con **Tutti i metodi**, la percentuale di precaricamenti Shorts indica quanti sono stati usati sul totale di quelli usati e scartati. Android prepara i dati dello stream e conta quelli pronti ma inutilizzati quando esci dagli Shorts. Il browser precarica anche i primi segmenti. Confronta i tempi di avvio per valutare l’attesa effettiva. I precaricamenti non hanno ancora un metodo di riproduzione assegnato.

### Avvii falliti nel browser

**Falliti** conta i tentativi terminati con un errore prima della riproduzione. **Timeout** è la parte di questi tentativi che ha superato un limite di attesa. Lo scorrimento verso un altro Short, il blocco dell’autoplay e un precaricamento scartato da soli non contano come fallimenti. Un recupero automatico riuscito conta come un solo avvio. Il pulsante **Riprova** apre un nuovo tentativo.

Per valutare una modifica, seleziona **Browser** e **Tutti i metodi**, poi confronta separatamente Video e Shorts. Calcola la quota di errori con `falliti / (avvii + falliti)` solo se il denominatore è positivo e tutti i browser del campione inviano i nuovi eventi. Con **Solo SABR** mancano i tentativi in cui il caricamento è fallito prima della scelta del metodo. Android e i browser precedenti alla correzione non segnalano gli avvii falliti.

I riepiloghi di cinque minuti includono `failures` e `timeouts` in `clients.web` per formato e nel totale, anche in `sabrPlayback` per il sottoinsieme SABR. Nei file precedenti questi campi sono assenti. Conserva separati i campioni prima e dopo l’aggiornamento.

Dalla 1.0.22, per i video e il precaricamento degli Shorts, il browser segnala al server una traccia AV1 o VP9 già indicizzata se ne supporta il formato e la risoluzione rientra nel limite scelto. Se la traccia è ancora disponibile, il server salta il recupero degli indici H.264 e conserva le tracce H.264 già pronte.

Se il browser richiede H.264 o la compatibilità è incerta, il server può dedicare fino a 2,5 secondi per richiesta al recupero degli indici DASH. Se il player rifiuta il formato segnalato, riprova una volta con il recupero H.264 abilitato. Un timeout da solo non attiva questo secondo tentativo.

Il browser aspetta fino a 10 secondi per i metadati e 5 per il manifest DASH. Scarta un precaricamento Shorts ancora incompleto dopo 3,2 secondi. Se un precaricamento pronto si blocca nel passaggio al player, dopo 2,5 secondi riprova una volta senza precaricamento. Dall’inizio del caricamento nel player il limite è di 15 secondi per video e Shorts, 30 per le dirette.

Se apri un video, uno Short o una diretta in una nuova scheda in secondo piano, il browser richiede i metadati e prova ad avviare la riproduzione quando selezioni la scheda. Se il browser blocca l’avvio automatico, premi **Riproduci**.

Se cambi scheda mentre il player si prepara, il conto alla rovescia di 15 o 30 secondi si ferma e riprende dal tempo rimasto al tuo ritorno. Le richieste di rete già partite mantengono i propri limiti. I video e le playlist già in riproduzione possono continuare in secondo piano.

### Come leggere un errore di avvio

Il player mostra la fase raggiunta e i codici disponibili. Puoi leggerli anche con le statistiche disattivate. Con le statistiche attive, **Prestazioni → Browser** mostra gli ultimi dieci errori che hanno inviato questi dettagli per i filtri selezionati. L’ora indica quando il server ha ricevuto il gruppo di eventi. Può essere successiva al tentativo, soprattutto dopo un’interruzione della rete.

| Indicazione | Cosa controllare |
|---|---|
| Metadati · HTTP 530 | La richiesta dei dati del video si è fermata prima della creazione del manifest. Se la risposta include un codice Cloudflare, confrontalo con i registri del tunnel e gli orari dei riavvii. |
| Manifest · Shaka 1001 · HTTP 502 | Il player ha ricevuto un errore HTTP sulla lista dei flussi. Controlla il registro DASH del server. |
| Segmento · Shaka 1001 · HTTP 403 | Il server ha rifiutato la richiesta del flusso. Confronta gli indirizzi in cache con quelli aggiornati prima di attribuire il rifiuto alla scadenza. |
| Tracce o Riproduzione | Il player ha ricevuto il manifest o ha avviato la riproduzione. Usa il codice Shaka, se presente, per distinguere un errore di formato da un errore di rete. |

**Età dei dati usati per il manifest DASH** confronta gli avvii riusciti e falliti per copia assente, copia fino a 15 minuti e copia più vecchia. La quota è `falliti / (avvii + falliti)`. Ogni tentativo conta una volta. Il server misura in secondi l’età della copia scelta per il manifest, che può essere cambiata dopo la richiesta iniziale del video. Il dato non misura la validità residua degli indirizzi.

Il confronto include solo le risposte DASH in primo piano con l’intestazione `X-Video-Cache-Age`. Un valore di `0` indica una copia di meno di un secondo. `miss` indica che il server ha dovuto richiedere i dati. Un valore assente indica che non è stato possibile attribuire il tentativo a una copia. I precaricamenti, i lettori nativi e gli errori precedenti alla risposta possono quindi mancare dalla tabella. Gli aggregati di cinque minuti escludono i dettagli dei singoli errori.

Per verificare le tracce dirette di un video pubblico, esegui `python -B scripts/probe_dash_cache.py ID_VIDEO --age 905` dalla radice del progetto. La prova usa una cache separata, attende il numero indicato di secondi e confronta gli indici delle stesse tracce audio e video prima e dopo l’aggiornamento. Puoi scegliere da 901 a 7199 secondi. Il codice di uscita è 0 se gli intervalli risultano validi e identici, 1 per differenze o errori di lettura e 2 se manca un confronto valido. Il test esclude il tunnel pubblico, il browser e la decodifica.

### Tempi di avvio nel browser

Sulla Home, dopo 220 ms senza scorrimento o modifiche alla griglia, il browser prepara i primi due video visibili nell’ordine della pagina. Conta il centro della miniatura o, se DeArrow la nasconde, quello del titolo. Quando scorri, il browser scarta le preparazioni uscite dalla selezione. Esclude Shorts, dirette e video programmati. La selezione automatica si ferma sui browser TV e mentre il mini player ha un video aperto.

Il passaggio del mouse sulla miniatura per 350 ms dà priorità a quel video. La pressione sul titolo o sulla miniatura anticipa la preparazione senza aspettare il rilascio. Il browser può scaricare il manifest DASH, i dati di inizializzazione e il primo segmento per traccia. Conserva fino a due preparazioni per 30 secondi dall’ultima richiesta. Questo consuma banda anche se non apri nessun video. Risparmio dati, modalità in incognito dell’app e scheda nascosta disattivano il precaricamento multimediale.

All’apertura, il browser inizializza Shaka mentre chiede i dati del video e, se abilitata, la posizione di ripresa. Per gli avvii da zero riusa anche una preparazione DASH ancora in corso, se Shaka ha già restituito il riferimento al caricamento. Se il passaggio al player si blocca per 2,5 secondi, riprova con il caricamento normale. Una posizione diversa da zero ha sempre la precedenza. La sola preparazione non registra una visione.

I [risultati sul Raspberry](AVVIO-RASPBERRY.md) includono anche il costo di lasciare la Home aperta senza scegliere un video.

#### Prova locale del precaricamento

Mediana dal clic al primo fotogramma, sette aperture per condizione. Il tempo passato sulla miniatura precede il clic ed è escluso.

| Gesto | Prima (57e4d487) | Dopo | Riduzione |
|---|---:|---:|---:|
| Clic immediato | 882 ms | 762 ms | 13,6% |
| Mouse sulla miniatura per 1,5 s | 630 ms | 211 ms | 66,5% |

Esegui `node scripts/verify-startup.mjs --benchmark` con Playwright Core e Chromium locali (`PLAYWRIGHT_CORE` e `CHROMIUM`). Per ripetere la misura iniziale usa lo stesso script con `--benchmark --baseline` e i file web della revisione indicata. Il flag disabilita solo il controllo del download anticipato.

La prova usa Node 24.19.0, Chromium headless build 1243, Shaka e un WebM sintetico VP8 senza audio. Intercetta tutte le richieste e aggiunge 250 ms per i metadati, 150 ms per la posizione vuota e 200 ms ciascuno per manifest, inizializzazione e segmento. Verifica una sola richiesta del manifest e del segmento. I tempi dipendono da questi ritardi simulati. Per stimare il guadagno sul Raspberry servono misure con video reali.

In **Prestazioni**, scegli **Browser** e il formato da esaminare. Con le statistiche attive, la 1.0.22 mostra la media e il numero di campioni di ogni misura. La voce **Metadati** termina alla prima risposta utilizzabile, anche dalla cache. **Manifest DASH** e **Primo segmento video** misurano le rispettive richieste in primo piano. Una traccia già precaricata può non generare alcuna richiesta durante l’avvio.

I tempi fino al primo fotogramma partono rispettivamente dalla chiamata a play e dalla selezione del contenuto. Richiedono il supporto di `requestVideoFrameCallback` e misurano il primo fotogramma segnalato al compositore dopo play. Il tempo di avvio storico continua a usare l’evento `playing`. Le fasi possono sovrapporsi e i campioni possono differire. Un trattino indica un dato assente. I riepiloghi contengono solo durate e conteggi, senza URL o identificativi dei video.

Il server conserva in RAM fino a 8.192 eventi per un’ora dalla ricezione. La diagnostica non conserva titoli, indirizzi video o identificativi degli account. Al riavvio riparte da zero.

## Riproduzione SABR

In **Impostazioni → Impostazioni del server → SABR** trovi due opzioni sperimentali, entrambe disattivate all’installazione. Il servizio locale legge le modifiche ogni 5 secondi circa. Le sessioni già aperte possono continuare a usare i dati in memoria.

1. **Preparazione anticipata SABR** contatta YouTube all’avvio del servizio e ogni ora. Prepara il player anche se nessuno sta guardando video. Se la preparazione fallisce, riprova dopo 5 minuti.
2. **Richieste rapide SABR** prova a ottenere i dati di riproduzione con una richiesta più piccola. Se la preparazione anticipata è disattivata, la prima pagina completa fornisce i dati necessari. In caso di timeout, errore o risposta incompleta, il servizio torna alla pagina completa.
3. In **Prestazioni → SABR** puoi leggere i contatori dall’avvio del servizio. Una richiesta rapida fallita incrementa sia il contatore dei ritorni sia quello delle pagine complete. Le sessioni già in cache non richiedono una nuova preparazione. I filtri della pagina agiscono solo sui dati dei lettori. L’app può gestire SABR direttamente sul dispositivo, quindi un avvio SABR su Android può lasciare invariati i contatori del Raspberry.

Per confrontare le opzioni, prova prima entrambe spente, poi ciascuna da sola, infine entrambe accese. Usa lo stesso insieme di video, separa gli avvii a freddo da quelli a caldo e verifica che il player abbia usato SABR. Per evitare effetti sui consigli personali usa un account di prova con statistiche attive. Il numero di richieste da solo non misura il tempo di avvio.

## Memoria del player Android

Il player controlla ogni 5 secondi durante il caricamento la memoria ancora disponibile per l’app e la pressione sulla RAM segnalata da Android. Riduce il precaricamento quando lo spazio scarseggia e lo ripristina quando torna disponibile un margine sufficiente. Mantiene la qualità selezionata e tiene conto della velocità di riproduzione. Nel registro diagnostico locale, le righe `playback memory` indicano i cambi di modalità. L’app non richiede `largeHeap`.

## Download intelligenti

1. L’amministratore abilita **Download intelligenti** nelle impostazioni del server. I valori iniziali sono 10 GB complessivi per le copie automatiche e 20 GB di spazio da lasciare libero. Vale anche il limite generale dei video conservati sul server. Il controllo dello spazio tiene conto dei file temporanei.
2. Ogni utente accede dal web a **Tu → Conservati sul server → Download intelligenti**, attiva **Scarica dalle mie iscrizioni** e salva le preferenze. Può scegliere fino a 100 canali prioritari, la qualità massima tra 360p e 1080p e la rimozione dopo la visione. La priorità lascia eleggibili anche gli altri canali seguiti.
3. Il server esamina le pubblicazioni delle ultime 48 ore. Esclude Shorts, dirette, eventi futuri, video oltre 90 minuti, contenuti già visti anche nella cronologia estesa e video già salvati a mano. Per i video con una posizione nota, considera completata la visione dal 90% in poi. Se apprendimento e consigli personali sono attivi, legge le preferenze esistenti senza registrare visualizzazioni. Quando disponibile, preferisce la traccia italiana.
4. Il server avvia al massimo un download automatico per ciclo e aspetta 4 minuti tra i cicli. Dà precedenza ai salvataggi manuali. Servono un flusso video H.264, un flusso audio AAC e dimensioni note. Una copia automatica è privata e viene rimossa al primo controllo dopo 48 ore dal salvataggio, o prima se l’utente ha attivato la rimozione dopo la visione.
5. Disattivare la funzione ferma i nuovi download. Le copie esistenti scadono normalmente. I salvataggi manuali restano condivisi e non scadono.

Le variabili `HT_SABR_WARM`, `HT_SABR_FAST` e `HT_SMART_DOWNLOADS` accettano `0` o `1`. I limiti `HT_SMART_GB` e `HT_SMART_FREE_GB` sono in GB decimali. I valori impostati nell’ambiente del container hanno precedenza sulla pagina web.

### Misurazione SABR per 24 ore

La pagina Prestazioni continua a mostrare i dati in RAM. Per una prova di 24 ore, chi amministra il Raspberry può creare una cartella privata `performance-24h` nel volume dati e scrivere nel file `start` l’ora di inizio in secondi Unix. Senza quel file la raccolta su disco è disattivata.

Il server salva un riepilogo iniziale e fino a 288 intervalli di 5 minuti. Registra i contatori cumulativi SABR, le risorse del sistema, le opzioni attive e le statistiche aggregate per formato e client, anche per il solo metodo SABR. Non registra titoli, indirizzi video o account. Il riavvio mantiene la scadenza originale e può lasciare intervalli mancanti o parziali. La raccolta si ferma dopo 24 ore. I riepiloghi restano sul volume per il confronto e non sono disponibili via HTTP.
