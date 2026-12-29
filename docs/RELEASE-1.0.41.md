# Baldeddu TV 1.0.41 · Server e web

## Riproduzione e sottotitoli

- **Dirette appena terminate.** Se la registrazione è ancora priva di indice, i player DASH e HLS possono usare i segmenti numerati disponibili. Il server comprime le playlist HLS lunghe a blocchi quando il lettore accetta gzip.
- **Sottotitoli.** La trascrizione di una diretta conserva la lingua scelta per i video successivi. Se una versione precedente aveva salvato il codice errato `au`, il player ripristina la lingua dell’interfaccia.
- **Video 4K.** Il server divide le richieste con un intervallo definito superiore a 10 MiB in blocchi consecutivi. Prima di chiedere il blocco successivo invia quello corrente al lettore. La lettura anticipata sul server (#529) resta disattivata.

## Iscrizioni, stanze e date

- Il server riutilizza le connessioni HTTPS durante il controllo dei feed delle iscrizioni.
- Nelle stanze di visione condivisa il limite di 20 persone tiene conto dei partecipanti attivi negli ultimi 60 secondi. Il server controlla anche i tempi di riproduzione inviati alla TV.
- I suggerimenti riconoscono le date inglesi abbreviate come `13d ago`, `2w ago`, `3mo ago` e `1y ago`.

## Verifiche sul Raspberry Pi 5

Con un limite simulato sulle richieste superiori a 10 MiB, il trasferimento di 12 MiB è passato da 3,36 a 0,68 secondi. A velocità uniforme entrambi i tempi sono rimasti intorno a 0,68 secondi. Queste misure descrivono il test locale. Il guadagno durante la riproduzione dipende dalla rete e dal servizio video.

Nei controlli isolati sono passati 717 test Python sul Raspberry e 139 test JavaScript in locale. Il replay è stato verificato con segmenti simulati. Resta da provarlo subito dopo una diretta reale e su TV fisiche.

L’API resta alla versione 2.9.0. Per Android e Android TV rimane disponibile [l’APK 1.0.40](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.40).
