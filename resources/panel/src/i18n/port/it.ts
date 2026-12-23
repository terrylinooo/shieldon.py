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
};

export default port;
