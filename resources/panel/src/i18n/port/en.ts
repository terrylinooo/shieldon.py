import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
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
  'ranges.manualList': '{edge} publishes its list at a new address every week: download the latest one and add its ranges below.',
  'components.how.config': 'The stages given to build(stages=...) set the default order and run switched on (pipeline.enabled and pipeline.disabled in static_settings can switch stages on or off); what you save here goes over that stage by stage, and “Back to the configuration” forgets it. Changes apply from the next request; an order with an error is refused.',
  'components.fromConfig': 'The order is the one given to build(stages=...) until you save one here.',
  'components.resetConfirm': 'Forget the order and the switches saved here? From the next request the order given to build(stages=...) applies again, and the switches come from that list and static_settings.',
  'components.resetDone': 'The pipeline follows the order given to build(stages=...) again, from the next request.',
  'probes.intro': 'The groups and their patterns ship with Shieldon; static_settings can replace them (probes.catalogue) or add to them (probes.extra). Switch groups off, and add your own patterns and exceptions, in the options above; a group a later release adds is on. A route of your app wins over a pattern, but a single-page app or a catch-all route answers every path: list the paths it really serves as exceptions.',
  'help.edge.providers.google.credentials': 'The JSON key of a service account with only networksecurity.addressGroups.get, .update and networksecurity.operations.get. A path to the key file can only be set in static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Push permanent bans to Cloudflare, AWS WAF, Google Cloud Armor or Azure WAF. A value saved here replaces the one in static_settings from the next sync; “Use config value” brings that one back.',
  'edgePage.proxyNone': 'None: the VisitorFactory given to the middleware decides the client IP.',
  'edgePage.proxyHint': 'Set in code (build(trusted_edge=...), whose Setup.visitors() the middleware is given), not here: a wrong value would give every visitor the edge’s address.',
  'settings.intro': 'Changes apply from the next request. A value changed here replaces the one in static_settings; “Use config value” brings that one back.',
  'components.stored': 'Saved here over the defaults in code: the order, if it moved from the one given to build(stages=...), and the switches marked “Set here”. Everything else follows the configuration.',
  'stage.rule_list.description': 'Applies the allows and bans of the Rules page and of BanIp and AllowIp in code, and the temporary bans of challenged visitors. An allowed address skips every later component; a temporarily banned one is challenged until the ban ends or it passes the CAPTCHA. One database lookup per request.',
  'stage.honeypot.description': 'Bans a client that requests one of the decoy URLs your front-end build hides in its scripts (made by TrapGenerator and written by TrapFile), whatever the method. No person follows them: only scanners and bots that pull URLs out of scripts ask for them. The request is denied and the address banned, for a day by default. A browser\'s request made for another site, such as an image on someone else\'s page, is denied but not banned unless you switch that on, so by default nobody can get your visitors banned by embedding a trap. Keep it below the IP allow list, the stored rules and the trusted crawlers, which let their visitors skip it; a client claiming to be a crawler that could not be verified is banned for 10 minutes at most. Does nothing until the trap file exists. Checked in memory.',
  'stage.header.description': 'Denies a request in two cases: a header named in rules.header.deny (static_settings) contains one of its strings, or a header on the Required headers list is missing or blank. Header names and strings are compared without regard to letter case, and a string matches anywhere in the value, as plain text, not a regular expression. Both lists are empty by default, so it denies nothing until you fill one. Checked in memory.',
  'stage.cookie.description': 'Challenges clients that keep requesting pages without the cookie a script sets in the browser. Needs CookieFilter.script() in your layout, or every visitor is challenged after a few requests.',
  'stage.multi_session.description': 'Challenges a client that opens more sessions than allowed, as bots dropping their cookies do. Needs a session_id reader given to Shieldon’s middleware; people behind one shared address share the limit.',
  'help.edge.sync_on_change': 'Otherwise only the scheduled shieldon edge-sync pushes changes.',
  'system.storage.custom': 'The app\'s own store, given in place of Shieldon\'s:',
  'system.storage.hint.undefined': 'The store or connection is not set in the configuration (database.driver, counters.driver); the health checks below say more.',
  'apiDocs.mcp.limit.never_block': 'the server\'s own addresses (edge.never_block);',
  'system.configCached': 'The configuration (ShieldonConfig and its SHIELDON_ variables) is read when the process starts, so a change takes effect only after a restart.',
  'system.routesCached': 'The panel\'s routes are set when the process starts, so turning the panel on or off takes effect only after a restart.',
  'mcp.status.not_routed': 'Not available in this port yet',
  'mcp.disabledHint': 'This port has no MCP server yet: it comes in a later release.',
  'mcp.notInstalledHint': 'This port has no MCP server yet: it comes in a later release.',
  'mcp.notRoutedHint': 'This port has no MCP server yet: it comes in a later release.',
  'mcp.install': 'MCP server: not available in this port yet',
  'system.hint.restNotRouted': 'This port does not serve the REST API yet: it comes in a later release.',
  'system.state.not_routed': 'Not available in this port yet',
  'system.state.auth_mode.gate': 'The app\'s users (not available in this port yet)',
  'system.row.mcp_package': 'MCP support installed',
  'apiDocs.status.not_routed': 'Not available in this port yet',
  'apiDocs.disabledHint': 'This port does not serve the REST API yet. This is what it will serve once it does.',
  'apiDocs.notRoutedHint': 'This port does not serve the REST API yet: it comes in a later release.',
  'apiDocs.mcp.noSchemas': 'This port has no MCP server yet, so the tools are listed without their parameters.',
};

export default port;
