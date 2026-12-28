# Baldeddu TV 1.0.39

## Home e Correlati

1. Il server conserva gli identificativi dei video ordinari anche quando escono dalle 20.000 voci recenti della cronologia.
2. Home e Correlati escludono i video già presenti nella cronologia o importati da Takeout, anche se hanno un punto di ripresa.
3. In «Tutti» e «Nuovi per te», web e Android danno precedenza ai video assenti dagli ultimi cinque blocchi. Con almeno 16 alternative idonee cambiano almeno 16 dei primi 20 video.
4. Se le alternative scarseggiano, l’app può chiedere al server un altro gruppo di proposte. I gruppi di canali e «Caricati di recente» mantengono l’ordine cronologico.

Puoi riprendere i video interrotti da «Continua a guardare». Cancellare i punti di ripresa lascia intatta la cronologia. Per far tornare un video fra i suggerimenti puoi segnarlo come non guardato.

## Server e player web

1. Il server chiude le finestre temporanee dei tentativi SABR falliti o scartati. In questo modo libera memoria durante i tentativi successivi.
2. Il player web usa lo stesso ordine di preferenza per i codec audio all’avvio e quando scegli la qualità video. Restano disponibili le lingue e le audiodescrizioni offerte solo in AAC, anche negli Shorts.
3. Shaka Player passa dalla versione 4.16.51 alla 4.16.61.

## Android e Android TV

Installa [BaldedduTV.apk](https://github.com/GoryNickel9/baldeddu-tv/releases/download/app-v1.0.39/BaldedduTV.apk) sopra la versione precedente. Il pacchetto è `cc.baldeddu.tv`, con codice versione 31. Il file [SHA256SUMS.txt](https://github.com/GoryNickel9/baldeddu-tv/releases/download/app-v1.0.39/SHA256SUMS.txt) contiene l’impronta dell’APK.
