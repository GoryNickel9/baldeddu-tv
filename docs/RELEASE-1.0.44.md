# Baldeddu TV 1.0.44 · Server e web

- **Collegamenti.** Il lettore web blocca i link che mescolano barre iniziali e potrebbero portare a un sito esterno da commenti, descrizioni o post.
- **Backup.** Il ripristino sul server recupera anche i canali bloccati, conserva i nomi già presenti e rispetta il limite di 5.000 canali.
- **Iscrizioni.** Le dirette terminate recuperano la durata dalla scheda Live, anche quando il feed RSS si aggiorna nello stesso momento. Le dirette in corso, quelle programmate e gli Shorts mantengono il comportamento precedente.
- **Lingue.** Il server interpreta i conteggi abbreviati e i mesi in portoghese e le settimane in indonesiano. Riconosce correttamente la dicitura italiana «Mi piace».

## Verifiche

Sul Raspberry Pi 5, con risposte simulate, il server ha recuperato 40 durate su 40 senza richieste aggiuntive. Il tempo mediano di elaborazione per 40 canali è passato da 0,49 a 0,96 ms, esclusa la rete.

La lettura anticipata sul server (#529) resta disattivata. La versione dell’API resta 2.9.0. Per Android rimane disponibile la [1.0.43](https://github.com/GoryNickel9/baldeddu-tv/releases/tag/app-v1.0.43).
