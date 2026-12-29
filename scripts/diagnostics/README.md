# Verifica delle playlist e delle dirette

Esegui i comandi dalla radice del repository. Servono Python 3.11 o successivo e Node.js 22 o successivo. Per le prove web installa Playwright Core e Chromium in un ambiente di test. Se usi installazioni esterne, imposta `PLAYWRIGHT_CORE` sulla cartella del modulo e `CHROMIUM` sull'eseguibile.

## Prove ripetibili senza account

```powershell
node scripts/check-playlist-sync.mjs
node scripts/diagnostics/test-measure-live.mjs
python -B -m unittest discover -s tests -p test_live_diagnostics.py
```

[Il controllo delle playlist](../check-playlist-sync.mjs) apre la UI locale in Chromium, simula il server e verifica l'ordine delle iscrizioni, le modifiche locali e remote a Guarda più tardi e la ripresa dalla posizione aggiornata. Il secondo comando usa un player sintetico su una porta temporanea di loopback. I test Python simulano i campioni web, ADB e le risposte del server.

## Diretta web

Usa un'istanza di prova usa e getta, senza account, raggiungibile su `http://127.0.0.1:PORTA`. Evita tunnel verso la produzione. Il player può aggiornare la cronologia dell'istanza. Imposta `BTV_TEST_ORIGIN` e `BTV_TEST_VIDEO` sull'origine e sull'ID di una diretta di prova con una finestra di riproduzione sufficientemente ampia.

```powershell
node scripts/diagnostics/measure-live.mjs $env:BTV_TEST_ORIGIN $env:BTV_TEST_VIDEO web01 60 120 1.5
python scripts/diagnostics/web_stats.py build/qa/live/web01.web.jsonl
```

L'esempio misura 60 secondi a partire da 120 secondi di ritardo, con velocità richiesta 1,5×. Il collettore campiona ogni 250 ms e registra gli stati HTTP delle richieste che includono `/live/` nel percorso. Un valore `complete` falso segnala una raccolta incompleta.

- La velocità effettiva è l'avanzamento della riproduzione diviso per il tempo trascorso. Un salto manuale altera il rapporto.
- La percentuale di frame persi usa le differenze dei contatori del browser. Se il totale è zero restituisce `null`.
- `waiting_s` somma le attese osservate tra un evento `waiting` e la ripresa o l'interruzione. Esclude gli eventi iniziati in pausa o durante un salto. Un'attesa aperta si ferma all'ultimo campione.
- `min_buffer_after_5s` e `max_sample_gap_s` aiutano a distinguere il buffer ridotto da un campionamento irregolare.

## Riproduzione Android

Seleziona un dispositivo di prova con ADB e avvia manualmente la riproduzione. Imposta `BTV_TEST_SERIAL` sul seriale del dispositivo. Per confrontare due velocità, passa alla seconda dopo 30 secondi e lascia un margine tra le due finestre.

```powershell
python scripts/diagnostics/android_monitor.py $env:BTV_TEST_SERIAL android01 --seconds 65
python scripts/diagnostics/frame_stats.py build/qa/live/android01.android.jsonl --window base 0 30 --window veloce 35 60 --threshold 0.5
```

Il monitor legge SurfaceFlinger e lo stato della sessione di Baldeddu TV. Con `--adb` puoi indicare un eseguibile specifico. Per confrontare le posizioni salvate aggiungi al monitor `--port PORTA --video ID` su un server di prova in loopback. Il monitor richiede solo la posizione del video indicato. Il ritardo riportato è la durata salvata meno la posizione salvata e può essere meno aggiornato del player.

Le finestre usano secondi dal primo campione del dispositivo. Senza `--window` l'analisi copre tutta la registrazione. I timestamp ripetuti vengono conteggiati una volta sola. Per ciascuna finestra il report indica cambi di stato, ritardi e intervalli tra frame oltre la soglia. Controlla eventuali pause deliberate, perdite di campioni o cambi di superficie prima di attribuire un intervallo al buffering. I dump e la disponibilità dei timestamp dipendono dal dispositivo.

## Dati locali

Usa un'etichetta neutra e diversa per ogni prova. I file JSONL si creano in `build/qa/live/`, ignorata da Git. I collettori escludono titoli, indirizzi dei segmenti, identificativi video, seriali e dump integrali. Gli argomenti possono restare nella cronologia del terminale. Conserva i log in locale. Per confrontare due revisioni mantieni costanti dispositivo, qualità, ritardo iniziale e durata.
