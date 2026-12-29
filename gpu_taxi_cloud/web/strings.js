'use strict';
const STRINGS = {
  it: {
    settings: 'Impostazioni', close: 'Chiudi', general: 'Generali', history: 'Corse passate', logs: 'Registro', noLogs: 'Qui vedi ogni passaggio mentre accade', copyLogs: 'Copia registro',
    language: 'Lingua', logout: 'Esci dall’account', quit: 'Chiudi l’app', account: 'Account Google', project: 'Progetto Google', version: 'Versione', address: 'Indirizzo',
    spendMax: 'Limite di spesa per ogni accensione', spendNever: 'Nessun limite', spendUpTo: 'Spegni la GPU dopo {n} unità',
    notify: 'Avvisami quando la GPU è pronta o si spegne, se sto guardando un’altra finestra e questa è ancora aperta', notifyNo: 'Il browser ha bloccato gli avvisi: consentili dall’icona accanto all’indirizzo', newsReady: 'GPU pronta con {m}',
    githubOn: 'Controlla su GitHub se c\'è una nuova versione', newer: 'Nuova versione {v}', starTitle: 'Lascia una stella su GitHub', starCount: '{n} stelle su GitHub', coffee: 'Offrimi un caffè', report: 'Segnala un problema',
    issue: 'Cosa è successo\n\n\nCosa ti aspettavi\n\n\nVersione {v}, {os}\n\nPrima di inviare controlla che il testo non contenga email o altri dati personali',
    askAgent: 'Copia per un agente AI', limit: 'spenta al limite di spesa',
    copy: 'Copia', copied: 'Copiato', dismiss: 'Ho capito',
    balance: '<b>{n}</b> unità di calcolo', loading: 'Un momento', loadingSub: 'Controllo il tuo account e le GPU accese',
    offline: 'L’app è chiusa', offlineSub: 'Riaprila dall’icona sul desktop', offlineOn: 'La GPU era accesa e può consumare ancora: riapri subito l’app dall’icona sul desktop, si ricollega da sola e potrai spegnerla',

    off: 'Nessuna GPU accesa', offSub: 'Non stai spendendo nulla',
    change: 'Cambia', connect: 'Collega', guide: 'Istruzioni', loadThis: 'Carica questo', linked: 'Collegato', notLinked: 'Da collegare, basta un minuto',
    idle: 'Si spegne da sola', minutes: 'Dopo {n} minuti senza uso', never: 'Mai', context: 'Lunghezza della chat',
    ctx8192: 'Breve, 8 mila token', ctx16384: 'Normale, 16 mila token', ctx32768: 'Lunga, 32 mila token', ctx65536: 'Molto lunga, 65 mila token', ctx131072: 'Massima, 131 mila token',

    pickGpu: 'Quale GPU ti serve', fast: 'Più veloce', cheap: 'Più economica', auto: 'Automatica', then: ', poi ', none: 'Nessuna GPU regge questo modello',
    exact: 'Scegli una GPU precisa', perHour: '{n} unità l’ora', perHourAbout: 'circa {n} unità l’ora', hours: '{n} ore di saldo', notEnabled: 'Non disponibile',
    'tip_T4-HM': 'lenta', tip_L4: 'conveniente', tip_A100: 'veloce', 'tip_A100-80': 'per chat lunghe', tip_G4: 'per modelli enormi',
    start: 'Accendi la GPU', noteOne: '{n} unità l’ora finché resta accesa', noteAuto: 'Da {n} a {m} unità l’ora, secondo la GPU libera',
    noFit: '{model} occupa {w} GB: con i {v} della {gpu} non resta spazio per la chat', spill: 'Il modello supera la memoria della T4: funziona, ma molto più lento',

    stGpu: 'Cerco la GPU', stDownload: 'Scarico il modello', stLoad: 'Carico il modello', stReady: 'Pronta',
    waitGpu: 'Tempo di attesa: non spendi finché la GPU non arriva', cancelSearch: 'Annulla la ricerca', cancel: 'Annullo la ricerca', cancelSub: 'Aspetto la risposta all’ultima richiesta',
    ask_next: 'dopo', ask_asking: 'la sto chiedendo', ask_busy: 'nessuna libera', ask_no: 'non concessa', tryT4: 'Prova la T4, più lenta',
    stop: 'Spegni la GPU', stopping: 'Sto spegnendo', stoppingSub: 'Aspetto la conferma di Google',
    errOn: 'Qualcosa è andato storto', errOnSub: 'La GPU è ancora accesa e consuma: riprova o spegnila, altrimenti si spegne da sola dopo 10 minuti',
    spent: 'Unità spese', rate: 'All’ora', idleLeft: 'Si spegne tra',
    speed: 'Velocità', writing: 'Sta scrivendo', perSecond: 'token al secondo', noSpeed: 'Scrivi qualcosa in chat: la velocità appare qui', reading: 'Sta leggendo il tuo messaggio',
    tip: '{n} token al secondo, {w} token', barsLabel: 'Velocità delle ultime {n} risposte, massimo {m} token al secondo', barsNote: 'Ogni barra è una risposta, in giallo l’ultima',
    answers: 'Risposte', written: 'Token scritti', read: 'Token letti', average: 'Velocità media', memory: 'Memoria GPU', of: '{n} di {m} GB', left: 'Saldo per altre', leftHours: '{n} ore',
    now_gpu: 'Google sta cercando una GPU libera', why_gpu: 'Di solito basta meno di un minuto', why_pause: 'Ora sono tutte occupate: riprovo tra {n} secondi', why_again: 'Continuo a chiedere per circa 10 minuti, poi mi fermo',
    now_cancel: 'Mi fermo appena Google risponde', why_cancel: 'Può volerci mezzo minuto. Se nel frattempo arriva una GPU, la spengo subito',
    now_download: 'Colab scarica il modello', why_download: 'A ogni accensione Google ti dà un computer nuovo e vuoto, quindi il modello va scaricato di nuovo. Non passa dalla tua connessione',
    now_load: 'Il modello entra nella memoria della GPU', why_load: 'Manca poco: finché la GPU resta accesa, cambiare chat non richiede altre attese',
    now_taken: 'La GPU è in uso su un altro computer', why_taken: 'Colab accetta un collegamento alla volta. Usala lì, oppure spegnila e accendine una qui. Se spegni l\'altro computer, qui mi collego da sola', now_stopping: 'La GPU si sta spegnendo', why_stopping: 'I conteggi di questa corsa restano nelle impostazioni, in Corse passate',
    now_error: 'Il modello non è partito', why_error: 'Il motivo è nel registro qui sotto. Puoi scegliere un altro modello senza spegnere la GPU',
    useTitle: 'Usala in Unsloth', useWait: 'Quando la GPU è pronta', use1: 'In una chat apri <b>Seleziona modello</b>, poi <b>Modelli connessi</b>', use2: 'Scegli <b>{alias}</b> e scrivi',
    openClient: 'Apri Unsloth', openChat: 'Chat nel browser', here: 'Il tuo computer',

    pickModel: 'Modello', library: 'I tuoi', presets: 'Consigliati', search: 'Cerca', running: 'In uso',
    noModels: 'Nessun modello trovato su questo computer: scegline uno tra i consigliati o cercalo',
    foldersNote: 'L’app trova da sola i modelli di Unsloth, Hugging Face e LM Studio. Dal tuo computer non parte nulla: Colab li scarica da Hugging Face', folders: 'Cartelle controllate: {n}',
    folderPh: 'Percorso di un’altra cartella', add: 'Aggiungi', remove: 'Togli', folderFound: 'Modelli trovati: {n}', folderNone: 'Nessun modello nuovo. Le cartelle devono avere la forma autore/nome-GGUF/file.gguf, oppure cerca il modello per nome', hfPlaceholder: 'Nome del modello o link Hugging Face', hfHint: 'Cerca tra tutti i modelli GGUF pubblici di Hugging Face',
    hfSearching: 'Sto cercando', hfNone: 'Nessun modello GGUF con questo nome', hfDownloads: '{n} download', hfEmpty: 'Qui non c’è un GGUF completo',

    linkTitle: 'Collega la tua app', otherApps: 'Altre app', withAgent: 'Con un agente AI',
    link1: 'In Unsloth apri <b>Impostazioni</b>, poi <b>Fornitori di modelli</b>', link2: 'In <b>Search providers</b> scrivi <b>llama.cpp</b> e aprilo', link3: 'Incolla questo indirizzo in <b>Base URL</b>', linkHint: 'Il testo grigio già nel campo è solo un esempio: se non incolli l’indirizzo, Unsloth dà errore',
    link4: 'Premi <b>Load available models</b> e seleziona <b>{alias}</b>', link5: 'Premi <b>Add provider</b>',
    waiting: 'In attesa che Unsloth si colleghi', seen: 'Collegamento riuscito',
    otherIntro: 'Funziona con ogni app che accetta un indirizzo compatibile OpenAI, come Open WebUI', baseUrl: 'Indirizzo', modelId: 'Nome del modello', apiKey: 'Chiave API: lasciala vuota o scrivi un testo qualsiasi',
    agentIntro: 'Incolla questo testo in Claude Code, Codex o nel tuo agente', copyPrompt: 'Copia il testo',

    noHistory: 'Qui trovi durata e costo di ogni corsa', units: '{n} unità', pastTokens: '{n} token scritti', pastSpeed: '{n} al secondo', manual: 'spenta da te', idleReason: 'spenta per inattività', colab: 'chiusa da Google',

    sLogin: 'Accedi', sColab: 'Prepara Colab', sApp: 'Collega Unsloth',
    helloTitle: 'Una GPU di Google per i tuoi modelli', helloText: 'La accendi sul tuo account Google Colab e la usi dentro Unsloth, sul tuo computer',
    signIn: 'Accedi con Google', helloNote: 'Serve un piano Colab a pagamento o delle unità di calcolo. La pagina di accesso mostra il nome Google Auth Library: è quello dello strumento di Google che l’app usa per Colab', plans: 'Vedi i piani Colab',
    waitTitle: 'Continua nel browser', waitText: 'Scegli il tuo account e <b>spunta tutte le caselle</b> che Google ti mostra, anche lettura e scrittura di Colab. Senza, l’app non può accendere la GPU', reopen: 'Riapri la pagina', useCode: 'Accedi con un codice',
    codeText: 'Apri la pagina, <b>spunta tutte le caselle</b>, anche lettura e scrittura di Colab, e incolla qui il codice che ti mostra Google', openCode: 'Apri la pagina del codice', codePh: 'Codice di Google', confirm: 'Conferma',
    checkTitle: 'Controllo il tuo account', checkText: 'Cerco un progetto già pronto per Colab',
    projTitle: 'Prepara Colab con un clic', projText: 'Google chiede un progetto a cui associare le richieste. L’app ne crea uno sul tuo account: è gratuito e senza fatturazione', makeProject: 'Crea il progetto gratuito',
    useMine: 'Usane uno che ho già', useThis: 'Usa questo', retry: 'Riprova', otherAccount: 'Usa un altro account',
    makingTitle: 'Preparo il progetto', makingText: 'Un progetto nuovo diventa utilizzabile in qualche minuto. Puoi lasciare aperta questa pagina: va avanti da sola',
    termsTitle: 'Accetta i termini di Google Cloud', termsText: 'È la prima volta che usi Google Cloud con questo account: accetta i termini nella pagina che si apre, poi torna qui. Non attivare prove gratuite e non inserire carte', openCloud: 'Apri Google Cloud', accepted: 'Ho accettato, continua',
    sshTitle: 'Manca OpenSSH', sshText: 'Su Windows si aggiunge da Impostazioni, Sistema, Funzionalità facoltative, Client OpenSSH', again: 'Controlla di nuovo',
    moneyTitle: 'Servono unità di calcolo', moneyText: 'Google consente questo collegamento solo con un saldo positivo. Scegli un piano Colab o acquista delle unità, poi torna qui',
    appTitle: 'Collega Unsloth', appText: 'Si fa una volta sola, anche a GPU spenta', finish: 'Vai alle GPU', later: 'Lo faccio dopo',
  },
  en: {
    settings: 'Settings', close: 'Close', general: 'General', history: 'Past rides', logs: 'Log', noLogs: 'Every step appears here as it happens', copyLogs: 'Copy log',
    language: 'Language', logout: 'Sign out', quit: 'Close the app', account: 'Google account', project: 'Google project', version: 'Version', address: 'Address',
    spendMax: 'Spending limit for each ride', spendNever: 'No limit', spendUpTo: 'Turn the GPU off after {n} units',
    notify: 'Tell me when the GPU is ready or turns off, if I am looking at another window and this one is still open', notifyNo: 'The browser blocked notifications: allow them from the icon next to the address', newsReady: 'GPU ready with {m}',
    githubOn: 'Check GitHub for a new version', newer: 'New version {v}', starTitle: 'Leave a star on GitHub', starCount: '{n} stars on GitHub', coffee: 'Buy me a coffee', report: 'Report a problem',
    issue: 'What happened\n\n\nWhat you expected\n\n\nVersion {v}, {os}\n\nBefore sending, check that the text contains no email or other personal data',
    askAgent: 'Copy for an AI agent', limit: 'turned off at the spending limit',
    copy: 'Copy', copied: 'Copied', dismiss: 'Got it',
    balance: '<b>{n}</b> compute units', loading: 'One moment', loadingSub: 'Checking your account and any GPU left on',
    offline: 'The app is closed', offlineSub: 'Reopen it from the desktop icon', offlineOn: 'The GPU was on and may still be billing: reopen the app now from the desktop icon, it reconnects by itself and you can turn it off',

    off: 'No GPU is on', offSub: 'You are not spending anything',
    change: 'Change', connect: 'Connect', guide: 'Instructions', loadThis: 'Load this one', linked: 'Connected', notLinked: 'Not connected yet, it takes a minute',
    idle: 'Turns itself off', minutes: 'After {n} minutes unused', never: 'Never', context: 'Chat length',
    ctx8192: 'Short, 8K tokens', ctx16384: 'Normal, 16K tokens', ctx32768: 'Long, 32K tokens', ctx65536: 'Very long, 65K tokens', ctx131072: 'Maximum, 131K tokens',

    pickGpu: 'Which GPU do you need', fast: 'Fastest', cheap: 'Cheapest', auto: 'Automatic', then: ', then ', none: 'No GPU can hold this model',
    exact: 'Pick a specific GPU', perHour: '{n} units per hour', perHourAbout: 'about {n} units per hour', hours: '{n} hours of balance', notEnabled: 'Not available',
    'tip_T4-HM': 'slow', tip_L4: 'best value', tip_A100: 'fast', 'tip_A100-80': 'for long chats', tip_G4: 'for huge models',
    start: 'Turn on the GPU', noteOne: '{n} units per hour while it is on', noteAuto: '{n} to {m} units per hour, depending on which GPU is free',
    noFit: '{model} takes {w} GB: the {v} of the {gpu} leave no room for the chat', spill: 'The model exceeds the T4 memory: it works, but much slower',

    stGpu: 'Finding a GPU', stDownload: 'Downloading the model', stLoad: 'Loading the model', stReady: 'Ready',
    waitGpu: 'Waiting time: you spend nothing until the GPU arrives', cancelSearch: 'Cancel the search', cancel: 'Cancelling the search', cancelSub: 'Waiting for the answer to the last request',
    ask_next: 'next', ask_asking: 'asking now', ask_busy: 'none free', ask_no: 'refused', tryT4: 'Try the T4, slower',
    stop: 'Turn off the GPU', stopping: 'Turning off', stoppingSub: 'Waiting for Google to confirm',
    errOn: 'Something went wrong', errOnSub: 'The GPU is still on and billing: retry or turn it off, otherwise it turns off by itself after 10 minutes',
    spent: 'Units spent', rate: 'Per hour', idleLeft: 'Turns off in',
    speed: 'Speed', writing: 'Writing', perSecond: 'tokens per second', noSpeed: 'Write something in a chat: the speed appears here', reading: 'Reading your message',
    tip: '{n} tokens per second, {w} tokens', barsLabel: 'Speed of the last {n} answers, up to {m} tokens per second', barsNote: 'Each bar is an answer, the latest is yellow',
    answers: 'Answers', written: 'Tokens written', read: 'Tokens read', average: 'Average speed', memory: 'GPU memory', of: '{n} of {m} GB', left: 'Balance lasts', leftHours: '{n} hours',
    now_gpu: 'Google is looking for a free GPU', why_gpu: 'It usually takes less than a minute', why_pause: 'All taken right now: trying again in {n} seconds', why_again: 'I keep asking for about 10 minutes, then I stop',
    now_cancel: 'Stopping as soon as Google answers', why_cancel: 'It can take half a minute. If a GPU arrives in the meantime, it is turned off at once',
    now_download: 'Colab is downloading the model', why_download: 'Every time you turn a GPU on Google gives you a new, empty computer, so the model is downloaded again. It does not use your connection',
    now_load: 'The model is entering the GPU memory', why_load: 'Almost there: while the GPU stays on, switching chats needs no more waiting',
    now_taken: 'The GPU is in use on another computer', why_taken: 'Colab accepts one connection at a time. Use it there, or turn it off and start one here. If you shut the other computer down, this one connects by itself', now_stopping: 'The GPU is turning off', why_stopping: 'The numbers of this ride stay in the settings, under Past rides',
    now_error: 'The model did not start', why_error: 'The reason is in the log below. You can pick another model without turning the GPU off',
    useTitle: 'Use it in Unsloth', useWait: 'Once the GPU is ready', use1: 'In a chat open <b>Select model</b>, then <b>Connected models</b>', use2: 'Pick <b>{alias}</b> and start writing',
    openClient: 'Open Unsloth', openChat: 'Chat in the browser', here: 'Your computer',

    pickModel: 'Model', library: 'Yours', presets: 'Recommended', search: 'Search', running: 'Running',
    noModels: 'No models found on this computer: pick a recommended one or search',
    foldersNote: 'Models from Unsloth, Hugging Face and LM Studio are found automatically. Nothing is uploaded from your computer: Colab downloads them from Hugging Face', folders: 'Folders checked: {n}',
    folderPh: 'Path of another folder', add: 'Add', remove: 'Remove', folderFound: 'Models found: {n}', folderNone: 'No new models. Folders must look like author/name-GGUF/file.gguf, or search for the model by name', hfPlaceholder: 'Model name or Hugging Face link', hfHint: 'Search every public GGUF model on Hugging Face',
    hfSearching: 'Searching', hfNone: 'No GGUF model with this name', hfDownloads: '{n} downloads', hfEmpty: 'No complete GGUF in here',

    linkTitle: 'Connect your app', otherApps: 'Other apps', withAgent: 'With an AI agent',
    link1: 'In Unsloth open <b>Settings</b>, then <b>Model providers</b>', link2: 'In <b>Search providers</b> type <b>llama.cpp</b> and open it', link3: 'Paste this address into <b>Base URL</b>', linkHint: 'The grey text already in the field is only an example: without your address Unsloth shows an error',
    link4: 'Press <b>Load available models</b> and tick <b>{alias}</b>', link5: 'Press <b>Add provider</b>',
    waiting: 'Waiting for Unsloth to connect', seen: 'Connection works',
    otherIntro: 'Works with any app that accepts an OpenAI-compatible address, such as Open WebUI', baseUrl: 'Address', modelId: 'Model name', apiKey: 'API key: leave it empty or type anything',
    agentIntro: 'Paste this text into Claude Code, Codex or your agent', copyPrompt: 'Copy the text',

    noHistory: 'Duration and cost of every ride appear here', units: '{n} units', pastTokens: '{n} tokens written', pastSpeed: '{n} per second', manual: 'turned off by you', idleReason: 'turned off when idle', colab: 'closed by Google',

    sLogin: 'Sign in', sColab: 'Prepare Colab', sApp: 'Connect Unsloth',
    helloTitle: 'A Google GPU for your own models', helloText: 'You turn it on in your Google Colab account and use it inside Unsloth, on your computer',
    signIn: 'Sign in with Google', helloNote: 'You need a paid Colab plan or compute units. The sign-in page shows the name Google Auth Library: it belongs to the Google tool this app uses for Colab', plans: 'See Colab plans',
    waitTitle: 'Continue in your browser', waitText: 'Choose your account and <b>tick every box</b> Google shows, including read and write access to Colab. Without them the app cannot turn a GPU on', reopen: 'Open the page again', useCode: 'Sign in with a code',
    codeText: 'Open the page, <b>tick every box</b>, including read and write access to Colab, and paste here the code Google shows', openCode: 'Open the code page', codePh: 'Code from Google', confirm: 'Confirm',
    checkTitle: 'Checking your account', checkText: 'Looking for a project that is ready for Colab',
    projTitle: 'Prepare Colab in one click', projText: 'Google wants a project to attach requests to. The app creates one in your account: it is free and has no billing', makeProject: 'Create the free project',
    useMine: 'Use one I already have', useThis: 'Use this one', retry: 'Retry', otherAccount: 'Use another account',
    makingTitle: 'Preparing the project', makingText: 'A new project takes a few minutes to become usable. You can leave this page open: it goes on by itself',
    termsTitle: 'Accept the Google Cloud terms', termsText: 'This account has never used Google Cloud: accept the terms on the page that opens, then come back. Do not start free trials and do not enter cards', openCloud: 'Open Google Cloud', accepted: 'I accepted, continue',
    sshTitle: 'OpenSSH is missing', sshText: 'On Windows add it from Settings, System, Optional features, OpenSSH Client', again: 'Check again',
    moneyTitle: 'You need compute units', moneyText: 'Google allows this connection only with a positive balance. Choose a Colab plan or buy units, then come back',
    appTitle: 'Connect Unsloth', appText: 'You do this only once, even with the GPU off', finish: 'Go to the GPUs', later: 'I will do it later',
  },
};

/* Text the user pastes into a coding agent */
const PROMPTS = {
  it: s => `Collega la mia app di chat a GPU Taxi Cloud e controlla che funzioni.

Che cos'è: GPU Taxi Cloud gira sul mio computer e offre un indirizzo locale compatibile con le API OpenAI. Le risposte arrivano da una GPU accesa sul mio account Google Colab.

Dati del collegamento
- Base URL: ${s.endpoint}
- Modello: ${s.alias}
- Chiave API: non serve. Se il campo è obbligatorio scrivi un testo qualsiasi

Regole
- Non accendere la GPU: consuma le mie unità di calcolo. Se serve accesa, chiedimelo
- Non chiedermi password, codici o token di Google
- Non modificare database o file interni dell'app di chat: usa la sua interfaccia, oppure guidami un passo alla volta
- Non cancellare né modificare altri fornitori già presenti

Passi
1. Leggi ${s.endpoint}/models. Deve elencare "${s.alias}" anche a GPU spenta. Se non risponde, GPU Taxi Cloud è chiusa: chiedimi di aprirla
2. Se non te l'ho detto, chiedimi quale app di chat uso
3. Unsloth Desktop: Impostazioni, Fornitori di modelli (Settings, Model providers). In "Search providers" cerca llama.cpp e aprilo. Incolla il Base URL: il testo grigio nel campo è solo un esempio. Premi "Load available models", seleziona "${s.alias}", poi "Add provider". Se esiste già un collegamento a questo indirizzo, aprilo con la matita, controlla Base URL e modello e premi "Save provider"
4. Open WebUI: Impostazioni di amministrazione, Connessioni, aggiungi una connessione OpenAI. Se gira in Docker usa host.docker.internal al posto di 127.0.0.1
5. Altre app: scegli un fornitore "OpenAI compatible" o "Custom" e usa gli stessi dati

Verifica finale
- L'app di chat mostra "${s.alias}" tra i modelli
- A GPU spenta la chat risponde con l'errore 503 "Nessuna GPU accesa": è normale e il collegamento è corretto
- A GPU accesa invia "Ciao" e controlla che arrivi una risposta

Alla fine dimmi che cosa hai fatto, che cosa hai verificato e che cosa resta a me`,
  en: s => `Connect my chat app to GPU Taxi Cloud and check that it works.

What it is: GPU Taxi Cloud runs on my computer and offers a local address compatible with the OpenAI API. Answers come from a GPU turned on in my own Google Colab account.

Connection details
- Base URL: ${s.endpoint}
- Model: ${s.alias}
- API key: not needed. If the field is required, type anything

Rules
- Do not turn the GPU on: it spends my compute units. If you need it on, ask me
- Never ask me for Google passwords, codes or tokens
- Do not edit the chat app's database or internal files: use its interface, or guide me one step at a time
- Do not delete or change other providers that are already there

Steps
1. Read ${s.endpoint}/models. It must list "${s.alias}" even with the GPU off. If it does not answer, GPU Taxi Cloud is closed: ask me to open it
2. If I have not told you, ask me which chat app I use
3. Unsloth Desktop: Settings, Model providers. In "Search providers" look for llama.cpp and open it. Paste the Base URL: the grey text in the field is only an example. Press "Load available models", tick "${s.alias}", then "Add provider". If a connection to this address already exists, open it with the pencil, check the Base URL and the model, then press "Save provider"
4. Open WebUI: Admin settings, Connections, add an OpenAI connection. If it runs in Docker use host.docker.internal instead of 127.0.0.1
5. Other apps: choose an "OpenAI compatible" or "Custom" provider and use the same details

Final check
- The chat app lists "${s.alias}" among its models
- With the GPU off the chat answers with error 503 "No GPU is on": this is normal and the connection is correct
- With the GPU on, send "Hello" and check that an answer arrives

At the end tell me what you did, what you checked and what is left for me`,
};

/* Copied next to an error: what happened, how the app is made and how to move */
const HELP = {
  it: (s, what, log) => `GPU Taxi Cloud ha un problema sul mio computer: trova la causa e aiutami a risolverlo

Cosa vedo
${what || 'Scrivi qui cosa vedi'}

Dove siamo
- Versione ${s.version}, ${s.os}
- Stato: ${s.phase}${s.step ? ', ' + s.step : ''}, GPU ${s.session ? 'accesa' : 'spenta'}
- Cartella dell'app: ${s.home}
- Pannello: ${location.origin}, indirizzo per le chat: ${s.endpoint}

Come muoverti
1. Leggi docs/agent.it.md nella cartella dell'app: la sezione "Mappa per l'agente" dice quale file guarda quale problema e quali comandi sono sicuri
2. Parti dal messaggio e dal registro qui sotto, poi leggi data/app.log e data/ssh.log
3. Verifica una sola ipotesi alla volta e dimmi cosa la conferma
4. Spiegami la causa in parole semplici, poi proponi la correzione più piccola

Regole
- Se devi accendere la GPU, installare qualcosa o cambiare un file, chiedimelo prima: la GPU consuma le mie unità
- Se la GPU è accesa e non serve, ricordamelo subito
- Non chiedermi e non mostrare password, codici o token, non aprire il portachiavi di sistema
- Se non riesci a verificare qualcosa, dillo

Ultime righe del registro
${log || 'Vuoto'}`,
  en: (s, what, log) => `GPU Taxi Cloud has a problem on my computer: find the cause and help me fix it

What I see
${what || 'Write here what you see'}

Where we are
- Version ${s.version}, ${s.os}
- State: ${s.phase}${s.step ? ', ' + s.step : ''}, GPU ${s.session ? 'on' : 'off'}
- App folder: ${s.home}
- Dashboard: ${location.origin}, address for chats: ${s.endpoint}

How to move
1. Read docs/agent.md in the app folder: the section "Map for the agent" says which file to look at for each problem and which commands are safe
2. Start from the message and the log below, then read data/app.log and data/ssh.log
3. Check one hypothesis at a time and tell me what confirms it
4. Explain the cause in plain words, then propose the smallest fix

Rules
- If you need to turn the GPU on, install something or change a file, ask me first: the GPU spends my units
- If the GPU is on and not needed, remind me at once
- Never ask for or show passwords, codes or tokens, and do not open the system keyring
- If you cannot verify something, say so

Last lines of the log
${log || 'Empty'}`,
};
