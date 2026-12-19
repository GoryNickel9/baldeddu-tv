# Baldeddu TV 1.0.28

Versione locale basata su `app-v1.0.27` (`300c40ea`), con codice versione Android 22.

## Player e navigazione

1. **Qualità video su Android** (`1283537a`). Quando il player rinnova i link dello stesso video, conserva la risoluzione scelta a mano. Passando a un altro video o selezionando Auto, torna al limite configurato.
2. **Schermo intero** (`68dcbcac`). La barra di avanzamento resta sopra l’area riservata ai gesti di sistema. Uno scorrimento che parte in quella fascia lascia invariata la posizione del video.
3. **Elenchi e canali** (#583 e #591, `22e3e31a` e `b85d1959`). Tornando alla pagina, l’app riprende il caricamento interrotto, anche dopo «Riprova». Scarta le risposte tardive e ripristina l’intestazione del canale insieme all’elenco già caricato.
4. **Navigazione TV** (#586, `d62e4882`). Due ricerche consecutive mantengono risultati distinti. Indietro riapre la prima ricerca e il menu Cerca riporta a quella in corso.
5. **Durate in indonesiano** (#616, `d9018525`). L’app legge `15.59` come 15 minuti e 59 secondi. Ignora etichette come `4K`, separatori misti e durate con secondi fuori intervallo come `2.60`.

## Inviti e server

La #518 (`845ae9f4`) limita ai sistemi POSIX il controllo dei permessi `0600` sul file degli inviti. I test su Windows continuano a verificare il recupero della prenotazione e il riuso dell’invito dopo un errore di scrittura. Il codice del server e la configurazione di deploy restano quelli della 1.0.27. La lettura anticipata dei flussi (#529) resta disattivata.

## Validazione locale

| Ambiente | Risultato |
| --- | --- |
| Gradle su Windows | Build di debug riuscita. Android ha superato 262 test e ne ha saltato 1. Desktop ha superato 275 test e ne ha saltati 2. |
| Java 21 su Linux | Superati 45 test, inclusi i casi sui permessi saltati su Windows e i controlli su paginazione, gesti e durate. |
| Emulatore Android 16 offline | Superati 5 test su selezione della qualità in Media3, diagnostica e impostazioni. |
| Python | Su 648 test, 646 superati su Windows e 645 su Linux. Linux ha coperto i due casi POSIX e glibc. Windows ha coperto i tre casi Caddy. |
| Web | Superati 79 test Node e il controllo rigoroso delle 807 chiavi di traduzione. |

Il test TV usa l’interfaccia Compose su desktop. Il test Media3 verifica i parametri di selezione con un file audio locale. I test dei gesti controllano il confine dell’area riservata. Restano da provare lo streaming 4K e i gesti su un telefono fisico.
