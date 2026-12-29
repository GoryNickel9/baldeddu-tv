# Revisione privata della cronologia

Il [generatore del report](taxonomy_report.py) ricostruisce un HTML autonomo dai risultati di una classificazione già completata. Non chiama API e non cambia i suggerimenti. Il report contiene titoli, nomi dei canali e iscrizioni. Conservalo insieme ai dati privati, separato dal [modello HTML](taxonomy_report.html) del repository.

## Generare il report

La cartella privata deve contenere `history.json`, `channels.json`, `initial.json`, `tree.json` e `costs.json`. Se la prova include una seconda classificazione, conserva anche `second.json` e i relativi dati in `metadata.json`.

Dalla radice del repository, imposta `BTV_TAXONOMY_DIR` sul percorso assoluto della cartella privata esterna al checkout. Usa un nome nuovo per il report se vuoi conservare un risultato precedente.

```sh
export PYTHONPATH="$PWD"
cd "${BTV_TAXONOMY_DIR:?Indica la cartella privata}" || exit 1
umask 077
python3 -B -P -m research.taxonomy.taxonomy_report revisione.html
```

## Rivedere le assegnazioni

1. In **Canali**, seleziona **Iscrizioni** e premi **Video** per esaminare le assegnazioni di un canale. Il filtro **Possibili Shorts** usa le descrizioni recuperate e può sbagliare.
2. In **Categorie**, usa **Modifica** per un gruppo o il menu con i tre punti per una sottocategoria. Puoi unire sottocategorie dello stesso gruppo. Il report ricalcola i conteggi dopo ogni scelta. Un ban resta una preferenza locale.
3. Usa **Esporta scelte** per salvare il JSON prima di spostare il report o cancellare i dati del browser. Per ripristinarlo, importalo nel report creato con gli stessi dati.

## Interpretare i risultati

La prima fase usa la tassonomia consolidata da [deepseek_full.py](../../scripts/deepseek_full.py). La fase successiva può usare [metadati aggiuntivi](../tools/deepseek_metadata.py) per i video rimasti senza tema. Il codice `0` indica una voce incerta. Il costo stimato deriva dai token e dagli orari delle richieste alle tariffe della prova. Per conoscere la spesa effettiva consulta la fattura.

Il report distingue i canali per identificativo quando disponibile. Con il solo nome può raggruppare canali omonimi. I video privi anche del nome restano nella scheda **Video**. Le percentuali descrivono la cronologia osservata e non misurano il gradimento.

Per verificare il generatore con dati sintetici, esegui dalla radice del repository `python -B -m unittest discover -s research/tests -p test_deepseek_full.py`.
