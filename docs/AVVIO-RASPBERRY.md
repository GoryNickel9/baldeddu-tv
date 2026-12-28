# Avvio dei video sul Raspberry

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
