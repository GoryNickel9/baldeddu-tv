# Avvio tardivo di PlaybackService su Android 16

Il 16 dicembre 2026 abbiamo verificato il caso di un comando di avvio che arriva dopo la distruzione del servizio che lo ha inviato. Il rapporto del Samsung SM-X210 identifica il timeout di `PlaybackService`. Per ricostruire la sequenza sul tablet servirebbe anche il log precedente al crash.

Media3 1.7.1 avvia il servizio e pubblica la notifica dalla stessa istanza. Se Android consegna il comando a una nuova istanza, questa può restare in attesa senza riproduzione. [Media3 dalla 1.10.0](https://developer.android.com/jetpack/androidx/releases/media3#1.10.0) identifica i comandi scaduti. La versione 1.11.1 usata qui pubblica una notifica temporanea e chiude il servizio. Quando l’app viene rimossa dai recenti e deve fermarsi, `pauseAllPlayersAndStopSelf()` annulla anche il periodo di permanenza in primo piano.

## Prova su emulatore isolato

1. Compilare la variante debug con `gradlew.bat :android:assembleDebug :android:assembleDebugAndroidTest :android:testDebugUnitTest`.
2. Installare i due APK di debug su un emulatore Android 16 senza riproduzioni attive. Eseguire i test del servizio e della riproduzione locale.

   ```powershell
   adb shell am instrument -w -e class app.tubehaus.android.PlaybackServiceInstrumentedTest,app.tubehaus.android.PlaybackDiagnosticsInstrumentedTest cc.baldeddu.tv.test/androidx.test.runner.AndroidJUnitRunner
   ```

3. Per verificare anche il timeout di sistema, simulare un comando di una vecchia istanza. La chiave dell’extra è interna a Media3 e va ricontrollata agli aggiornamenti. Media3 1.7.1 ignorava questo extra.

   ```powershell
   adb shell am force-stop cc.baldeddu.tv
   adb shell am start-foreground-service -n cc.baldeddu.tv/app.tubehaus.android.PlaybackService --es androidx.media3.session.intent.uid 23892eeb-af7d-4753-bbe7-58de4432244a
   Start-Sleep -Seconds 45
   adb shell dumpsys activity services cc.baldeddu.tv
   adb logcat -d -s MSessionService:W AndroidRuntime:E
   ```

L’emulatore AOSP API 36 x86_64 usava un timeout di 30 secondi. Entrambe le build locali riportavano la versione 1.0.22 (17).

| Build | Risultato dello stesso comando |
|---|---|
| Media3 1.7.1 | Android ha registrato `ForegroundServiceDidNotStartInTimeException` dopo circa 31 secondi e ha terminato il processo. |
| Media3 1.11.1 con la correzione | Media3 ha riconosciuto il comando scaduto. Dopo 45 secondi il servizio era chiuso e il processo era ancora attivo, senza eccezioni. |

La build corretta ha superato 215 test unitari e i due test su emulatore. Il comando sintetico verifica la gestione della consegna tardiva. La frequenza del problema durante l’uso normale resta sconosciuta.
