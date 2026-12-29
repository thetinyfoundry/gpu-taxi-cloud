# Usa GPU Taxi Cloud in Unsloth

[In English](unsloth.md)

## Collegalo una volta

Puoi farlo anche a GPU spenta. GPU Taxi Cloud deve essere aperta.

1. In Unsloth apri **Impostazioni**, poi **Fornitori di modelli**
2. In **Search providers** scrivi **llama.cpp** e aprilo
3. Incolla `http://127.0.0.1:8091/v1` in **Base URL**. Se la chiave API è obbligatoria, scrivi un testo qualsiasi
4. Premi **Load available models** e seleziona **GPU Taxi Cloud**
5. Premi **Add provider**

Il testo grigio `http://localhost:9931/v1` dentro **Base URL** è solo un esempio: il campo è vuoto finché non incolli l'indirizzo.

Se hai già un collegamento da correggere, aprilo con la matita, incolla l'indirizzo, controlla che il modello sia `GPU Taxi Cloud` e premi **Save provider**.

## Ogni volta

1. In GPU Taxi Cloud scegli modello e GPU, poi premi **Accendi la GPU**. Il primo caricamento può richiedere alcuni minuti, perché Colab scarica il modello
2. In una chat di Unsloth apri **Seleziona modello**, poi **Modelli connessi**, e scegli **GPU Taxi Cloud**
3. Quando hai finito premi **Spegni la GPU**

Il nome in Unsloth resta lo stesso quando cambi modello o GPU: non c'è nulla da riconfigurare.

## Se qualcosa non va

| Cosa vedi | Cosa fare |
| --- | --- |
| **Base URL is required for this provider** | Il campo **Base URL** è vuoto: incolla `http://127.0.0.1:8091/v1` |
| **Load available models** non trova nulla | Controlla che GPU Taxi Cloud sia aperta e che l'indirizzo finisca con `/v1` |
| "Nessuna GPU accesa" nella chat | Accendi la GPU in GPU Taxi Cloud e aspetta che il taxi arrivi al tuo computer |
| Le chat lunghe si interrompono | Scegli una lunghezza maggiore in GPU Taxi Cloud, poi ricarica il modello |
| Parole strane o lingue mescolate | Il modello è troppo compresso: scegli una versione con Q4 o superiore nel nome |
| Più lento in Unsloth che nella chat del browser | Unsloth può inviare impostazioni e strumenti aggiuntivi a ogni richiesta: disattiva quelli che non ti servono e confronta |

## I tuoi modelli

GPU Taxi Cloud trova da sola i modelli GGUF scaricati con Unsloth, Hugging Face e LM Studio, anche se hai cambiato cartella nelle impostazioni di Unsloth. Per un'altra cartella: **Cambia**, **I tuoi**, **Cartelle controllate**.

Dal tuo computer non viene caricato nulla: l'app legge solo i nomi, poi Colab scarica lo stesso file da Hugging Face. Per questo un modello che esiste solo sul tuo computer, o in un repository privato, non si può usare.

A ogni accensione Google assegna un computer nuovo e vuoto, quindi il modello viene scaricato di nuovo. Finché la GPU resta accesa non serve altra attesa.

Guida di Unsloth: [Connections](https://unsloth.ai/docs/integrations/connections).
