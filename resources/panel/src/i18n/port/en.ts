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
  'blocklist.keepBanNote': 'never_block is then kept in the database with the whole list in force, so a later change to static_settings applies only after “Use config value” on the Edge firewalls page.',
  'ranges.manualList': '{edge} publishes its list at a new address every week: refresh it with EdgeRanges.write(), or edit it below.',
  'components.how.config': 'static_settings gives the order and the switches; what you save here goes over it stage by stage, and “Back to the configuration” forgets it. Changes apply from the next request; an order with an error is refused.',
  'components.fromConfig': 'The order is the one in static_settings until you save one here.',
  'components.resetConfirm': 'Forget the order and the switches saved here? static_settings decides them again from the next request.',
  'components.resetDone': 'The pipeline follows static_settings again, from the next request.',
  'probes.intro': 'The groups and their patterns ship with Shieldon; static_settings can replace them (probes.catalogue) or add to them (probes.extra). Switch groups off, and add your own patterns and exceptions, in the options above; a group a later release adds is on. A route of your app wins over a pattern, but a single-page app or a catch-all route answers every path: list the paths it really serves as exceptions.',
  'help.edge.providers.google.credentials': 'The JSON key of a service account with only networksecurity.addressGroups.get, .update and networksecurity.operations.get. A path to the key file can only be set in static_settings.',
};

export default port;
