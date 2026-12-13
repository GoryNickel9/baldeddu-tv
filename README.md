<p align="center"><img src="brand/baldeddu-tv.svg" alt="" width="90"></p>

# Baldeddu TV

Baldeddu TV è un fork indipendente di [TubeHaus](https://github.com/biolend83/tubehaus) per browser, Android e Android TV. La versione 1.0.0 deriva da TubeHaus 2.9.0. Il server conserva la versione dell’API per i client esistenti.

Il ramo `main` contiene i sorgenti e i test di tutti i componenti.

| Componente | Sorgenti e configurazione |
| --- | --- |
| Interfaccia web | [web](web) |
| Server | [server](server) e [tests](tests) |
| Android e Android TV | [android](android) e [common](common) |
| Desktop | [desktop](desktop) |
| Raspberry Pi | [Compose ARM64](deploy/homelab/compose.yaml) e [test delle immagini](deploy/homelab/smoke.sh) |

## Web e server

La Home può escludere i video già visti nell’archivio esteso di Google Takeout. I consigli personali rispettano le preferenze dell’account. Negli Shorts puoi scegliere la traccia audio e usare il precaricamento adattivo fino a dieci video.

Il server riserva alla cache delle risposte API un massimo di 64 MiB, includendo nel conteggio le chiavi e una stima dello spazio occupato da ogni voce. Quando raggiunge il limite, rimuove le risposte usate meno di recente. Nei log del server, `[cache:api]` riporta lo spazio utilizzato e il numero di voci rimosse.

Per tradurre i sottotitoli il server usa la lingua della traccia selezionata. Se la lingua manca o il codice è invalido, chiede al traduttore di riconoscerla. Alla prima richiesta rigenera le traduzioni salvate con il vecchio metodo.

Dopo i controlli sulle modifiche web e server di `main`, GitHub Actions compila e prova le immagini ARM64 `ghcr.io/gorynickel9/baldeddu-tv` e `ghcr.io/gorynickel9/baldeddu-tv-web`. Usa tag con lo stesso identificativo Git per ripristinare una coppia precisa. Le modifiche di TubeHaus richiedono una verifica prima dell’integrazione.

Per un’installazione ARM64 con le immagini precompilate usa [deploy/homelab/compose.yaml](deploy/homelab/compose.yaml). Configura `TUBEHAUS_PORT` e `TUBEHAUS_URL` in un file `.env` accanto al Compose. I nomi delle variabili restano compatibili con le versioni precedenti. Il progetto `baldeddu-tv` usa i volumi `baldeddu-tv_data` e `baldeddu-tv_warp`. Prima di migrare un’installazione esistente, arresta il vecchio servizio e copia entrambi i volumi con i relativi permessi. Il file `docker-compose.yml` nella radice del repository serve per lo sviluppo con i sorgenti locali.

## Impostazioni

La barra della Home segue i gruppi dei canali che hai creato nelle Iscrizioni. Puoi usarla per leggere i caricamenti di un gruppo o tornare a **Tutti**. Sul web trovi anche il collegamento **Gestisci gruppi**.

Sul web e su Android vedi solo le opzioni della categoria selezionata. Il browser ricorda la categoria quando ricarichi la pagina o torni alle impostazioni con **Indietro**.

Su Android la ricerca copre tutte le categorie. Cancella il testo per tornare alla categoria precedente oppure selezionane un’altra per chiudere la ricerca. In **Informazioni** puoi controllare gli aggiornamenti, leggere la versione e copiare il registro degli errori.

Con lo stesso account sullo stesso server, web e Android sincronizzano automaticamente le [preferenze comuni](docs/IMPOSTAZIONI.md). In **Impostazioni → I tuoi dati → Sincronizza impostazioni** puoi escludere il dispositivo in uso. L’interruttore non modifica la sincronizzazione della libreria.

Su Android ogni nuovo video o diretta delle iscrizioni ha la propria notifica. Tocca la notifica per aprire il video oppure **Guarda più tardi** per salvarlo senza aprire il player.

## DeArrow

Apri **Impostazioni → DeArrow** sul web e su Android. Puoi attivare separatamente titoli e miniature. Dal menu **⋮ → DeArrow** confronti gli originali, imposti eccezioni per canale e proponi un titolo o un fotogramma. L’app chiede conferma prima di inviare un voto o una proposta.

Se la comunità non ha scelto un titolo, l’app normalizza il testo di YouTube. Se manca la miniatura, sceglie un istante stabile per quel video, usando il suggerimento di SponsorBlock quando disponibile. Puoi mantenere gli originali dalle impostazioni.

Sul web, con il servizio miniature predefinito e una libreria sul server, Baldeddu TV cerca prima in cache il video e l’istante scelto. Se trova il fotogramma, lo mostra senza contattare il servizio miniature. Altrimenti interroga DeArrow con un timeout di rete di 2 secondi. In **Solo locale** salta la richiesta esterna. Le istanze pubbliche e gli ospiti non hanno accesso alla cache privata.

Se occorre estrarre un fotogramma, il server cerca un flusso H.264 da 1280 × 720, legge l’indice MP4 e scarica solo il segmento necessario. FFmpeg estrae il fotogramma richiesto. Se manca il formato adatto, il server è occupato o l’estrazione fallisce, resta la miniatura originale. Il server esegue al massimo due estrazioni alla volta e conserva fino a 1024 JPEG in `dearrow-frames.sqlite3` nella cartella dati. Riutilizza ogni fotogramma per sette giorni.

La ricerca delle proposte invia al server dati i primi quattro caratteri dell’hash dell’ID del video. La generazione remota delle miniature comunica al servizio l’ID completo e l’istante scelto. I due indirizzi HTTPS hanno comandi **Salva** e **Reimposta** separati. Sul web, il server dati personalizzato deve consentire le richieste dal dominio dell’app tramite CORS.

Su Android, quando DeArrow è occupato, l’app chiede il fotogramma al server collegato nelle impostazioni. Se il server manca o non supporta l’estrazione, conserva la miniatura originale. Per escludere il servizio esterno seleziona **Solo locale**. Sul web l’estrazione avviene sul server che ospita Baldeddu TV. Android la esegue sul dispositivo solo su reti che il sistema indica come non a consumo, con un limite di 8 MiB di dati video per fotogramma. In caso di errore mantiene l’originale.

## Android

L’app usa il pacchetto `cc.baldeddu.tv` e si può installare accanto a TubeHaus. Le due app conservano i dati locali separatamente. Per gli aggiornamenti usa il file `BaldedduTV.apk` delle versioni stabili `app-v*` su [GitHub Releases](https://github.com/GoryNickel9/baldeddu-tv/releases).

Le modifiche Android hanno controlli dedicati su `main`. Per eseguire i test usa JDK 21 e Android SDK 36.

```sh
./gradlew :android:testDebugUnitTest :android:assembleDebug
```

Con un emulatore Android per telefoni avviato, esegui `./gradlew :android:connectedDebugAndroidTest` per verificare il cambio di categoria e la ricerca nelle impostazioni.

Per distribuire una nuova versione aggiorna `app.version`, incrementa `app.versionCode` in `gradle.properties` e allinea `VERSION` in `SettingsScreen.kt`. La chiave privata di firma resta fuori dal repository. La build di distribuzione richiede `TUBEHAUS_KEYSTORE`, `TUBEHAUS_KEY_ALIAS` e `TUBEHAUS_KEYSTORE_PASSWORD`. Verifica il certificato della build con `apksigner verify --print-certs` prima di pubblicare una release stabile. Le build di debug non ricevono gli aggiornamenti firmati.

## Licenze e crediti

Progetto derivato da [TubeHaus](https://github.com/biolend83/tubehaus) di biolend83 e collaboratori. Le modifiche del 12 dicembre 2026 comprendono identità visiva, distribuzione, personalizzazione della Home, importazione estesa e funzioni web per gli Shorts. Il repository conserva le licenze dei due rami di origine, [AGPL-3.0 per il server e il web](LICENSE) e [GPL-3.0 per le app e il codice condiviso](LICENSE.android).

## Disclaimer

Baldeddu TV è indipendente da YouTube e Google. Non ospita video. Usa il software nel rispetto dei diritti sui contenuti e delle condizioni dei servizi a cui ti colleghi.
