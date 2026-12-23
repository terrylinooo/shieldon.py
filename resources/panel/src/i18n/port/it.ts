import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge} pubblica il suo elenco a un indirizzo diverso ogni settimana: aggiornalo con EdgeRanges.write() oppure modificalo qui sotto.',
  'components.how.config': 'static_settings stabilisce l’ordine e le attivazioni; ciò che salvi qui lo sovrascrive fase per fase e “Torna alla configurazione” lo annulla. Le modifiche si applicano dalla richiesta successiva; un ordine con errori viene rifiutato.',
  'components.fromConfig': 'L’ordine è quello di static_settings finché non ne salvi uno qui.',
  'components.resetConfirm': 'Annullare l’ordine e le attivazioni salvati qui? Dalla richiesta successiva tornerà a deciderli static_settings.',
  'components.resetDone': 'Dalla richiesta successiva la pipeline segue di nuovo static_settings.',
  'probes.intro': 'I gruppi e i relativi pattern sono forniti con Shieldon; static_settings può sostituirli (probes.catalogue) o integrarli (probes.extra). Nelle opzioni qui sopra puoi disattivare gruppi e aggiungere pattern ed eccezioni tuoi; un gruppo aggiunto da una versione successiva è attivo. Una route della tua app prevale su un pattern, ma una single-page app o una route catch-all risponde a ogni percorso: elenca come eccezioni i percorsi che serve davvero.',
  'help.edge.providers.google.credentials': 'La chiave JSON di un account di servizio con i soli permessi networksecurity.addressGroups.get, .update e networksecurity.operations.get. Il percorso di un file di chiave si può impostare solo in static_settings.',
};

export default port;
