# Notifiche per canale

Apri **Iscritto** nella pagina di un canale oppure **Notifiche per canale** nelle impostazioni. Sul web il menu **Iscritto** modifica solo il canale aperto. **Tutte** e **Nessuna** si applicano subito. Per **Personalizzate**, imposta i filtri nel menu e premi **Salva**. Nelle impostazioni puoi scegliere fra tutti i canali.

1. **Tutte** mantiene gli avvisi ordinari. Gli Shorts restano esclusi.
2. **Personalizzate** cerca nei titoli le frasi indicate in **Includi solo**. Basta una corrispondenza, senza distinguere maiuscole e minuscole. Separa le frasi con virgole. Per esempio, con `poker, short deck` e `live` in **Escludi**, «Short Deck live» viene scartato.
3. **Nessuna** silenzia il canale. I video rimangono nelle iscrizioni.

Se lasci vuoto **Includi solo**, il filtro cerca parole di almeno quattro caratteri presenti nei titoli di almeno due video diversi tra gli ultimi 100 della cronologia disponibile. Ignora alcune parole comuni e applica sempre le esclusioni. Senza corrispondenze non invia avvisi. Ogni campo accetta fino a 120 caratteri e non ammette la barra verticale.

## Video e dirette sul web

La campanella mostra «ha caricato» per un video. Se la scheda Live del canale conferma che un annuncio nelle iscrizioni riguarda una trasmissione futura, compare **Diretta programmata**. Quando il server rileva l’avvio, **In diretta** appare in rosso. La stessa voce torna tra le novità anche se hai già letto l’annuncio.

Il tempo indicato per una diretta parte dal primo rilevamento del server. Può differire dall’orario effettivo di inizio. Quando apri la campanella, il browser chiede al server gli ultimi dati disponibili. Il server aggiorna periodicamente le iscrizioni. Se manca una conferma, il titolo e la miniatura da soli non fanno scattare l’avviso di diretta.

Al riavvio, il server dà priorità ai canali con pubblicazioni recenti senza durata. Verifica lo stato nella scheda Live anche quando YouTube mostra «Upcoming» su un’etichetta generica. La durata mancante, da sola, non identifica una diretta.

## Video e dirette su Android

La campanella e gli avvisi di sistema distinguono i video dalle dirette. Quando Android rileva l’inizio di una **Diretta programmata**, la campanella la mostra come **In diretta** fra le novità, anche se hai già letto l’annuncio. Se l’avviso è ancora sul telefono, la diretta lo sostituisce. Il comando **Guarda più tardi** resta disponibile.

L’app verifica lo stato nella scheda Live di YouTube. Gli avvisi di sistema richiedono il permesso per le notifiche e arrivano quando l’app è in secondo piano. Il controllo è programmato ogni 15 minuti e Android può rinviarlo. Al primo controllo l’app memorizza le voci presenti senza inviare avvisi arretrati.

## Sincronizzazione

Aggiorna prima il server, poi i client. Accedi con lo stesso account e abilita la sincronizzazione delle preferenze. I profili locali e la modalità bambini restano esclusi. Le preferenze si aggiornano al successivo scambio con il server. Due modifiche su canali diversi si sommano. Sullo stesso canale vale l'ultima modifica ricevuta.

Il server conserva le regole in `preferences.json` sotto `bellRules`, indicizzate per ID canale. I valori sono `all`, `none` o `auto:inclusioni|esclusioni`. Il client importa i silenziamenti precedenti come `none`. Lo stato di lettura, i permessi di sistema e la visibilità della campanella rimangono locali. Cronologie diverse possono produrre selezioni automatiche diverse.
