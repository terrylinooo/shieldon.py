import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'The sync state cannot be read. Run "shieldon migrate".',
  'secret.hintConfig': 'Comes from the settings given in code (static_settings), not stored here. A value entered here is stored encrypted and never shown again.',
  'logo.configured': 'Set in panel.logo_url',
  'system.intro': 'How this install is set up and whether it is healthy, without opening the configuration or running a command. Read only: nothing on this page changes a setting.',
  'system.healthIntro': 'The health checks, run each time this page loads, without network calls.',
  'system.healthNetworkIntro': 'The health checks with the network: each edge firewall was asked for its list.',
  'system.envVar': 'Environment:',
  'system.storageIntro': 'The short-lived counters are kept in the counters store (counters.driver); the rules, the firewall log and the settings in the database (database.driver). Starting the counters over lifts no ban.',
  'system.storage.settings.what': 'What was changed on the Settings page, over the settings given in code (static_settings).',
  'system.storage.status.per_request': 'This process only',
  'system.storage.hint.per_request': 'Kept in this process\'s memory ({driver}): lost when it ends, and each worker process keeps its own. Set database.driver to sqlite on a single server, or to mysql or pgsql on several.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Server interface',
  'system.row.app_key': 'Panel secret key',
};

export default port;
