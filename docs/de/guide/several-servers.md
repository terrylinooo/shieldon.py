# Betrieb auf mehreren Servern

[Gesamte Dokumentation](README.md)

Shieldon läuft auf einem einzelnen Server genauso wie auf mehreren
Anwendungsservern, VMs oder Containern hinter einem Load Balancer – und
in jedem davon mit so vielen Worker-Prozessen und Threads, wie Ihr Server
betreibt –, vorausgesetzt, sie teilen sich den unten aufgeführten
Zustand. Diese Seite listet auf, welcher Zustand wo liegt, was gemeinsam
genutzt werden muss, was bei fehlender gemeinsamer Nutzung bricht und wie
die geplanten Jobs und Trusted Proxys über mehrere Server hinweg betrieben
werden.

## Kurzfassung {#in-short}

Hinter einem Load Balancer muss jeder Server (und jeder Worker-Prozess auf
einem Server) eine gemeinsame Datenbank für Regeln, Protokolle und
Einstellungen, einen gemeinsamen Zählerspeicher und dasselbe
CAPTCHA-Secret verwenden. Andernfalls zählt jeder für sich allein, und ein
Client, der seine Anfragen über mehrere verteilt, rutscht unter den
Limits durch. Führen Sie die geplanten Jobs (die Bereinigung, die
Edge-Synchronisierung) auf einem einzigen Server aus.

## Welcher Zustand wo liegt {#what-state-lives-where}

| Zustand | Ort | Geteilt durch |
|---|---|---|
| Regeln (Sperren, Freigaben, temporäre Sperren und deren Eskalationsversuche) | die Datenbank, `shieldon_rules` (`SqlRuleRepository`) | die Datenbank |
| Protokolle, sofern Sie sie schreiben | die Datenbank, `shieldon_logs` (`SqlLogRepository`) | die Datenbank |
| Laufzeiteinstellungen, Pipeline-Reihenfolge und Schalter | die Datenbank, `shieldon_settings` (`SqlSettingsRepository`) | die Datenbank; jeder Prozess liest sie, wenn er seine Stages aufbaut |
| Edge-Sync-Status (letzter Lauf, gehaltene Einträge) | die Datenbank, `shieldon_edge_syncs`, `shieldon_edge_entries` | die Datenbank |
| Filterzähler (Frequenz, Cookie, Referer, Multi-Session), vor einer Sperre gezählte Probes, Session-Limit-Pools, verbrauchte CAPTCHA-Token, Fehlerlimit des Sliders, Lookup-Budgets und gemerkte Ergebnisse vertrauenswürdiger Crawler, Benachrichtigungs-Drosselung | der Zählerspeicher (`SqlCounterStore` oder `CacheCounterStore`) | der Zählerspeicher |
| DNS-Antworten für die rDNS-Regel | der Cache, den Sie `CachedResolver` übergeben | nichts nötig: ein Cache pro Server schlägt lediglich erneut nach |
| Session-ID (die Filter Multi-Session und Session-Limit zählen anhand dieser) | das Session-Cookie des Besuchers, gelesen von Ihrer `session_id`-Funktion | der Signierschlüssel für Sessions Ihres Frameworks, derselbe auf jedem Server |
| CAPTCHA-Token | das Formular des Besuchers, signiert mit dem `secret` des Treibers | dasselbe Secret auf jedem Server |
| Skalierte Kopien von Slider-Hintergründen | `cache_directory`, auf der eigenen Platte jedes Servers | nichts nötig: jeder Server dekodiert ein Bild einmalig |
| Honeypot-Fallen-Datei | die Datei, die Sie `TrapFile` übergeben, mit der App eingecheckt | das Deployment: Jeder Server erhält dieselbe Datei |
| Edge-Bereiche, falls aktualisiert | das Verzeichnis, das Sie `EdgeRanges.load()` übergeben | aktualisieren Sie sie auf jedem Server oder legen Sie das Verzeichnis auf gemeinsamen Speicher |

Die Image-, Proof-of-Work- und Slider-CAPTCHAs speichern nichts in einer
Session: Ihre Token sind für die IP des Besuchers signiert und werden im
Zählerspeicher als verwendet markiert, sodass ein von einem Server
ausgestelltes Token von einem anderen nur akzeptiert wird, wenn jeder
Server dasselbe `secret` und denselben Zählerspeicher besitzt. reCAPTCHA
und Turnstile werden beim jeweiligen Anbieter verifiziert.

Das Zeichnen eines CAPTCHAs kostet auf jeder Challenge-Seite CPU-Zeit:
Das Bild-CAPTCHA und der Slider zeichnen ihre PNGs in reinem Python,
jeweils in wenigen Millisekunden; Proof of Work kostet auf dem Server
nichts, seine Kosten entstehen im Browser.

## Was gemeinsam genutzt werden muss {#what-must-be-shared}

- **Eine Datenbank** für jeden Server. Führen Sie `SqlSchema(db).create()`
  einmal pro Deployment aus.
- **Ein Zählerspeicher**: `SqlCounterStore` in derselben Datenbank
  (atomar) oder `CacheCounterStore` auf einem Cache, den jeder Server
  erreicht, etwa Redis (Read-then-write, sodass konkurrierende Anfragen
  eine Zählung verlieren können). Ein prozessinterner Speicher
  (`InMemoryCounterStore`) zählt nur in einem einzigen Worker-Prozess: Bei
  vier Workern erhält ein Client das Vierfache der Limits.
- **Dasselbe CAPTCHA-Secret** auf jedem Server sowie derselbe
  Signierschlüssel für Sessions für die Session-Filter. Die Session-Filter
  zählen anhand der Session-ID im Cookie des Besuchers, niemals anhand
  des Session-Inhalts; sie benötigen also den gemeinsamen Zählerspeicher
  und einen einheitlichen Signierschlüssel, kein gemeinsames
  Session-Backend und keine Sticky Sessions.

## Was bei fehlender gemeinsamer Nutzung bricht {#what-breaks-when-it-is-not}

- **Ein Zählerspeicher pro Prozess oder pro Server.** Jeder zählt für sich
  allein. Ein Angreifer, der Anfragen auf N Worker verteilt, sendet das
  N-Fache des Limits, bevor ein Filter anschlägt; ein bereits auf einem
  verbrauchtes CAPTCHA-Token wird auf einem anderen erneut akzeptiert, und
  jeder verbraucht sein eigenes Lookup-Budget für vertrauenswürdige
  Crawler.
- **Einstellungen, die nur beim Start gelesen werden.** Eine mit
  `UpdateSettings` gespeicherte Änderung erreicht den Prozess, der sie
  vorgenommen hat, sofort (über `SettingsUpdated`), die übrigen erst,
  wenn sie ihre Stages das nächste Mal aufbauen; siehe
  [Änderungen ohne Neustart übernehmen](configuration.md#applying-changes-without-a-restart).
- **Zwei Edge-Synchronisierungen gleichzeitig.** Die Synchronisierung
  konvergiert trotzdem, einige Anbieter lehnen gleichzeitige Änderungen
  jedoch ab (Cloudflare erlaubt nur eine Bulk-Operation auf einmal; AWS
  WAF und Azure prüfen ein Lock-Token). Führen Sie sie auf einem einzigen
  Server aus oder halten Sie einen eigenen Lock um sie herum.
- **Ein anderes CAPTCHA-Secret auf jedem Server.** Ein auf einem Server
  signiertes Token wird auf einem anderen abgelehnt, und der Besucher
  sieht „the check failed“.

## Zeitplanung (Scheduling) {#scheduling}

Führen Sie die geplanten Jobs per Cron, systemd-Timer oder über den
Scheduler Ihrer Task-Queue auf einem einzigen Server aus:

| Job | Wie oft |
|---|---|
| `PruneExpired(...)(log_days=30)` und `counters.prune()` | Täglich. Siehe [Die Bereinigung](actions.md#the-clean-up). |
| Die Edge-Synchronisierung (`EdgeSync.run()` oder `SyncEdge`) | Alle paar Minuten. Siehe [Edge-Firewalls](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, mit Drosselung | Mindestens einmal pro Drosselungsfenster. Siehe [Benachrichtigungen](alerts.md#how-alerts-are-sent). |
| Aktualisieren der Edge-Bereiche (`EdgeRanges.write()`) | Wöchentlich, auf jedem Server oder in gemeinsamen Speicher. |

## Trusted Proxys hinter einem Load Balancer und einer Edge {#trusted-proxies-behind-a-load-balancer-and-an-edge}

Die Adresse des Clients muss jeden Hop überstehen:

- **Nur ein Load Balancer.** Tragen Sie seine Adressen oder sein Subnetz
  in `VisitorFactory(trusted_proxies=[...])` ein.
- **Eine Edge (Cloudflare, CloudFront, Google, Azure Front Door) vor einem
  Load Balancer.** Verwenden Sie `VisitorFactory.for_edge(edge, proxies=[...])`
  mit dem Subnetz des Load Balancers in `proxies`: Shieldon vertraut dann
  den Bereichen der Edge und Ihrem Load Balancer und durchläuft
  `X-Forwarded-For` von rechts an beiden vorbei. Siehe
  [Edge-Firewalls](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Konfigurieren Sie auch die Proxy-Behandlung Ihres Frameworks für den
  Rest der Anwendung und machen Sie die Server ausschließlich über den
  Load Balancer erreichbar, sonst kann sich ein Client direkt verbinden
  und in den Headern eine beliebige Adresse angeben.
- Tragen Sie die Adressen der Server, des Load Balancers und des
  NAT-Gateways in die IP-Zulassungsliste sowie in `never_block` der
  Edge-Synchronisierung ein, damit sie niemals gesperrt oder an die Edge
  übertragen werden.

## Siehe auch {#see-also}

- [Installation](installation.md).
- [Speicher](storage.md).
