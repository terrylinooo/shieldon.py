import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge} veröffentlicht seine Liste jede Woche unter einer neuen Adresse: Aktualisieren Sie sie mit EdgeRanges.write() oder bearbeiten Sie sie unten.',
  'components.how.config': 'static_settings legt die Reihenfolge und die Schalter fest; was Sie hier speichern, hat Vorrang, Stufe für Stufe, und „Zurück zur Konfiguration“ verwirft es. Änderungen gelten ab der nächsten Anfrage; eine fehlerhafte Reihenfolge wird abgelehnt.',
  'components.fromConfig': 'Es gilt die Reihenfolge aus static_settings, bis Sie hier eine speichern.',
  'components.resetConfirm': 'Die hier gespeicherte Reihenfolge und die Schalter verwerfen? Ab der nächsten Anfrage bestimmt wieder static_settings darüber.',
  'components.resetDone': 'Die Pipeline folgt ab der nächsten Anfrage wieder static_settings.',
  'probes.intro': 'Die Gruppen und ihre Muster werden mit Shieldon ausgeliefert; static_settings kann sie ersetzen (probes.catalogue) oder ergänzen (probes.extra). In den Optionen oben schalten Sie Gruppen aus und fügen eigene Muster und Ausnahmen hinzu; eine Gruppe, die eine spätere Version mitbringt, ist eingeschaltet. Eine Route Ihrer App hat Vorrang vor einem Muster, aber eine Single-Page-App oder eine Catch-all-Route beantwortet jeden Pfad: Tragen Sie die Pfade, die sie tatsächlich bedient, als Ausnahmen ein.',
  'help.edge.providers.google.credentials': 'Der JSON-Schlüssel eines Dienstkontos, das nur networksecurity.addressGroups.get, .update und networksecurity.operations.get hat. Ein Pfad zur Schlüsseldatei kann nur in static_settings festgelegt werden.',
};

export default port;
