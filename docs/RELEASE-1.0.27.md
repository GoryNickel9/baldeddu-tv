# Baldeddu TV 1.0.27

Versione locale basata su `app-v1.0.26` (`bcd3ae2c`). L’app Android usa il codice versione 21. L’API del server resta alla 2.9.0.

## Interventi

1. **Avvio dei video e degli Shorts.** Il browser indica al server se può già riprodurre una traccia VP9 o AV1 indicizzata. Il server verifica la traccia prima di saltare la ricerca facoltativa dell’indice H.264. Se Shaka rifiuta il codec, il player ritenta con il manifest standard. Se il browser blocca la riproduzione automatica, appare il pulsante Play e il volume resta invariato.
2. **Modalità TV su Android.** Su una finestra touch con lato corto inferiore a 600 dp, l’app conserva i comandi touch anche in orizzontale. La preferenza TV salvata torna disponibile quando c’è spazio. I dispositivi senza touchscreen mantengono la navigazione da telecomando.
3. **Diagnostica web.** Con le statistiche abilitate, il pannello distingue avvii riusciti, errori e timeout. Mostra le fasi misurate fino al primo fotogramma. Le fasi mancanti restano escluse dalle medie. I browser inviano i nuovi eventi solo se il server li supporta. Vedi [Impostazioni](IMPOSTAZIONI.md).
4. **Cache degli interessi.** Il server mantiene una sola versione per percorso del catalogo e della cronologia. Una sostituzione atomica può riutilizzare l’identificativo di un file precedente anche a parità di data e dimensione. Il test copre tre salvataggi consecutivi e il ritorno al primo identificativo.
5. **SponsorBlock.** La build web legge `app.version` da `gradle.properties`. L’immagine della 1.0.27 genera `BaldedduTV/1.0.27`. Chi serve direttamente i sorgenti usa `BaldedduTV/dev`. Il codice Android già usa la versione dell’app.

## Verifiche locali

- Su Linux sono passati 645 test Python. I tre test del proxy sono passati separatamente con Caddy 2.11.9 su Windows. Due casi del test sugli inviti richiedono i permessi POSIX e falliscono nella suite Windows. Su Linux entrambi sono passati.
- Sono passati 79 test Node e il controllo rigoroso delle 807 chiavi di traduzione. Chromium con Shaka ha riprodotto un video sintetico e misurato manifest, segmento e primo fotogramma.
- Su Windows sono passati 249 test Android e 260 desktop. Windows ha saltato una verifica sui permessi su Android e due su desktop. I 32 test JVM di cambio profilo e spostamento dei download, compresi i casi sui permessi, sono passati con Java 21 su Linux. Su un emulatore Android 16 sono passati i tre test delle impostazioni, compresa la rotazione della Home con la preferenza TV attiva.
- Su Linux 100 sostituzioni del catalogo con la stessa data e dimensione hanno restituito il contenuto aggiornato a ogni lettura. Il filesystem ha alternato due identificativi.

## Benchmark DASH

Eseguire `python -B scripts/benchmark_dash_startup.py` da un checkout con il tag `app-v1.0.26`. Il test simula un ritardo di 150 ms per la lettura dell’indice AVC. Misura il tempo mediano per generare il manifest in cinque prove su Windows.

| Scenario | 1.0.26 | 1.0.27 | Richieste AVC su cinque prove |
|---|---:|---:|---|
| Tracce già indicizzate | 0,045 ms | 0,056 ms | 0 in entrambe le versioni |
| VP9 confermato dal browser, indice AVC mancante | 151,177 ms | 0,048 ms | Da 5 a 0 |
| Nessuna conferma del browser, indice AVC mancante | 151,177 ms | 150,666 ms | 5 in entrambe le versioni |

La 1.0.26 usa lo stesso percorso per gli ultimi due scenari. Il risultato riguarda la generazione del manifest. Il tempo di avvio su YouTube dipende anche dalla rete, dal dispositivo e dai segmenti disponibili.

La verifica locale copre l’APK di debug e la generazione delle risorse web. Restano da verificare le immagini Docker ARM64, la riproduzione su una rete reale e i dispositivi fisici.
