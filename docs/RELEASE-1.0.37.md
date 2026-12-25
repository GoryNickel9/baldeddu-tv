# Baldeddu TV 1.0.37

## Android e Android TV

Puoi scegliere la cartella di destinazione anche da **Download** nel selettore di sistema. L’app riconosce i percorsi della memoria interna, di Documenti e della scheda SD. Se non riesce a identificare la cartella, mostra un avviso e conserva la destinazione precedente.

Installa `BaldedduTV.apk` sopra la versione precedente. Lo stesso APK firmato serve per telefono e TV. Il pacchetto è `cc.baldeddu.tv`, con codice versione 30. Il file `SHA256SUMS.txt` contiene l’impronta dell’APK.

## Riproduzione e Shorts

1. Il server interrompe le richieste SABR superate da un nuovo salto o rimaste attive senza ricevere dati utili. Una pausa del lettore e una diretta con audio ancora in uso restano valide.
2. Se uno Short arriva da più fonti, il blocco del canale vale anche per le copie prive di autore. Le raccomandazioni personalizzate mantengono le proprie regole.
3. Il lettore web conserva più secondi per i riavvolgimenti brevi quando il bitrate lo consente. Sui televisori tiene conto anche della memoria richiesta dai secondi già riprodotti.
4. Nel mini player il pulsante di SponsorBlock resta visibile e permette di saltare il segmento senza riaprire la pagina del video.

## Web e server

La pagina iniziale richiede in parallelo i moduli principali. La build riduce le dimensioni di JavaScript e CSS. Il browser può conservare i font e la versione del lettore Shaka per 30 giorni.

Il server corregge gli arrotondamenti delle visualizzazioni abbreviate. L’API resta alla versione 2.9.0. La lettura anticipata sul server (#529) rimane disattivata.
