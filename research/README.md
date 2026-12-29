# Ricerca offline di Baldeddu TV

Questa cartella raccoglie gli studi sulla classificazione dei video e sulla tassonomia degli interessi. Per eseguire i test locali bastano esempi sintetici. Il server e il client web non importano questi moduli.

| Cartella | Contenuto |
| --- | --- |
| `offline/` | Campionamento, classificazione, confronti e generazione di report |
| `goal90/` | Protocollo [90/90](goal90/GOAL-90.md) ed esperimenti riservati al Raspberry Pi |
| `taxonomy/` | [Revisione della tassonomia](taxonomy/PROVA-TASSONOMIA.md) e [verifica grammaticale degli interessi](taxonomy/VERIFICA-INTERESSI.md) |
| `tools/` | Raccolta di metadati e configurazione delle credenziali tramite SSH |
| `tests/` | Test locali su dati sintetici |

## Verificare il codice

Usa un ambiente Python 3.13 dedicato. Dalla radice del repository esegui

```sh
python -m pip install -r research/requirements.txt
python -B -m unittest discover -s research/tests -v
```

I test non richiedono un profilo, chiavi API o download di modelli. Per l'analisi linguistica completa servono anche le dipendenze in [topic_audit_requirements.txt](taxonomy/topic_audit_requirements.txt). Gli esperimenti con modelli possono richiedere ONNX Runtime, Tokenizers e strumenti Linux. Per eseguire i moduli usa il nome completo del pacchetto con `python -m`. Alcuni script leggono dati o generano file già durante l'importazione.

## Isolare le prove sul Raspberry Pi

Tieni il codice e il laboratorio in due directory separate. Imposta queste variabili nella sessione privata del Raspberry.

| Variabile | Valore |
| --- | --- |
| `BTV_RESEARCH_SOURCE` | Percorso assoluto della cartella `research` del checkout |
| `BTV_RESEARCH_LAB` | Percorso assoluto del laboratorio privato, esterno al checkout |
| `BTV_RESEARCH_HOST` | Nome atteso del Raspberry configurato |
| `BTV_RESEARCH_SERVER_CONTAINER`, `BTV_RESEARCH_WEB_CONTAINER` | Container da verificare nelle prove che controllano i servizi |
| `BTV_RESEARCH_LIMIT_MICRO_USD` | Limite mensile in milionesimi di dollaro per gli studi con contabilità condivisa. Il codice impone anche un limite massimo. |

Per i tre test sintetici 90/90 servono solo le prime tre variabili e NumPy. Dal Raspberry, con Python 3.13 e le variabili già impostate, esegui

```sh
cd "$BTV_RESEARCH_LAB" || exit 1
PYTHONPATH="$(dirname "$BTV_RESEARCH_SOURCE")" python3 -B -P -m research.goal90.offline_goal90_test
```

La verifica richiede il dispositivo ARM64 previsto, il percorso dei sorgenti e la directory di lavoro configurati. Lascia attive le asserzioni di Python. Il protocollo calcola gli hash dei sorgenti e dei dati. Conserva i manifest storici con la revisione originale. Per una nuova prova crea i manifest prima di aprire le etichette di verifica.

## Dati e credenziali

Le prove storiche dipendono da cataloghi, partizioni, modelli e file di consenso privati. I risultati aggregati riportati dagli script riguardano i rispettivi campioni. I test sintetici verificano il codice e le soglie, senza riprodurre le misure sui campioni originali.

Gli script di acquisizione possono inviare richieste a YouTube, DeepSeek o ai distributori dei modelli. Verifica consenso, limiti e destinazione prima di avviarli. Le due utility PowerShell in `tools/` richiedono un alias SSH configurato localmente tramite `-SshAlias`. Chiedono la chiave in modo interattivo e sostituiscono il relativo file di credenziali sul dispositivo scelto.

Tieni cronologia, titoli, modelli e report compilati fuori da Git. I modelli HTML in `taxonomy/` devono conservare i segnaposto. Scrivi i risultati in una cartella privata distinta. Gli esportatori storici che usano `build/` continuano a leggere e scrivere nella cartella ignorata alla radice del repository.

Prima di un push controlla `git diff --cached --name-only` e il contenuto delle modifiche. Il [filtro Git](.gitignore) protegge i file nuovi nella cartella di ricerca. Non può impedire che un report compilato sovrascriva un modello HTML già tracciato.
