# Aggiornamento della Home

## Cronologia e ripresa

Home e Correlati escludono un video ordinario se il suo ID compare nella cronologia dell’account o nell’indice delle importazioni. Un punto di ripresa successivo non annulla questa esclusione. Se manca la voce in cronologia, una posizione pari ad almeno il 90% della durata è sufficiente. Il badge «Guardato» resta separato da questa regola.

Il server conserva nell’indice dell’account anche gli ID dei video ordinari che superano il limite di 20.000 schede recenti. Svuotare «Continua a guardare» cancella le posizioni. Segnare un video come non guardato o cancellare la cronologia rimuove anche i relativi ID. Su un dispositivo offline il filtro può usare soltanto i dati già sincronizzati. Un nuovo caricamento dello stesso contenuto con un altro ID resta un video distinto.

## Come cambia il primo blocco

1. Web e Android filtrano i candidati, scartano gli ID duplicati e conservano l’ordine di pertinenza all’interno di ogni gruppo.
2. Nelle prime 20 posizioni hanno precedenza i video assenti dagli ultimi cinque blocchi, poi quelli dei blocchi più vecchi e infine quelli del blocco precedente. Se ci sono almeno 16 alternative idonee, almeno 16 posizioni cambiano rispetto all’ultimo blocco. Un’alternativa può provenire da una posizione più bassa della lista precedente.
3. Con meno di 20 candidati o meno di 16 alternative recenti, il client può chiedere un solo ampliamento. Il parametro facoltativo `reserve` da 1 a 4 seleziona fino a due ulteriori canali affini e, se abilitati, i correlati di altri due video della cronologia. Il server applica gli stessi filtri e riutilizza le cache esistenti.

La rotazione riguarda «Tutti» e «Nuovi per te». I gruppi e «Caricati di recente» mantengono l’ordine cronologico. Sul web gli ID della rotazione durano per la sessione della scheda e sono distinti per account e sezione. La modalità in incognito non li salva. Su Android la memoria della rotazione appartiene alla schermata. Lo scorrimento non riordina quanto è già sullo schermo.

## Verifica

I test `test_home_refresh.py`, `test_home_rotation.mjs` e `HomeRotationTest.kt` verificano rispettivamente la conservazione degli ID e le fonti di riserva, la rotazione web e il comportamento Kotlin. Il confronto sui primi 20 si basa sugli ID comuni ai due blocchi, indipendentemente dalla posizione. La misura riguarda la varietà delle proposte e non la correttezza semantica delle categorie.
