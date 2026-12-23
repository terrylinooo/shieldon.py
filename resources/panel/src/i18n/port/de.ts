import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Der Synchronisierungsstatus kann nicht gelesen werden. Führen Sie „shieldon migrate“ aus.',
  'secret.hintConfig': 'Stammt aus den im Code übergebenen Einstellungen (static_settings) und wird nicht hier gespeichert. Ein hier eingegebener Wert wird verschlüsselt gespeichert und nie wieder angezeigt.',
  'logo.configured': 'In panel.logo_url festgelegt',
  'system.intro': 'Wie diese Installation konfiguriert ist und ob sie fehlerfrei läuft, ohne die Konfiguration zu öffnen oder einen Befehl auszuführen. Nur lesend: Nichts auf dieser Seite ändert eine Einstellung.',
  'system.healthIntro': 'Die Statusprüfungen, bei jedem Laden dieser Seite ausgeführt, ohne Netzwerkzugriffe.',
  'system.healthNetworkIntro': 'Die Statusprüfungen mit Netzwerk: Jede Edge-Firewall wurde nach ihrer Liste gefragt.',
  'system.envVar': 'Umgebung:',
  'system.storageIntro': 'Die kurzlebigen Zähler liegen im Zählerspeicher (counters.driver), die Regeln, das Firewall-Protokoll und die Einstellungen in der Datenbank (database.driver). Das Zurücksetzen der Zähler hebt keine Sperre auf.',
  'system.storage.settings.what': 'Was auf der Seite „Einstellungen“ geändert wurde, mit Vorrang vor den im Code übergebenen Einstellungen (static_settings).',
  'system.storage.status.per_request': 'Nur dieser Prozess',
  'system.storage.hint.per_request': 'Im Speicher dieses Prozesses gehalten ({driver}): Beim Beenden geht alles verloren, und jeder Worker-Prozess hält seine eigenen Daten. Setzen Sie database.driver auf einem einzelnen Server auf sqlite, auf mehreren auf mysql oder pgsql.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Server-Schnittstelle',
  'system.row.app_key': 'Geheimer Schlüssel des Panels',
  'blocklist.keepBanNote': 'never_block wird dann mit der gesamten geltenden Liste in der Datenbank gespeichert. Eine spätere Änderung in static_settings wirkt daher erst nach „Konfigurationswert verwenden“ auf der Seite „Edge-Firewalls“.',
  'ranges.manualList': '{edge} veröffentlicht seine Liste jede Woche unter einer neuen Adresse: Laden Sie die aktuelle herunter und fügen Sie ihre Bereiche unten hinzu.',
  'components.how.config': 'Die an build(stages=...) übergebenen Stufen legen die Standardreihenfolge fest und laufen eingeschaltet (pipeline.enabled und pipeline.disabled in static_settings können Stufen ein- oder ausschalten); was Sie hier speichern, hat Vorrang, Stufe für Stufe, und „Zurück zur Konfiguration“ verwirft es. Änderungen gelten ab der nächsten Anfrage; eine fehlerhafte Reihenfolge wird abgelehnt.',
  'components.fromConfig': 'Es gilt die an build(stages=...) übergebene Reihenfolge, bis Sie hier eine speichern.',
  'components.resetConfirm': 'Die hier gespeicherte Reihenfolge und die Schalter verwerfen? Ab der nächsten Anfrage gilt wieder die an build(stages=...) übergebene Reihenfolge, und die Schalter kommen aus dieser Liste und aus static_settings.',
  'components.resetDone': 'Die Pipeline folgt ab der nächsten Anfrage wieder der an build(stages=...) übergebenen Reihenfolge.',
  'probes.intro': 'Die Gruppen und ihre Muster werden mit Shieldon ausgeliefert; static_settings kann sie ersetzen (probes.catalogue) oder ergänzen (probes.extra). In den Optionen oben schalten Sie Gruppen aus und fügen eigene Muster und Ausnahmen hinzu; eine Gruppe, die eine spätere Version mitbringt, ist eingeschaltet. Eine Route Ihrer App hat Vorrang vor einem Muster, aber eine Single-Page-App oder eine Catch-all-Route beantwortet jeden Pfad: Tragen Sie die Pfade, die sie tatsächlich bedient, als Ausnahmen ein.',
  'help.edge.providers.google.credentials': 'Der JSON-Schlüssel eines Dienstkontos, das nur networksecurity.addressGroups.get, .update und networksecurity.operations.get hat. Ein Pfad zur Schlüsseldatei kann nur in static_settings festgelegt werden.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Übertragen Sie dauerhafte Sperren an Cloudflare, AWS WAF, Google Cloud Armor oder Azure WAF. Ein hier gespeicherter Wert ersetzt ab der nächsten Synchronisierung den Wert aus static_settings; „Konfigurationswert verwenden“ stellt diesen wieder her.',
  'edgePage.proxyNone': 'Keine: Die an die Middleware übergebene VisitorFactory bestimmt die Client-IP.',
  'edgePage.proxyHint': 'Wird im Code festgelegt (build(trusted_edge=...), dessen Setup.visitors() die Middleware erhält), nicht hier: Ein falscher Wert würde jedem Besucher die Adresse der Edge zuweisen.',
  'settings.intro': 'Änderungen gelten ab der nächsten Anfrage. Ein hier geänderter Wert ersetzt den Wert aus static_settings; „Konfigurationswert verwenden“ stellt diesen wieder her.',
  'components.stored': 'Hier gespeichert, mit Vorrang vor den Vorgaben im Code: die Reihenfolge, falls sie von der an build(stages=...) übergebenen abweicht, und die mit „Hier festgelegt“ markierten Schalter. Alles andere folgt der Konfiguration.',
  'stage.rule_list.description': 'Setzt die Zulassungen und Sperren der Seite „Regeln“ und von BanIp und AllowIp im Code um, dazu die vorübergehenden Sperren von Besuchern, die ein CAPTCHA lösen mussten. Eine zugelassene Adresse überspringt alle weiteren Komponenten; eine vorübergehend gesperrte muss ein CAPTCHA lösen, bis die Sperre endet oder das CAPTCHA gelöst ist. Eine Datenbankabfrage pro Anfrage.',
  'stage.honeypot.description': 'Sperrt einen Client, der eine der Köder-URLs aufruft, die Ihr Frontend-Build in seinen Skripten versteckt (erzeugt mit TrapGenerator und geschrieben mit TrapFile), unabhängig von der Methode. Kein Mensch folgt diesen URLs: Nur Scanner und Bots, die URLs aus Skripten auslesen, rufen sie auf. Die Anfrage wird abgewiesen und die Adresse gesperrt, standardmäßig für einen Tag. Eine Browser-Anfrage, die für eine andere Website gestellt wird, etwa ein Bild auf einer fremden Seite, wird abgewiesen, aber nicht gesperrt, sofern Sie das nicht einschalten; so kann standardmäßig niemand Ihre Besucher sperren lassen, indem er eine Falle einbettet. Platzieren Sie diese Stufe unter der IP-Zulassungsliste, den gespeicherten Regeln und den vertrauenswürdigen Crawlern, deren Besucher sie überspringen; ein Client, der sich als Crawler ausgibt, aber nicht verifiziert werden konnte, wird höchstens 10 Minuten lang gesperrt. Ohne die Fallen-Datei bewirkt sie nichts. Im Arbeitsspeicher geprüft.',
  'stage.header.description': 'Weist eine Anfrage in zwei Fällen ab: Ein in rules.header.deny (static_settings) genannter Header enthält eine der dort angegebenen Zeichenfolgen, oder ein Header von der Liste „Erforderliche Header“ fehlt oder ist leer. Header-Namen und Zeichenfolgen werden ohne Beachtung der Groß- und Kleinschreibung verglichen, und eine Zeichenfolge passt an jeder Stelle des Werts, als einfacher Text, nicht als regulärer Ausdruck. Beide Listen sind standardmäßig leer, daher weist die Stufe nichts ab, bis Sie eine davon füllen. Im Arbeitsspeicher geprüft.',
  'stage.cookie.description': 'Verlangt ein CAPTCHA von Clients, die wiederholt Seiten abrufen, ohne das Cookie, das ein Skript im Browser setzt. Erfordert CookieFilter.script() in Ihrem Layout, sonst muss jeder Besucher nach wenigen Anfragen ein CAPTCHA lösen.',
  'stage.multi_session.description': 'Verlangt ein CAPTCHA von einem Client, der mehr Sitzungen öffnet als erlaubt, wie es Bots tun, die ihre Cookies verwerfen. Erfordert eine an die Middleware von Shieldon übergebene Funktion session_id, die die Session-ID liest; Personen hinter einer gemeinsamen Adresse teilen sich das Limit.',
  'help.edge.sync_on_change': 'Andernfalls überträgt nur das geplante shieldon edge-sync die Änderungen.',
  'system.storage.custom': 'Eigener Store der App, anstelle des Stores von Shieldon übergeben:',
  'system.storage.hint.undefined': 'Der Store oder die Verbindung ist in der Konfiguration (database.driver, counters.driver) nicht festgelegt; die Systemprüfungen unten liefern Details.',
  'apiDocs.mcp.limit.never_block': 'die eigenen Adressen des Servers (edge.never_block);',
  'system.configCached': 'Die Konfiguration (ShieldonConfig und ihre SHIELDON_-Variablen) wird beim Start des Prozesses gelesen, daher wirkt eine Änderung erst nach einem Neustart.',
  'system.routesCached': 'Die Routen des Panels werden beim Start des Prozesses festgelegt, daher wirkt das Ein- oder Ausschalten des Panels erst nach einem Neustart.',
  'mcp.status.not_routed': 'In dieser Portierung noch nicht verfügbar',
  'mcp.disabledHint': 'Diese Portierung hat noch keinen MCP-Server: Er kommt in einer späteren Version.',
  'mcp.notInstalledHint': 'Diese Portierung hat noch keinen MCP-Server: Er kommt in einer späteren Version.',
  'mcp.notRoutedHint': 'Diese Portierung hat noch keinen MCP-Server: Er kommt in einer späteren Version.',
  'mcp.install': 'MCP-Server: in dieser Portierung noch nicht verfügbar',
  'system.hint.restNotRouted': 'Diese Portierung stellt die REST-API noch nicht bereit: Sie kommt in einer späteren Version.',
  'system.state.not_routed': 'In dieser Portierung noch nicht verfügbar',
  'system.state.auth_mode.gate': 'Die Benutzer der App (in dieser Portierung noch nicht verfügbar)',
  'system.row.mcp_package': 'MCP-Unterstützung installiert',
  'apiDocs.status.not_routed': 'In dieser Portierung noch nicht verfügbar',
  'apiDocs.disabledHint': 'Diese Portierung stellt die REST-API noch nicht bereit. Dies stellt sie bereit, sobald es sie gibt.',
  'apiDocs.notRoutedHint': 'Diese Portierung stellt die REST-API noch nicht bereit: Sie kommt in einer späteren Version.',
  'apiDocs.mcp.noSchemas': 'Diese Portierung hat noch keinen MCP-Server, daher werden die Tools ohne ihre Parameter aufgeführt.',
};

export default port;
