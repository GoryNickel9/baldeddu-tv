# Baldeddu TV 1.0.26

La release include le immagini ARM64 per server e web e l’APK Android firmato con codice versione 20. L’API del server per Raspberry resta alla versione 2.9.0.

## Riproduzione

1. Il server conserva per due minuti le risposte SABR rifiutate. Se WARP cambia indirizzo dopo un errore della pagina video, il server ritenta subito una sola volta. Le richieste ripetute delle tracce continuano ad attendere 30 secondi.
2. Puoi cambiare il metodo di riproduzione da **Impostazioni → Qualità**. Se il metodo scelto fallisce, puoi tornare ad **Auto** anche dalla schermata di errore.
3. Quando cambi metodo, un video in pausa resta in pausa. Se il caricamento è fallito, l’app cerca la posizione salvata per quel video ed evita di usare quella del video precedente.

## Profili, download e Shorts

1. Quando cambi profilo, l’app chiude la riproduzione nelle finestre aperte, annulla le sincronizzazioni del profilo precedente e aggiorna Home, ricerche e Shorts. La modalità in incognito termina solo se il cambio riesce. Ogni profilo conserva la propria impostazione della cronologia.
2. **I download restano condivisi sul dispositivo.** L’app ricostruisce la posizione dei video dalle cartelle già configurate. Se una scheda di memoria è scollegata, conserva le voci nell’elenco. Durante uno spostamento mantiene i sottotitoli e protegge i file già presenti nella destinazione.
3. Nei suggerimenti standard degli Shorts, anche il quarto posto rispetta la penalizzazione dei canali saltati ripetutamente. Il filtro richiede che il canale sia identificabile. Le raccomandazioni personalizzate mantengono le regole del fork.
