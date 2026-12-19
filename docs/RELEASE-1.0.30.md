# Baldeddu TV 1.0.30 — integrazione e prove

La base è [app-v1.0.29](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.29) (`8e513e43`). L’APK Android ha codice versione 24. L’API del server resta alla versione 2.9.0. La lettura anticipata del server (#529) resta disattivata.

## Interventi

1. **Salti audio SABR** ([#530](https://github.com/biolend83/tubehaus/pull/530), `b89463bd`). Per raggiungere un punto successivo all’inizio della traccia, il server richiede anche il flusso video con il bitrate più basso e ne scarta i dati. Salva solo l’audio selezionato. All’avvio da zero e in assenza di una traccia video adatta richiede solo audio. Se la lettura iniziale si blocca per 8 secondi, riprova con il percorso audio precedente, entro il limite complessivo già previsto di 90 secondi.
2. **Chat web** ([#554](https://github.com/biolend83/tubehaus/pull/554), `c3f63e0c`). La modalità calma mantiene visibile il comando per aprire la chat. Quando arrivano i dati della diretta, scompare il messaggio di chat indisponibile. Tornando dal mini player, la pagina recupera la risposta in attesa. Chiudendo la chat si interrompono le richieste. Nascondere i commenti nasconde anche la chat.
3. **Griglie** ([#546](https://github.com/biolend83/tubehaus/pull/546), `bab0e06f`). Il caricamento della pagina successiva parte a quattro righe dalla fine. Per chiederne un’altra deve essere visibile almeno un elemento della nuova pagina. Il calcolo usa il numero di colonne della griglia anche quando l’ultima riga è incompleta.
4. **Video precedente** ([#544](https://github.com/biolend83/tubehaus/issues/544) e [#592](https://github.com/biolend83/tubehaus/pull/592), `d7f7a602` e `7178fb11`). L’opzione è disattivata per impostazione iniziale. Se attiva, nei primi tre secondi «Precedente» riapre il video visto prima. Un video finito o lasciato negli ultimi 15 secondi ricomincia da zero. Si conservano la lista salvata, la ripetizione e l’ordine dei video. Una coda creata a mano ha la precedenza. La cronologia temporanea conserva fino a 30 voci e si svuota chiudendo il player. Anche i comandi multimediali Android usano questa logica.
5. **Doppio tocco** ([#545](https://github.com/biolend83/tubehaus/issues/545), `d7f7a602`). Sui dispositivi touch si può scegliere un salto di 10, 15, 20 o 30 secondi. Il valore iniziale è 10. I tocchi consecutivi sommano l’intervallo scelto. Le frecce del telecomando conservano il loro intervallo.

## Misure sul Raspberry Pi 5

Il 19 dicembre 2026 ho confrontato la 1.0.29 con il codice candidato in un container temporaneo ARM64, senza porte pubblicate né volumi di produzione. Docker ha limitato la CPU a 1,5 core. Il kernel non supportava il limite di memoria del container. Nelle misure finali ho impostato a 384 MiB il limite della memoria di vecchia generazione di V8.

Ogni prova avvia un nuovo processo Deno con cache SABR vuota. Dopo `/prepare` per il video pubblico `rfscVS0vtbw`, il test attende che `/health` segnali `minter` pronto, per un massimo di 36 secondi. Chiede poi 65.536 byte della prima traccia con itag 140, conservandone gli xtags. L’intervallo è `bytes=64782825-64848360`, a un quarto dei byte della traccia. Il client interrompe l’attesa dopo 88 secondi.

La tabella segue l’ordine di esecuzione. Il tempo al primo byte parte dalla richiesta dell’intervallo. Il traffico ricevuto e il tempo CPU del container coprono la richiesta fino al completamento o all’errore. Sono esclusi la preparazione, l’attesa preliminare e il traffico successivo alla risposta. I MB sono decimali.

| Codice | Attesa dopo la preparazione | Primo byte | Traffico ricevuto | CPU | Esito |
| --- | ---: | ---: | ---: | ---: | --- |
| 1.0.30 | 3,70 s | 52,16 s | 71,48 MB | 31,61 s | HTTP 206 dopo più attese |
| 1.0.29 | 3,75 s | — | 6,81 MB | 32,87 s | HTTP 502 dopo 41,80 s |
| 1.0.29 | 9,39 s | 13,20 s | 67,02 MB | 4,06 s | HTTP 206 |
| 1.0.30 | 27,81 s | 2,20 s | 0,46 MB | 0,16 s | HTTP 206 |

Le tre risposte HTTP 206 hanno restituito l’intervallo previsto con lo stesso SHA-256, `540036f8d06854a70ea4fddf772baea0a091b76eb4ad25bd3e543f6380cccb27`. Il percorso veloce evita di scaricare l’audio precedente. Quando la sessione fatica a fornire dati, il recupero può richiedere più tempo e traffico della 1.0.29. Due misure per versione sullo stesso video non bastano per stimare il guadagno medio o la frequenza degli errori.

Nella prima prova la modifica originale di TubeHaus non ha consegnato audio entro 55 secondi. Da qui il limite alla prima lettura e il recupero con solo audio. In un ciclo intermedio con avvio a freddo, la 1.0.29 ha impiegato 40,36, 27,39 e 16,22 secondi. La variante con recupero ha impiegato 44,77, 31,79 e 2,35 secondi. Il controllo dall’inizio ha restituito gli stessi byte su entrambe le versioni. Il codice finale coordina anche le richieste simultanee durante il recupero. Un esperimento separato con riuso anticipato della sessione ha prodotto due risposte lente e un timeout. È rimasto fuori dall’integrazione.

## Controlli locali

| Ambiente | Risultato |
| --- | --- |
| Android | Build di debug riuscita. 294 test superati e uno saltato. |
| Desktop | 324 test superati e due saltati. I dieci casi di «Precedente» coprono anche le playlist salvate, la coda manuale e il limite dei tre secondi. |
| Web e SABR | 87 test Node superati. Il controllo rigoroso delle 807 chiavi di traduzione non ha rilevato errori. |
| Server | Superati i 20 test Python di `test_server_playback.py`. |

I tre test saltati su Windows riguardano le cartelle inaccessibili e il ripristino dopo uno spostamento fallito. Le prove locali non coprono un telecomando fisico, Android Auto in vettura o una diretta reale nel browser. Il benchmark riguarda un solo video e misura il server fino alla consegna del blocco audio. L’utente potrebbe avvertire tempi diversi sul dispositivo.

Al termine del benchmark, prima del deploy, i due container di produzione erano in salute, entrambi alla revisione `8e513e43`.
