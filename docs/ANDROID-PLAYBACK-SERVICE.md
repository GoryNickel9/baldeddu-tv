# Avvio tardivo di PlaybackService su Android 16

Un comando di avvio in primo piano può raggiungere una nuova istanza del servizio dopo che Android ha distrutto quella che lo aveva richiesto. In assenza di riproduzione, la nuova istanza può restare in attesa fino al timeout di sistema.

Il test [PlaybackServiceInstrumentedTest](../android/src/androidTest/kotlin/app/tubehaus/android/PlaybackServiceInstrumentedTest.kt) simula questa sequenza con un identificativo di sessione casuale. Il test controlla che il servizio si arresti. Per attribuire un crash su un dispositivo fisico a questa causa serve anche il log che precede l'eccezione.

## Risultati storici

Il 16 dicembre 2026 abbiamo confrontato due build locali della 1.0.22 (codice 17) su un emulatore AOSP API 36 x86_64 con un timeout di 30 secondi.

| Dipendenza | Esito del comando tardivo |
| --- | --- |
| Media3 1.7.1 | Dopo circa 31 secondi Android ha registrato `ForegroundServiceDidNotStartInTimeException` e terminato il processo. |
| Media3 1.11.1 | Il servizio ha gestito il comando scaduto. Dopo 45 secondi il servizio era chiuso e il processo ancora attivo, senza eccezioni. |

La build corretta ha superato 215 test unitari e i due test su emulatore. Questi risultati riguardano la prova del 16 dicembre. La frequenza del problema durante l'uso normale resta sconosciuta.

Quando si rimuove l'app dai recenti, [PlaybackService.onTaskRemoved](../android/src/main/kotlin/app/tubehaus/android/PlaybackService.kt) controlla anche lo stato del player e la preferenza di riproduzione in background. Se deve fermarsi, chiama `pauseAllPlayersAndStopSelf()` per annullare il periodo di permanenza in primo piano.

## Ripetere la verifica

Usa un emulatore Android 16 dedicato, senza riproduzioni attive. I comandi PowerShell partono dalla radice del repository e usano la variante debug standard.

1. Compila e installa l'app e i test.

   ```powershell
   .\gradlew.bat :android:testDebugUnitTest :android:installDebug :android:installDebugAndroidTest
   ```

2. Esegui il test del servizio e [quello della riproduzione locale](../android/src/androidTest/kotlin/app/tubehaus/android/PlaybackDiagnosticsInstrumentedTest.kt).

   ```powershell
   adb shell am instrument -w -e class "app.tubehaus.android.PlaybackServiceInstrumentedTest,app.tubehaus.android.PlaybackDiagnosticsInstrumentedTest" cc.baldeddu.tv.test/androidx.test.runner.AndroidJUnitRunner
   ```

3. Per osservare il timeout, genera un identificativo nuovo e invia il comando solo all'emulatore di prova. Dopo un aggiornamento di Media3 verifica che il nome dell'extra interno corrisponda ancora a quello del test.

   ```powershell
   $sessionId = [guid]::NewGuid().ToString()
   adb shell am force-stop cc.baldeddu.tv
   adb shell am start-foreground-service -n cc.baldeddu.tv/app.tubehaus.android.PlaybackService --es androidx.media3.session.intent.uid $sessionId
   Start-Sleep -Seconds 45
   adb shell dumpsys activity services cc.baldeddu.tv
   adb shell pidof cc.baldeddu.tv
   adb logcat -d -s MSessionService:W AndroidRuntime:E
   ```

Verifica che il servizio si sia chiuso, il processo sia ancora attivo e il log della prova non contenga l'eccezione di timeout.
