# Verifica grammaticale degli interessi video

La simulazione confronta ogni interesse con un massimo di sei titoli della cronologia. Il [campionatore](topic_contexts.py) seleziona i video ordinari e invia gli esempi all'[analizzatore](topic_audit.py). Il report mostra parole, punteggi e motivazioni. I titoli originali restano fuori dall'HTML. La verifica lascia invariati il profilo e i suggerimenti.

## Preparare la prova

Dalla radice del repository, crea un ambiente Python 3.13 separato. L'installazione delle [dipendenze linguistiche](topic_audit_requirements.txt) richiede una connessione.

```powershell
uv venv build/topic-nlp --python 3.13
$python = "build/topic-nlp/Scripts/python.exe"
uv pip install --python $python -r research/taxonomy/topic_audit_requirements.txt
```

Usa un container di prova con i moduli del server in `/app/server` e una copia privata di `shorts.json` e `ytlib.json` montata in sola lettura. Imposta `BTV_AUDIT_CONTAINER` sul nome del container e `BTV_AUDIT_DIR` sulla cartella della copia al suo interno. La pipeline trasferisce i titoli direttamente all'analizzatore locale.

```powershell
if (!$env:BTV_AUDIT_CONTAINER -or !$env:BTV_AUDIT_DIR) { throw "Configura il container e la copia privata" }
Get-Content -Raw -Encoding utf8 research/taxonomy/topic_contexts.py |
    docker exec -i $env:BTV_AUDIT_CONTAINER python3 -B - $env:BTV_AUDIT_DIR |
    & $python -B -m research.taxonomy.topic_audit build/interessi.html
```

Apri `build/interessi.html` sul computer locale. Conserva il report in un percorso privato. Per verificare la logica con esempi sintetici, senza container né modello linguistico, esegui `python -B -m unittest discover -s research/tests -p test_topic_audit.py` dalla radice del repository.

## Interpretare i risultati

La cronologia offre esempi linguistici e non permette di ricostruire quale evento abbia generato un interesse. Il modello italiano può sbagliare sui nomi propri, sugli hashtag e sui titoli in altre lingue. Per confermare un verbo il dizionario deve ricondurre anche il gerundio regolare allo stesso infinito. Questo controllo può lasciare fuori i verbi irregolari.

Il termine «analizziamo» serve da controllo separato. Le voci modificate a mano o in pausa restano protette. La tabella mostra le proposte senza applicarle.
