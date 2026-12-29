# Prompt per il tuo agente AI

[In English](agent.md)

Facoltativi: l'app si installa e si configura anche da sola. Apri Claude Code, Codex o un altro agente **nella cartella di GPU Taxi Cloud**, copia il prompt che ti serve e incollalo.

Se l'app mostra un errore, premi **Copia per un agente AI** accanto al messaggio: il testo contiene già l'errore, lo stato e le ultime righe del registro, senza il tuo account.

## Installa

```text
Installa GPU Taxi Cloud da questa cartella

Come muoverti
1. Leggi README.it.md e la "Mappa per l'agente" in docs/agent.it.md
2. Controlla se ci sono uv e il client OpenSSH. Se manca qualcosa, dimmi cosa e chiedimi conferma prima di installarlo
3. Su Windows esegui install.ps1, su macOS e Linux install.sh
4. Controlla che http://127.0.0.1:8099/api/ping risponda e che su Windows ci sia l'icona sul desktop
5. Guidami nelle tre schermate dell'app, un passo alla volta

Regole
- A Google accedo io: non chiedermi password, codici o token
- Non attivare fatturazione o prove gratuite di Google Cloud
- Non accendere la GPU: consuma le mie unità di calcolo

Alla fine dimmi cosa hai fatto, cosa hai verificato e cosa resta a me
```

## Accesso e progetto Google

```text
GPU Taxi Cloud si ferma all'accesso o alla preparazione di Colab: aiutami a passare

Cosa leggo sullo schermo: [scrivi qui il messaggio]

Come muoverti
1. Leggi la "Mappa per l'agente" in docs/agent.it.md, poi auth.py e project.py
2. Capisci dove siamo: accesso, permessi, termini di Google Cloud, progetto o saldo
3. Permessi mancanti: fammi ripetere l'accesso con tutte le caselle spuntate
4. Progetto appena creato: Google può metterci alcuni minuti, prima di cambiare altro aspettiamo e premiamo Riprova
5. Account di lavoro o di scuola: l'amministratore può bloccare Google Cloud, proponimi di provare con un account personale
6. Saldo a zero: servono un piano Colab o delle unità, non è un errore dell'app

Regole
- Le pagine di Google le uso io: tu dimmi cosa premere
- Non creare chiavi, account di servizio o fatturazione
- Non aprire il portachiavi di sistema e non mostrare token
```

## Collega Unsloth

```text
Aiutami a collegare Unsloth a GPU Taxi Cloud

Dati
- Base URL: http://127.0.0.1:8091/v1
- Modello: GPU Taxi Cloud
- Chiave API: non serve, se è obbligatoria va bene un testo qualsiasi

Come muoverti
1. Leggi http://127.0.0.1:8091/v1/models: deve rispondere anche a GPU spenta. Se non risponde, chiedimi di aprire GPU Taxi Cloud
2. Dimmi un passo alla volta cosa premere in Unsloth: Impostazioni, Fornitori di modelli, llama.cpp, Base URL, Load available models, Add provider
3. Se il collegamento esiste già, fammelo aprire con la matita e controllare: niente doppioni
4. Fammi verificare che GPU Taxi Cloud compaia in Seleziona modello, Modelli connessi

Regole
- Non modificare file o database di Unsloth e non cancellare altri fornitori
- "Nessuna GPU accesa" in chat è normale a GPU spenta: il collegamento è giusto
- Non accendere la GPU senza chiedermelo
```

## Scegli il modello

```text
Aiutami a scegliere il modello per GPU Taxi Cloud

Mi serve per: [per esempio programmare, scrivere testi, riassumere documenti]
Lingua: italiano
Unità di calcolo che ho: [il numero in alto nell'app]

Regole
- Solo modelli GGUF pubblici su Hugging Face, senza autorizzazioni da chiedere
- Il modello più circa 1 GB deve entrare nella memoria della GPU: L4 24 GB, A100 40 GB, G4 96 GB. Per chat lunghe lascia più spazio
- Preferisci versioni Q4 o superiori
- Consumo in unità l'ora: L4 2,73, A100 9,59, G4 circa 13

Proponi due scelte, una economica e una più potente
Per ognuna indica repository, versione, GB, GPU consigliata e quante ore ottengo con le mie unità
Controlla su Hugging Face che esistano davvero: se non puoi farlo, dimmelo
```

## La GPU non si accende

```text
In GPU Taxi Cloud la GPU non si accende o il modello non parte: trova la causa

Cosa leggo sullo schermo: [scrivi qui il messaggio]

Come muoverti
1. Leggi la "Mappa per l'agente" in docs/agent.it.md
2. Controlla subito se una GPU è rimasta accesa, con il comando "status" della mappa. Se lo è, dimmelo prima di tutto
3. Leggi data/app.log e riconosci il caso:
   - nessuna GPU libera: è Google, riproviamo più tardi o con un'altra GPU
   - non concessa: il mio piano non la include
   - out of memory: serve un modello più piccolo o una chat più corta
   - download fermo: controlla che il file esista ancora su Hugging Face
4. Spiegami la causa e proponi una sola prova alla volta

Regole
- Ogni accensione consuma unità: chiedimi conferma e dimmi quanto costa all'ora
- Non cambiare progetto Google o chiave SSH per tentativi
```

## Il collegamento cade

```text
GPU Taxi Cloud accende la GPU ma il collegamento con il mio computer non si apre o cade

Come muoverti
1. Leggi la "Mappa per l'agente" in docs/agent.it.md, poi data/ssh.log e data/app.log
2. Controlla che esistano ssh e la chiave gpu_taxi_cloud_ed25519 con il suo file .pub. Non mostrarne il contenuto
3. Guarda se antivirus, firewall, VPN o rete aziendale bloccano ssh o le connessioni WebSocket verso Google
4. La prova più semplice è un'altra rete, per esempio quella del telefono: proponimela prima di toccare le impostazioni
5. Se il PC era in sospensione, aspetta un minuto: l'app riapre il collegamento da sola

Regole
- Non spegnere antivirus o firewall: se serve un'eccezione, spiegami quale e la aggiungo io
- Non aprire porte sul router e non usare tunnel di altri servizi
- Se la prova dura a lungo ricordami che la GPU consuma
```

## Risposte lente o strane

```text
Con GPU Taxi Cloud le risposte sono lente, strane o si interrompono

Modello, GPU e lunghezza della chat: [li trovi nell'app]
Velocità che vedo nell'app: [token al secondo]

Come muoverti
1. Fammi fare la stessa domanda nella Chat nel browser dell'app e in Unsloth: se solo Unsloth è lento, il problema è nelle sue impostazioni o negli strumenti attivi
2. Confronta la velocità con la grandezza del modello e la GPU: un modello più grande della memoria della T4 è lento per forza
3. Parole strane o lingue mescolate: di solito la versione è troppo compressa, prova Q4 o superiore
4. Risposte tagliate o chat che si ferma: spesso è finita la lunghezza della chat, scegline una maggiore e ricarica il modello
5. Alcuni modelli ragionano prima di rispondere: attesa lunga non vuol dire bloccato

Cambia una cosa alla volta e dimmi cosa è migliorato
```

## Aggiorna o sposta l'app

```text
Aiutami ad aggiornare GPU Taxi Cloud, o a spostarla in un'altra cartella

Come muoverti
1. Controlla che la GPU sia spenta e chiedimi di chiudere l'app dalle Impostazioni
2. Fai una copia di taxi_config.json e della cartella data: contengono le mie impostazioni
3. Aggiornamento: scarica la versione nuova solo dalla pagina GitHub del progetto, estraila sopra questa cartella e sostituisci i file
4. Spostamento: sposta la cartella intera. Se il punto 5 non riesce, cancella solo la sottocartella .venv, che viene ricreata, e ripetilo
5. Esegui di nuovo install.ps1, o install.sh, così anche l'icona punta al posto giusto
6. Controlla la versione nelle Impostazioni e che account e modelli ci siano ancora

Regole
- Chiedimi conferma prima di cancellare qualcosa
- Se ho modificato dei file, dimmelo prima di sostituirli
```

## Mappa per l'agente

Questa parte è per l'agente, non serve copiarla.

L'app gira tutta su questo computer: `pannello 8099` e `indirizzo per le chat 8091`, poi un tunnel SSH locale sulla porta 18092 verso llama-server sul computer di Google Colab. Le porte possono essere cambiate in `taxi_config.json`.

| Problema | File | Controllo |
| --- | --- | --- |
| L'app non si apre | `gpu_taxi_cloud/launcher.py`, `data/app.log` | `GET http://127.0.0.1:8099/api/ping`. Se una porta è occupata da un altro programma, trova quale e chiedi all'utente |
| Accesso, permessi | `gpu_taxi_cloud/auth.py` | L'accesso sta nel portachiavi di sistema: non leggerlo |
| Progetto Google | `gpu_taxi_cloud/project.py` | Un progetto nuovo può rispondere 403 per alcuni minuti |
| GPU, motore, download | `gpu_taxi_cloud/colab.py`, `data/app.log` | Le righe `colab:` arrivano dal computer di Google |
| Tunnel | `gpu_taxi_cloud/colab.py`, `data/ssh.log` | L'app riapre il tunnel da sola: guarda perché si chiude. `already-active-session` vuol dire che la GPU è già collegata a un altro computer: Colab accetta un collegamento alla volta |
| Indirizzo per le chat, spegnimento automatico | `gpu_taxi_cloud/server.py` | `GET http://127.0.0.1:8091/v1/models` risponde anche a GPU spenta |
| Elenco dei modelli | `gpu_taxi_cloud/models.py`, `gpu_taxi_cloud/folders.py` | Servono file GGUF che esistono anche su Hugging Face |
| Pagina | `gpu_taxi_cloud/web/` | Dopo una modifica chiudi e riapri l'app |

Comandi, dalla cartella dell'app. Su macOS e Linux usa `.venv/bin/python`:

```sh
.venv\Scripts\python.exe taxi.py status   # solo lettura: saldo e GPU accese
.venv\Scripts\python.exe taxi.py stop     # spegne la GPU e verifica, chiedi prima
.venv\Scripts\python.exe tests\test_app.py        # prove con un Colab finto, nessun costo
```

Da sapere:

- `data/runtime.json` ricorda la GPU accesa: **non cancellarlo**, o l'app potrebbe perderla mentre consuma
- `http://127.0.0.1:8099/api/status` contiene email e progetto dell'utente: non copiarli in segnalazioni pubbliche
- Usa solo l'API ufficiale già presente nel codice: non aggirare i limiti di Colab
- Dopo una correzione esegui i test. Se il problema è dell'app, proponi all'utente una segnalazione su GitHub con passi, versione e righe del registro senza dati personali
