# Come la Home usa gli interessi video

Il server estrae fino a 12 parole dal titolo e considera fino a 15 tag del video, oltre agli hashtag e alla categoria. Applica un dizionario di esclusioni. Il filtro riconosce le forme dei verbi inclusi nel dizionario e può lasciar passare verbi che mancano.

Una visione completa vale +1 per il canale e il Mi piace aggiunge +2. Per ogni evento positivo, una parola nel titolo riceve al massimo +0,2 e un tag +0,1. Se compaiono entrambi, vale il titolo. Le visioni brevi e i Non mi piace possono abbassare il punteggio.

## Conferma di un interesse

Il server conserva per ciascun termine fino a sei impronte di video distinti con segnali positivi. Rivedere un video può cambiare il punteggio senza aumentare il numero di conferme. Un segnale negativo rimuove la relativa impronta.

| Video distinti | Stato sul web | Ricerca automatica |
| --- | --- | --- |
| 0 | Da confermare | No |
| 1–2 | Occasionale | No |
| 3–5 | Emergente | Sì, se il punteggio è positivo |
| 6 | Consolidato | Sì, se il punteggio è positivo |

I vecchi punteggi aggregati non dimostrano quante visualizzazioni distinte li hanno generati. Per i termini automatici senza altre fonti, la Home aspetta tre conferme prima di usarli anche per ordinare i risultati. Il Takeout e le preferenze manuali possono orientare l’ordine senza generare ricerche da soli. Gli Shorts hanno un profilo separato quando la separazione è attiva.

La Home considera fino a 15 argomenti e ne estrae fino a tre. Privilegia il termine con il punteggio maggiore fra quelli che condividono una parola significativa oppure almeno due video e due terzi del gruppo più piccolo. È una stima della somiglianza. Due sinonimi con video diversi possono restare separati. La ricerca non aggiunge il termine cercato ai tag dei risultati.
