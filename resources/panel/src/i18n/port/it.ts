import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Impossibile leggere lo stato della sincronizzazione. Esegui "shieldon migrate".',
  'secret.hintConfig': 'Proviene dalle impostazioni passate nel codice (static_settings) e non è salvato qui. Un valore inserito qui viene salvato cifrato e non viene più mostrato.',
  'logo.configured': 'Impostato in panel.logo_url',
  'system.intro': 'Come è configurata questa installazione e se funziona correttamente, senza aprire la configurazione né eseguire comandi. Sola lettura: niente in questa pagina modifica un\'impostazione.',
  'system.healthIntro': 'I controlli di stato, eseguiti a ogni caricamento di questa pagina, senza chiamate di rete.',
  'system.healthNetworkIntro': 'I controlli di stato con la rete: a ogni firewall edge è stata chiesta la sua lista.',
  'system.envVar': 'Ambiente:',
  'system.storageIntro': 'I contatori di breve durata sono conservati nell\'archivio dei contatori (counters.driver); le regole, il log del firewall e le impostazioni nel database (database.driver). Azzerare i contatori non revoca alcun blocco.',
  'system.storage.settings.what': 'Ciò che è stato modificato nella pagina Impostazioni, al posto delle impostazioni passate nel codice (static_settings).',
  'system.storage.status.per_request': 'Solo questo processo',
  'system.storage.hint.per_request': 'Conservato nella memoria di questo processo ({driver}): si perde quando termina, e ogni processo worker tiene il proprio. Imposta database.driver su sqlite con un solo server, oppure su mysql o pgsql con più server.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Interfaccia del server',
  'system.row.app_key': 'Chiave segreta del pannello',
  'blocklist.keepBanNote': 'never_block viene quindi salvato nel database con l’intero elenco in vigore: una modifica successiva a static_settings si applica solo dopo “Usa il valore di configurazione” nella pagina Firewall edge.',
  'ranges.manualList': '{edge} pubblica il suo elenco a un indirizzo diverso ogni settimana: scarica il più recente e aggiungi i suoi intervalli qui sotto.',
  'components.how.config': 'Le fasi passate a build(stages=...) stabiliscono l’ordine predefinito e vengono eseguite attive (pipeline.enabled e pipeline.disabled in static_settings possono attivare o disattivare le fasi); ciò che salvi qui lo sovrascrive fase per fase e “Torna alla configurazione” lo annulla. Le modifiche si applicano dalla richiesta successiva; un ordine con errori viene rifiutato.',
  'components.fromConfig': 'L’ordine è quello passato a build(stages=...) finché non ne salvi uno qui.',
  'components.resetConfirm': 'Annullare l’ordine e le attivazioni salvati qui? Dalla richiesta successiva torna a valere l’ordine passato a build(stages=...), e le attivazioni vengono da quell’elenco e da static_settings.',
  'components.resetDone': 'Dalla richiesta successiva la pipeline segue di nuovo l’ordine passato a build(stages=...).',
  'probes.intro': 'I gruppi e i relativi pattern sono forniti con Shieldon; static_settings può sostituirli (probes.catalogue) o integrarli (probes.extra). Nelle opzioni qui sopra puoi disattivare gruppi e aggiungere pattern ed eccezioni tuoi; un gruppo aggiunto da una versione successiva è attivo. Una route della tua app prevale su un pattern, ma una single-page app o una route catch-all risponde a ogni percorso: elenca come eccezioni i percorsi che serve davvero.',
  'help.edge.providers.google.credentials': 'La chiave JSON di un account di servizio con i soli permessi networksecurity.addressGroups.get, .update e networksecurity.operations.get. Il percorso di un file di chiave si può impostare solo in static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Invia i blocchi permanenti a Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF. Un valore salvato qui sostituisce quello di static_settings dalla sincronizzazione successiva; “Usa il valore di configurazione” lo ripristina.',
  'edgePage.proxyNone': 'Nessuna: l’IP del client lo stabilisce la VisitorFactory passata al middleware.',
  'edgePage.proxyHint': 'Si imposta nel codice (build(trusted_edge=...), il cui Setup.visitors() viene passato al middleware), non qui: un valore sbagliato assegnerebbe a ogni visitatore l’indirizzo della rete edge.',
  'settings.intro': 'Le modifiche si applicano dalla richiesta successiva. Un valore modificato qui sostituisce quello di static_settings; “Usa il valore di configurazione” lo ripristina.',
  'components.stored': 'Salvati qui al posto dei valori del codice: l’ordine, se è diverso da quello passato a build(stages=...), e le attivazioni contrassegnate da “Impostato qui”. Tutto il resto segue la configurazione.',
  'stage.rule_list.description': 'Applica i consensi e i blocchi della pagina Regole e di BanIp e AllowIp nel codice, oltre ai blocchi temporanei dei visitatori sottoposti a verifica. Un indirizzo consentito salta tutti i componenti successivi; uno bloccato temporaneamente viene sottoposto a verifica finché il blocco non scade o finché non supera il CAPTCHA. Una lettura dal database per richiesta.',
  'stage.honeypot.description': 'Blocca un client che richiede uno degli URL esca nascosti negli script dalla build del front-end (generati da TrapGenerator e scritti da TrapFile), con qualunque metodo. Nessuna persona li segue: li richiedono solo scanner e bot che estraggono URL dagli script. La richiesta viene respinta e l’indirizzo bloccato, per impostazione predefinita per un giorno. Una richiesta del browser fatta per un altro sito, ad esempio un’immagine nella pagina di qualcun altro, viene respinta ma non bloccata, a meno che tu non attivi questa opzione: così, per impostazione predefinita, nessuno può far bloccare i tuoi visitatori incorporando una trappola. Tienilo sotto la lista consentiti degli IP, le regole salvate e i crawler attendibili, che consentono ai loro visitatori di saltarlo; un client che dichiara di essere un crawler ma non può essere verificato viene bloccato al massimo per 10 minuti. Non fa nulla finché il file trappola non esiste. Controllato in memoria.',
  'stage.header.description': 'Respinge una richiesta in due casi: un header indicato in rules.header.deny (static_settings) contiene una delle stringhe associate, oppure un header dell’elenco Header obbligatori manca o è vuoto. Nomi degli header e stringhe vengono confrontati senza distinzione tra maiuscole e minuscole, e una stringa corrisponde in qualsiasi punto del valore, come testo semplice e non come espressione regolare. Entrambi gli elenchi sono vuoti per impostazione predefinita, quindi non respinge nulla finché non ne compili uno. Controllato in memoria.',
  'stage.cookie.description': 'Sottopone a verifica i client che continuano a richiedere pagine senza il cookie impostato da uno script nel browser. Richiede CookieFilter.script() nel layout, altrimenti ogni visitatore viene sottoposto a verifica dopo poche richieste.',
  'stage.multi_session.description': 'Sottopone a verifica un client che apre più sessioni di quelle consentite, come fanno i bot che scartano i cookie. Richiede di passare al middleware di Shieldon una funzione session_id che legga l’ID di sessione; le persone dietro uno stesso indirizzo condiviso condividono il limite.',
  'help.edge.sync_on_change': 'Altrimenti le modifiche vengono inviate solo dalla sincronizzazione programmata shieldon edge-sync.',
  'system.storage.custom': 'Uno store dell’app, passato al posto di quello di Shieldon:',
  'system.storage.hint.undefined': 'Lo store o la connessione non è impostato nella configurazione (database.driver, counters.driver); i controlli di integrità qui sotto forniscono più dettagli.',
  'apiDocs.mcp.limit.never_block': 'gli indirizzi del server stesso (edge.never_block);',
  'system.configCached': 'La configurazione (ShieldonConfig e le sue variabili SHIELDON_) viene letta all’avvio del processo, quindi una modifica ha effetto solo dopo un riavvio.',
  'system.routesCached': 'Le route del pannello vengono fissate all’avvio del processo, quindi attivare o disattivare il pannello ha effetto solo dopo un riavvio.',
  'mcp.status.not_routed': 'Non ancora disponibile nella versione Python',
  'mcp.disabledHint': 'La versione Python non ha ancora un server MCP: arriverà in una versione successiva.',
  'mcp.notInstalledHint': 'La versione Python non ha ancora un server MCP: arriverà in una versione successiva.',
  'mcp.notRoutedHint': 'La versione Python non ha ancora un server MCP: arriverà in una versione successiva.',
  'mcp.install': 'Server MCP: non ancora disponibile nella versione Python',
  'system.hint.restNotRouted': 'La versione Python non espone ancora l’API REST: arriverà in una versione successiva.',
  'system.state.not_routed': 'Non ancora disponibile nella versione Python',
  'system.state.auth_mode.gate': 'Gli utenti dell’app (non ancora disponibile nella versione Python)',
  'system.row.mcp_package': 'Supporto MCP installato',
  'apiDocs.status.not_routed': 'Non ancora disponibile nella versione Python',
  'apiDocs.disabledHint': 'La versione Python non espone ancora l’API REST. Ecco cosa esporrà quando arriverà.',
  'apiDocs.notRoutedHint': 'La versione Python non espone ancora l’API REST: arriverà in una versione successiva.',
  'apiDocs.mcp.noSchemas': 'La versione Python non ha ancora un server MCP, quindi gli strumenti sono elencati senza i loro parametri.',
};

export default port;
