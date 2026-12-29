[English](README.md) · **Italiano**

![GPU Taxi Cloud](brand/gpu-taxi-banner.svg)

[![Versione](https://img.shields.io/badge/versione-1.2.1%20beta-F5A623?style=flat-square)](https://github.com/thetinyfoundry/gpu-taxi-cloud/releases/latest)
![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-1A1B1D?style=flat-square)
[![Download](https://img.shields.io/github/downloads/thetinyfoundry/gpu-taxi-cloud/total?style=flat-square&label=download&color=F5A623)](https://github.com/thetinyfoundry/gpu-taxi-cloud/releases)
[![Licenza](https://img.shields.io/badge/licenza-MIT%20%2B%20Commons%20Clause-1A1B1D?style=flat-square)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-Sostieni-FFDD00?style=flat-square&logo=buymeacoffee&logoColor=000000)](https://buymeacoffee.com/1berimhy9m)

**Beta.** Una GPU di Google Colab, consegnata a [Unsloth](https://unsloth.ai) sul tuo computer.

Scegli un modello e una GPU. L'app accende la GPU sul **tuo account Colab**, carica il modello e dà a Unsloth un indirizzo locale che non cambia mai. Un tassametro mostra quanto stai spendendo e la GPU si spegne da sola quando smetti di usarla.

- La GPU che chiedi, o nessuna: se è occupata l'app riprova da sola per circa 10 minuti, a costo zero e senza ripiegare su una T4
- Nessuna porta pubblica e nessun tunnel di terzi: il traffico passa dal collegamento SSH di Colab
- Funziona con ogni app compatibile OpenAI, non solo con Unsloth

![Scelta del modello e della GPU](docs/assets/choose-it.png)

![Il tassametro con la GPU accesa](docs/assets/meter-it.png)

Schermate della demo, con numeri di esempio. Progetto non ufficiale, non affiliato a Google né a Unsloth.

## Cosa serve

- Google Colab con **saldo positivo di unità di calcolo**, da un piano a pagamento o acquistate. Al 29 dicembre 2026 Google ne include [50 al mese con AI Plus, 200 con AI Pro, 1.000 o 2.000 con AI Ultra](https://one.google.com/about/google-ai-plans/), ma non durante la prova gratuita. Colab non consente questo collegamento sui runtime gratuiti
- [Unsloth](https://unsloth.ai) sul tuo computer: consigliato, meglio installarlo prima. Senza Unsloth puoi usare **Chat nel browser**, già inclusa
- Windows, macOS o Linux con [uv](https://docs.astral.sh/uv/) e il client OpenSSH. Su Windows l'installazione propone di aggiungere uv

## Installazione

**Windows**

1. Scarica [GPU-Taxi-Cloud-beta.zip](https://github.com/thetinyfoundry/gpu-taxi-cloud/releases/latest/download/GPU-Taxi-Cloud-beta.zip)
2. Clic destro sul file, **Estrai tutto**, in una cartella che non sposterai. Non avviare nulla da dentro il file ZIP
3. Apri la cartella estratta, poi quella che c'è dentro, e fai doppio clic su `install-windows`. Se Windows avvisa che il file arriva da Internet premi **Esegui**, oppure **Ulteriori informazioni** e **Esegui comunque**: prima puoi leggerlo con il Blocco note
4. Se chiede di installare uv scrivi **s** e premi Invio
5. L'app si apre da sola. Da quel momento usa solo l'icona **GPU Taxi Cloud** sul desktop

**macOS e Linux**: scarica lo stesso file, estrailo e apri il terminale nella cartella.

```sh
sh install.sh
```

## Primo avvio

Tre schermate, nessun file da modificare:

1. **Accedi con Google.** Si apre il browser e poi torni all'app. La pagina mostra il nome Google Auth Library: l'app accede con `google-colab-cli`, lo strumento pubblico di Google per Colab, e quello è il nome che porta. **Spunta tutte le caselle dei permessi**, anche lettura e scrittura di Colab
2. **Prepara Colab.** Google chiede un progetto Google Cloud a cui associare le richieste. L'app ne cerca uno con l'API di Colab già attiva, altrimenti lo crea con un clic. È gratuito e non viene collegata nessuna fatturazione
3. **Collega Unsloth.** Cinque passi con l'indirizzo pronto da copiare, e l'app ti avvisa quando il collegamento funziona

Se il tuo account non ha mai usato Google Cloud, Google chiede una volta di accettarne i termini: l'app apre la pagina e aspetta.

## Collega Unsloth

In Unsloth: **Impostazioni**, **Fornitori di modelli**, cerca **llama.cpp**, incolla `http://127.0.0.1:8091/v1` in **Base URL**, premi **Load available models**, seleziona **GPU Taxi Cloud**, premi **Add provider**.

La guida completa, con le soluzioni ai problemi più comuni, è in [docs/unsloth.it.md](docs/unsloth.it.md).

**Altre app**: stesso indirizzo, modello `GPU Taxi Cloud`, chiave API qualsiasi. Per Open WebUI in Docker Desktop sostituisci `127.0.0.1` con `host.docker.internal`.

## I tuoi modelli

L'app trova da sola i modelli GGUF scaricati con Unsloth, Hugging Face o LM Studio, e puoi aggiungere altre cartelle. Puoi anche cercare tra tutti i GGUF pubblici di Hugging Face. Il modello lo scarica Colab, non il tuo computer: per questo deve trovarsi su Hugging Face.

## Impostazioni

- **Si spegne da sola** dopo il tempo che scegli senza uso, e **limite di spesa** per ogni accensione
- **Avvisi** quando la GPU è pronta o si spegne, finché la finestra dell'app è aperta, anche ridotta a icona
- **GitHub**: ogni sei ore l'app controlla se c'è una versione nuova e legge le stelle, senza inviare nulla di tuo. Si può disattivare

## Aggiornare, spostare, togliere

- **Aggiornare**: chiudi l'app dalle impostazioni, estrai la versione nuova nella stessa cartella, sostituisci i file e fai doppio clic su `install-windows`. Accesso, impostazioni e corse passate restano
- **Spostare**: sposta la cartella e fai di nuovo doppio clic su `install-windows`
- **Togliere, su Windows**: spegni la GPU e fai doppio clic su `uninstall-windows` nella cartella dell'app. Controlla che la GPU sia spenta, poi elimina app, impostazioni, icona, accesso Google e chiave SSH dell'app. Restano Unsloth, i tuoi modelli e ogni altro file che hai messo nella cartella. La versione 1.2.0 non ce l'ha: prima aggiorna
- **Togliere, su macOS e Linux**: spegni la GPU, premi **Esci dall'account** e **Chiudi l'app**, poi cancella la cartella e i due file `~/.ssh/gpu_taxi_cloud_ed25519` e `~/.ssh/gpu_taxi_cloud_ed25519.pub`
- **Cosa resta fuori dal computer**: l'accesso nel [tuo account Google](https://myaccount.google.com/connections), con il nome Google Auth Library, e il progetto gratuito `GPU Taxi Cloud` se l'ha creato l'app. Togli l'accesso solo se non lo usano altri programmi. Restano anche uv e il suo Python, perché altri programmi possono usarli

## Facoltativo: fai fare a un agente AI

Non è necessario. Accanto a ogni errore l'app ha **Copia per un agente AI**, e in [docs/agent.it.md](docs/agent.it.md) trovi otto prompt pronti: installazione, accesso, Unsloth, scelta del modello, GPU che non parte, collegamento che cade, risposte lente, aggiornamento.

## Senza piano a pagamento: il notebook gratuito

[**Apri il notebook in Colab**](https://colab.research.google.com/github/thetinyfoundry/gpu-taxi-cloud/blob/main/notebook/gpu-taxi-free.it.ipynb?hl=it), accedi e premi **Runtime**, **Esegui tutte** (in inglese **Run all**). Prova un modello sulla T4 gratuita di Colab, con la chat **dentro il notebook**. Non si collega a Unsloth né ad altri programmi. Il file è [qui](notebook/gpu-taxi-free.it.ipynb). Google può non avere una GPU libera e può chiudere la sessione in qualsiasi momento.

## Costi e limiti

- La GPU consuma da quando viene assegnata a quando viene spenta, download compreso
- Lo spegnimento automatico funziona finché l'app è aperta. Prima di spegnere il computer, spegni la GPU
- Se un avvio fallisce e lascia la GPU accesa, l'app la spegne dopo 10 minuti
- Se Google non conferma lo spegnimento, l'app te lo dice e riprova da sola finché non riesce. Dopo una richiesta controlla anche, per mezz'ora, che non arrivi una GPU in ritardo
- Il limite di spesa conta da quando la GPU viene assegnata, download compreso
- Con lo spegnimento automatico su mai e nessun limite di spesa, niente spegne la GPU al posto tuo
- Se il PC va in sospensione la GPU resta accesa e consuma: al risveglio l'app la spegne, se è passato il tempo che hai scelto
- Colab accetta un collegamento alla volta: con l'app su due computer, il secondo aspetta e si collega quando il primo si scollega
- Usala per il tuo lavoro interattivo e non esporre l'indirizzo ad altri. Leggi le [FAQ di Colab](https://research.google.com/colaboratory/faq.html)
- Si basa su un'API Google `v1beta`, che può cambiare
- Sviluppata e usata su Windows. macOS e Linux sono previsti dal codice ma non ancora provati

**Il permesso Google Cloud è ampio**: vale per tutti i progetti Google Cloud di quell'account, non solo per quello usato qui. L'app lo usa solo per elencare i tuoi progetti, crearne uno e attivare l'API di Colab. Se nel tuo account hai progetti Google Cloud importanti, usane un altro.

Tabella delle GPU, sicurezza e sviluppo sono nel [README inglese](README.md).

## Sostieni il progetto

GPU Taxi Cloud è gratuito. Se ti è utile, lascia una stella o [offrimi un caffè](https://buymeacoffee.com/1berimhy9m). Qualcosa non funziona? [Apri una segnalazione](https://github.com/thetinyfoundry/gpu-taxi-cloud/issues), dopo aver controllato che non ci siano dati personali.

## Licenza

Il codice è pubblico. Puoi usarlo gratis, anche per lavoro, modificarlo e condividerlo. **Non puoi venderlo**, da solo o dentro un servizio a pagamento, senza un permesso scritto. Nome e logo restano riservati. Il testo che vale è in [LICENSE](LICENSE): MIT con Commons Clause.
