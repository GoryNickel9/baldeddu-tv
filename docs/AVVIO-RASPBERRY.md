# Avvio dei video sul Raspberry

## Avvio dalla playlist web

Il player prepara fino a due righe visibili dopo 500 ms di pausa. Sulla Home attende 220 ms. Il passaggio del mouse sul titolo, sulla miniatura o su un video nel pannello del player ha precedenza dopo 200 ms. Una pressione sul link avvia subito la preparazione. Il risparmio dati e la navigazione in incognito dell’app disattivano il precaricamento multimediale. La preparazione può trasferire segmenti anche senza un clic.

Per misurare il tempo dal clic al primo fotogramma, usa una coppia di container temporanei senza account, raggiungibili dal tunnel locale sulla porta 19087. Configura Chromium e Playwright Core come indicato sotto. Lo script crea una playlist di prova e la elimina alla fine. Usa una libreria vuota perché la riproduzione può aggiornare la cronologia.

```powershell
node scripts/measure-playlist-startup.mjs ZK3O402wf1c QVKj3LADCnA FX4C-JpTFgY
```

La prova usa le righe della playlist a 1440 × 900. Prima attiva subito il titolo. Poi attende 1,5 s con il puntatore sulla miniatura, sul titolo e infine fuori dalla lista. Solo la prova della miniatura disattiva DeArrow. I tempi dei manifest sono relativi al clic, quindi un valore negativo indica una richiesta anticipata. La misura del primo fotogramma esclude il tempo di attesa prima del clic. Riavvia il backend di prova prima di ogni serie per confrontare versioni diverse. L’opzione `--local` serve per l’anteprima dei moduli web locali e modifica il comportamento della cache di Chromium.

## Precaricamento dei due video visibili

La versione A usa il player di `15d5f08c`, che già preparava il video dopo 350 ms sulla miniatura. B aggiunge la selezione dei primi due video visibili, l’inizializzazione parallela di Shaka e la preparazione alla pressione del pulsante. Se al rilascio Shaka ha già avviato il caricamento, il player lo riusa. Nella prima prova sui tre video il browser richiedeva due volte lo stesso manifest. La verifica mirata dopo la correzione ha contato una richiesta per video.

### Risultati

| Scenario | Mediana A | Mediana B | Riduzione osservata |
|---|---:|---:|---:|
| Clic appena appaiono le schede | 893 ms | 840,5 ms | 5,9% |
| Clic dopo 2,5 s sulla Home, senza tenere il mouse sul video | 840,5 ms | 196 ms | 76,7% |

Tutti i 24 avvii sono riusciti, con le stesse risoluzioni per video e una sola richiesta del manifest per ciascun video. Al clic immediato le sei preparazioni di B erano ancora in corso. I tempi di B variavano da 350 a 1.384 ms contro 732–1.119 ms di A. Il piccolo vantaggio mediano non dimostra un miglioramento costante. Dopo 2,5 s, entrambi i video erano pronti in tutte e sei le prove con clic. B ha impiegato 171–291 ms contro 684–1.236 ms di A.

| Scenario | Web trasmessi, MB | Web, Mbit/s | Backend ricevuti, MB | CPU container | RAM container, MiB |
|---|---:|---:|---:|---:|---:|
| Immediato A | 2,632 | 4,20 | 3,167 | 5,55% | 551,8 |
| Immediato B | 2,405 | 3,84 | 2,679 | 2,63% | 551,3 |
| Dopo 2,5 s A | 1,860 | 2,97 | 2,449 | 4,74% | 555,1 |
| Dopo 2,5 s B | 2,087 | 3,33 | 2,555 | 0,98% | 553,7 |
| Nessun clic A | <0,001 | <0,01 | <0,001 | 0,01% | 546,8 |
| Nessun clic B | 0,556 | 0,89 | 0,533 | 0,41% | 545,2 |

Traffico e CPU sono medie per finestra. Per la RAM si riporta la mediana dei picchi campionati. Con la Home aperta senza clic, l’aumento mediano dal livello iniziale al picco della singola prova è passato da 0,5 a 4,85 MiB. Il livello di partenza oscillava tra le diverse prove. Il costo di 0,556 MB riguarda una coppia di schede per 2,5 s, con un video ancora in caricamento in una delle sei prove. Scorrendo più volte si possono scaricare altre coppie.

I [36 campioni](avvio-predittivo.jsonl) includono anche CPU e RAM dell’intero Raspberry. In media la CPU dell’host è passata dal 10,77% al 12,82% al clic immediato, dal 12,60% al 7,11% al clic dopo 2,5 s e dal 7,53% al 7,11% senza clic. Le mediane della RAM dell’host a fine finestra sono rispettivamente 4.254 → 4.264, 4.274 → 4.270 e 4.264,5 → 4.269 MiB. La prova non misura il consumo di una sessione di visione prolungata.

### Metodo

Il Raspberry Pi 5 da 8 GB con quattro core ha eseguito due container temporanei con le immagini ARM64 di `15d5f08c`. Chromium 153 su Windows ha aperto il sito tramite tunnel SSH. Il test sostituisce i moduli JavaScript con i sorgenti della versione in prova. Inserisce una griglia controllata sulla Home con due schede visibili e una fuori schermo. I flussi audio e video arrivano da YouTube. Il test di integrazione separato usa le schede create dalla Home e verifica anche i titoli con miniatura nascosta.

La prova usa i tre video indicati sotto, con metadati già richiesti sul server. Per ogni video e scenario si alternano A, B, B, A sullo stesso backend. Sono 36 finestre, sei per versione e scenario, con una nuova scheda a ogni prova. Il primo e il terzo video vengono aperti dalla prima posizione della griglia, il secondo dalla seconda. Il puntatore va sul link appena prima della pressione. Il rilascio avviene dopo circa 75 ms. Il cronometro parte dal clic e si ferma al primo fotogramma. Il tempo passato sulla Home è escluso.

Le finestre iniziano quando si inseriscono le schede e durano almeno 5 s. Il browser chiude la scheda appena arriva il primo fotogramma oppure dopo 2,5 s senza clic. I contatori comprendono anche il lavoro residuo del server fino alla fine della finestra. Per il traffico si misurano i byte trasmessi su `eth0` dal container web, inclusi i messaggi verso il backend. I byte ricevuti dal backend sono riportati separatamente. Sommare i due valori conterebbe due volte parte del traffico. I Mbit/s indicano la media nella finestra, non la velocità di picco.

La CPU delle due istanze di prova è la variazione di `cpu.stat/usage_usec` divisa per la durata e per quattro core. La memoria somma `memory.current - inactive_file` dei due gruppi di controllo, campionati ogni 100 ms. La CPU dell’intero Raspberry e la memoria usata a fine finestra includono gli altri servizi. I dati grezzi riportano anche questi valori per distinguere il carico dell’app dalle oscillazioni del sistema. Le prove iniziali con backend appena avviato hanno raggiunto l’84,22% di CPU nei container. Il confronto alternato esclude l’avvio dei servizi. Il campione ridotto e le cache condivise limitano la generalizzabilità.

### Ripetizione

1. Prepara una coppia di container Docker isolati con nomi `btv-predict-<id>-api` e `btv-predict-<id>-web`, senza dati personali e senza account. Pubblica il web solo su `127.0.0.1:19087` del Raspberry. Servono Linux con cgroup v2, Python 3 e permesso di leggere i contatori dei due container.
2. Dalla radice del repository su Windows, imposta `PLAYWRIGHT_CORE` e `CHROMIUM` e usa l’host SSH già verificato e la tua chiave. Il test richiede che la cronologia Git contenga la revisione A. L’opzione `--probe` limita la prova a tre clic immediati con B.

```powershell
node scripts/measure-predictive.mjs $target $key $prefix ZK3O402wf1c QVKj3LADCnA FX4C-JpTFgY
node scripts/verify-startup.mjs --predictive
```

## Prova precedente del passaggio del mouse

Il test misura i millisecondi tra il clic e il primo fotogramma segnalato da Chromium 153.0.8010.12 con `requestVideoFrameCallback`. Il mouse resta sulla miniatura per 1,5 s nelle prove con precaricamento. Questo intervallo precede il clic.

| Condizione | Avvii per versione | Mediana precedente (ms) | Mediana aggiornata (ms) |
|---|---:|---:|---:|
| Prima apertura, clic immediato | 6 | 1.126,5 | 1.123 |
| Prima apertura, mouse sulla miniatura | 3 | 783 | 134 |
| Riapertura, clic immediato | 6 | 884 | 802 |
| Riapertura, mouse sulla miniatura | 6 | 718 | 111,5 |

Tutti i 42 avvii sono riusciti in modalità diretta. La nuova versione aveva un precaricamento pronto in 9 casi su 9 con passaggio del mouse. Il tempo a cache fredda con clic immediato è rimasto sostanzialmente invariato. Il campione è piccolo e la rete variabile. Il confronto misura le due modifiche insieme.

## Procedura

Sul Raspberry abbiamo eseguito copie isolate del backend e del web di produzione, con libreria vuota, senza account e senza accesso ai dati personali. Il browser Windows ha raggiunto il player via tunnel SSH locale. La prova esclude il percorso pubblico Cloudflare, il login e la ripresa da una posizione diversa da zero. Il player ha richiesto i flussi reali a YouTube. L’audio del browser di prova era disattivato.

1. Prepara la coppia di container su rete dedicata e inoltra solo la porta web su `127.0.0.1:19087`. Usa un backend di prova separato con accesso a Internet. Lo script apre video e aggiorna la cronologia della libreria di prova.
2. Con Node, Playwright Core e Chromium esegui `node scripts/measure-pi-startup.mjs ZK3O402wf1c QVKj3LADCnA FX4C-JpTFgY`. Le variabili `PLAYWRIGHT_CORE` e `CHROMIUM` possono indicare i percorsi locali.
3. Riavvia il backend di prova fra le serie per azzerare la cache in memoria. Ripeti in ordine A, B, B, A. La cache delle reti esterne resta fuori dal controllo della prova.
4. Ripeti con `--cold-hover` per A e B, riavviando il backend di prova prima di ogni serie.

## Campioni

A corrisponde a `127d02d5`. B usa la stessa base con i moduli core, player e watch aggiornati, identificati dal prefisso del digest dei tre file concatenati `2d1dd004f851af9fc160`. Ogni cella segue l’ordine dei video nel comando, rispettivamente a 1080p, 480p e 480p.

| Serie | Prima apertura | Riapertura | Riapertura con mouse | Prima apertura con mouse |
|---|---|---|---|---|
| A1 | 2607, 1662, 1358 | 1286, 931, 1057 | 1417, 991, 723 | — |
| B1 | 1337, 1399, 971 | 560, 1262, 1269 | 115, 119, 95 | — |
| B2 | 1100, 1146, 715 | 580, 782, 822 | 105, 116, 108 | — |
| A2 | 872, 860, 895 | 601, 837, 811 | 592, 679, 713 | — |
| A3 | — | — | — | 707, 837, 783 |
| B3 | — | — | — | 238, 129, 134 |
