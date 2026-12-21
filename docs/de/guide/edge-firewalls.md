# Edge-Firewalls

[Gesamte Dokumentation](README.md)

Shieldon entscheidet, wer gesperrt wird; eine Edge-Firewall (Cloudflare,
AWS WAF, Google Cloud Armor, Azure WAF) kann diese Clients verwerfen,
noch bevor sie den Server erreichen. Diese Seite behandelt, was
übertragen wird und was niemals übertragen wird, die Einrichtung der
Synchronisierung, Einrichtung und Limits jedes Anbieters sowie das
Auslesen der echten Client-Adresse hinter einer Edge.

- [Was übertragen wird](#what-is-pushed)
- [Was niemals übertragen wird](#what-is-never-pushed)
- [Wie die Synchronisierung funktioniert](#how-the-sync-works)
- [Einrichtung](#setting-it-up)
- [Anbieter](#providers)
- [Die echte Client-IP hinter einer Edge](#the-real-client-ip-behind-an-edge)

## Was übertragen wird {#what-is-pushed}

- **Dauerhafte Sperren und manuelle Sperren**: jede manuelle Sperre (mit
  oder ohne Ablaufzeit), temporäre Sperren, die zu dauerhaften eskaliert
  wurden, sowie unbefristete Sperren, die eine Stage angefordert hat (die
  des [Honeypots](honeypot.md) und der [Scanner-Probes](scanner-probes.md),
  mit `ban_seconds=None`). Eine von einer Stage angeforderte Sperre mit
  Ablaufzeit wird nicht übertragen: Sie würde zu ständiger Fluktuation auf
  der Edge-Liste führen und könnte die manuellen Sperren über die
  Obergrenze hinausdrängen.
- **Temporäre Sperren bleiben in der Anwendung.** Die Firewall fordert
  diese Besucher mit einer Challenge heraus, und das Lösen des CAPTCHAs
  hebt die Sperre auf – was ein an der Edge verworfener Client niemals
  tun könnte.
- **Manuelle Sperren zuerst, dann die neuesten, bis zu einer Obergrenze**
  (`max_entries`, standardmäßig 1.000), sodass automatische Sperren
  niemals den Platz einer manuellen Sperre einnehmen. Ältere Sperren
  jenseits der Obergrenze verbleiben bei der Firewall, die sie weiterhin
  abweist. Halten Sie die Obergrenze innerhalb des Limits des jeweiligen
  Anbieters (siehe den jeweiligen [Anbieter](#providers)).

`DesiredBlocklist.pushes(rule)` ist die Prüfung: Sie gibt an, ob eine
gespeicherte Regel zu denen gehört, die die Synchronisierung überträgt.

## Was niemals übertragen wird {#what-is-never-pushed}

Ein Eintrag wird niemals übertragen, wenn er eine Adresse teilt mit:

- einem Bereich für besondere Zwecke: privat, Loopback, Link-Local,
  CGNAT, Dokumentation, Benchmarking, Multicast sowie reservierte Bereiche;
- `never_block`: Adressen und Bereiche, die Sie angeben, wie etwa die
  eigenen Adressen des Servers, seiner Load Balancer und des Büros;
- `allowed`: der IP-Zulassungsliste, die Ihre `IpRule` verwendet;
- einem Crawler, den `TrustedBotRule` verifiziert hat, sofern Sie dessen
  `is_verified` als `is_trusted_bot` übergeben.

## Wie die Synchronisierung funktioniert {#how-the-sync-works}

Jeder Durchlauf liest die Liste des Anbieters, vergleicht sie mit den
Sperren, die dort stehen sollten, und wendet die Differenz an – Entfernungen
zuerst. So verschwinden aufgehobene und abgelaufene Sperren aus der Liste,
und ein fehlgeschlagener Durchlauf, ein Ausfall beim Anbieter oder eine
manuelle Bearbeitung wird beim nächsten Lauf korrigiert. Shieldon entfernt
alles, was es nicht selbst dort abgelegt hat – **geben Sie Shieldon daher
eine eigene Liste**, die von einer eigenen WAF-Regel blockiert wird. Es
wird kein Cloud-SDK benötigt: Mit jedem Anbieter wird über den HTTP-Client
der Standardbibliothek kommuniziert, AWS-Anfragen werden mit Signature
Version 4 signiert und Googles Dienstkonto-Schlüssel mit einem
eingebauten RSA-Signierer. Nichts davon läuft im Anfragepfad, sodass ein
Ausfall an der Edge Ihre Website niemals verlangsamt.

## Einrichtung {#setting-it-up}

Führen Sie die Synchronisierung per Cron aus, zum Beispiel alle fünf
Minuten, auf einem einzigen Server und mit demselben Regel-Store wie Ihre
Anwendung:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` erstellt einen Anbieter für jeden
  vollständigen Satz an Einstellungen und lässt diejenigen aus, deren
  Einstellungen leer sind oder fehlen. Ein Anbieter, der zwar gesetzt,
  aber fehlerhaft ist, wird ausgelassen und gemeldet (als
  `InvalidEdgeSetting`, das den fehlerhaften Schlüssel nennt, an sein
  `report`-Callable oder den Logger `shieldon.edge`), während die anderen
  weiterhin synchronisieren. Die Schlüssel jedes Anbieters stehen unter
  [Anbieter](#providers).
- `run()` wirft für einen Anbieter niemals eine Exception: Jedes Ergebnis
  gibt an, was sich geändert hat (`added`, `removed`, `held`, `excluded`,
  `over_cap`), und im Fehlerfall den Grund (`error`), wobei Zugangsdaten
  geschwärzt sind; `summary()` liefert eine Zeile.
- Führen Sie pro Liste immer nur eine Synchronisierung gleichzeitig aus:
  Halten Sie einen eigenen Lock, falls zwei Server sie gleichzeitig
  ausführen könnten.
- Damit eine Sperre früher als beim nächsten Lauf an der Edge ankommt,
  führen Sie die Synchronisierung zusätzlich nach einer Sperre aus – aus
  einem Thread oder Ihrer Task-Queue, niemals innerhalb der Anfrage.

### Jeden Lauf festhalten {#keeping-each-run}

`SyncEdge` führt dieselbe `EdgeSync` aus und hält jeden Lauf in einem
`EdgeStateRepository` (`SqlEdgeStateRepository`) fest, etwa für einen
Health-Check oder eine eigene Admin-Seite; es löst `EdgeSynced` aus:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Ein Dry-Run ändert nichts und hält nichts fest. Die Laufzeiteinstellungen
`edge.drivers`, `edge.max_entries`, `edge.never_block`, `edge.dry_run`,
`edge.skip_trusted_bots` und `edge.providers.<provider>.<field>` (die
unten aufgeführten Felder, Zugangsdaten verschlüsselt; siehe
[Konfiguration](configuration.md#credentials)) enthalten dieselben
Optionen, falls Sie diese von einem Administrator ändern lassen möchten.

## Anbieter {#providers}

Die Anbieternamen lauten `cloudflare`, `aws`, `google` und `azure`. Jeder
Abschnitt nennt die Einrichtung mit minimalen Rechten, die Einstellungen,
die `EdgeProviders.from_settings()` liest, und die Limits, innerhalb derer
`max_entries` bleiben sollte.

### Cloudflare {#cloudflare}

Eine kontoweite **IP-Liste**, genutzt von einer **WAF-Custom-Rule** in
jeder Zone, die die Clients verwerfen soll.

1. Erstellen Sie im Konto eine benutzerdefinierte Liste vom Typ IP
   (Manage Account > Configurations > Lists), zum Beispiel
   `shieldon_bans`. Verwenden Sie sie für nichts anderes: Die
   Synchronisierung entfernt alles, was sie nicht selbst eingetragen hat.
2. Fügen Sie der Zone eine WAF-Custom-Rule hinzu, Ausdruck
   `ip.src in $shieldon_bans`, Aktion Block
   ([Listen in Ausdrücken verwenden](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Erstellen Sie ein API-Token mit ausschließlich der Berechtigung
   **Account Filter Lists Edit** für dieses Konto.
4. Setzen Sie `cloudflare_api_token`, `cloudflare_account_id` und
   `cloudflare_list_id` (jeweils 32 Hexadezimalzeichen für die IDs; die
   Listen-ID steht in der URL der Liste im Dashboard).

Limits ([Custom Lists](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Eine IP-Liste akzeptiert IPv4-Adressen und -Bereiche von /8 bis /32
  sowie IPv6-Adressen und -Bereiche von /12 bis /128; breitere Bereiche
  werden abgelehnt.
- Listeneinträge über alle benutzerdefinierten Listen hinweg: 10.000 in
  Free, Pro und Business, 500.000 in Enterprise; eine benutzerdefinierte
  Liste in Free. Setzen Sie `max_entries` unterhalb Ihres Tariflimits
  abzüglich dessen, was andere Listen belegen.
- Höchstens 1.000.000 Eintragsänderungen und höchstens 30.000
  API-Anfragen, die Einträge ändern, innerhalb von 12 Stunden. Jeder
  Batch ist eine Anfrage; mit dem Standard-Batch von 1.000 und einem Lauf
  alle fünf Minuten liegt keines der beiden Limits in der Nähe.

### AWS WAF {#aws-waf}

Zwei **IP-Sets**, eines für `IPV4` und eines für `IPV6` (ein IP-Set
nimmt nur eine Adressversion auf), jeweils referenziert durch ein
IP-Set-Reference-Statement in einer Block-Regel der Web-ACL. Ein Anbieter
pflegt beide; geben Sie ihm nur ein Set, werden die Sperren der anderen
Version als nicht unterstützt ausgelassen.

1. Erstellen Sie die IP-Sets in der Region der Web-ACL (für CloudFront
   Scope `CLOUDFRONT` in `us-east-1`), zum Beispiel `shieldon-v4` (IPv4)
   und `shieldon-v6` (IPv6), leer. Verwenden Sie sie für nichts anderes.
2. Fügen Sie der Web-ACL eine Regel hinzu: „IP set“-Match auf jedes Set,
   Aktion Block (oder eine Regel mit einem OR-Statement über beide).
3. Erstellen Sie für die Synchronisierung eine IAM-Identität mit
   ausschließlich dieser Policy (die beiden ARNs stehen auf der Seite des
   jeweiligen IP-Sets):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Mit `aws_scope` `CLOUDFRONT` sind die Sets global, ihre ARNs lauten
   daher `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Setzen Sie `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` mit `aws_ipv4_set_id`, `aws_ipv6_set_name` mit
   `aws_ipv6_set_id` sowie `aws_scope` (`REGIONAL`, Standard, oder
   `CLOUDFRONT`). Bei temporären Zugangsdaten zusätzlich
   `aws_session_token`; diese laufen ab, sodass der Prozess, der die
   Synchronisierung ausführt, sie erneuern muss.

Die kommerziellen und GovCloud-Regionen (`us-gov-*`) werden unterstützt;
China (`cn-*`) und isolierte Regionen (`*-iso*-*`) werden als
Einstellungsfehler von `aws_region` abgelehnt. Adressen werden in
CIDR-Notation übertragen (`192.0.2.44/32`).

Limits ([AWS-WAF-Quotas](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10.000 Adressen in CIDR-Notation pro IP-Set (fest; der Anbieter weigert
sich, mehr zu schreiben, halten Sie `max_entries` also innerhalb von
10.000 pro Version); standardmäßig 100 IP-Sets pro Konto und Region; ein
Aufruf pro Sekunde für eine Update-Aktion und fünf pro Sekunde für eine
Get-Aktion, jeweils pro Konto und Region, was ein Lauf mit dem Batch von
10.000 problemlos einhält.

### Google Cloud Armor {#google-cloud-armor}

Eine Sicherheitsrichtlinien-Regel von Cloud Armor fasst nur zehn
Bereiche, daher gehen Sperren an Network-Security-**Adressgruppen**, auf
die eine einzige Deny-Regel verweist. Eine Gruppe ist entweder IPv4 oder
IPv6, was bei der Erstellung ebenso festgelegt wird wie ihre Kapazität;
der Anbieter pflegt daher zwei Gruppen, eine pro Version (eine davon kann
weggelassen werden). Adressgruppen erfordern **Cloud Armor Enterprise**
und funktionieren nur mit globalen Backend-Sicherheitsrichtlinien.

1. Aktivieren Sie die Network Security API (`networksecurity.googleapis.com`).
2. Erstellen Sie die Gruppen, zum Beispiel:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Fügen Sie der Backend-Sicherheitsrichtlinie eine Deny-Regel hinzu,
   Ausdruck
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Erstellen Sie ein Dienstkonto samt JSON-Schlüssel und gewähren Sie ihm
   auf Projektebene eine benutzerdefinierte Rolle mit ausschließlich
   `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` und
   `networksecurity.operations.get`. Die vordefinierte Rolle Compute
   Network Admin funktioniert ebenfalls, gewährt aber deutlich mehr Rechte.
5. Setzen Sie `google_credentials` (den JSON-Schlüssel selbst oder den
   Pfad zur Datei, die ihn enthält und nur für die Synchronisierung
   lesbar ist), `google_ipv4_group` und/oder `google_ipv6_group` sowie
   optional `google_project_id` (standardmäßig die `project_id` des
   Schlüssels) und `google_location` (`global`).

Limits ([Quotas](https://docs.cloud.google.com/armor/quotas)): Eine Gruppe
nimmt bis zu der bei ihrer Erstellung festgelegten Kapazität auf,
höchstens 150.000 IPv4- oder 50.000 IPv6-Bereiche; ein Aufruf ändert
höchstens 50.000 IPv4- oder 20.000 IPv6-Bereiche. Halten Sie
`max_entries` innerhalb der Kapazität der Gruppen; darüber hinaus lehnt
Google die Änderung ab, und das Ergebnis meldet dies.

### Azure WAF {#azure-waf}

Benutzerdefinierte Regeln mit einer `IPMatch`-Bedingung in einer
WAF-Richtlinie für **Front Door** oder **Application Gateway**. Der
Anbieter verwaltet die Regeln namens `{prefix}1`, `{prefix}2`, …
(standardmäßig `ShieldonBans1`, …) mit den Prioritäten ab
`azure_first_priority` aufwärts (standardmäßig 90 bis 99) und lässt jede
andere Regel und Einstellung der Richtlinie so, wie er sie vorfindet.
Eine Regel fasst höchstens 600 Bereiche, sodass die Sperren auf so viele
Regeln wie nötig aufgeteilt werden, bis hin zu `azure_max_rules`
(standardmäßig 10).

1. Erstellen (oder wählen) Sie die mit dem Front-Door-Endpunkt oder dem
   Application Gateway verknüpfte WAF-Richtlinie. Halten Sie die
   Prioritäten `azure_first_priority` bis
   `azure_first_priority + azure_max_rules - 1` frei: Die Synchronisierung
   verweigert den Lauf, solange eine andere Regel eine dieser Prioritäten
   belegt.
2. Registrieren Sie eine App in Entra ID, erstellen Sie ein
   Client-Geheimnis dafür und weisen Sie ihrem Service Principal
   ausschließlich auf der Richtlinie eine benutzerdefinierte Rolle zu mit:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     und `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     und `/write`.
3. Setzen Sie `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, Standard, oder
   `application_gateway`) sowie optional `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable` und `azure_ipv6` (siehe unten).

Die Adresse, die eine Regel vergleicht:

- Front Door kennt `SocketAddr` – die Adresse, die sich mit Front Door
  verbunden hat – und `RemoteAddr`, die ursprüngliche Client-Adresse,
  üblicherweise aus `X-Forwarded-For`, die der Client selbst schreiben
  kann. Der Anbieter verwendet standardmäßig `SocketAddr`, eine Adresse,
  die ein gesperrter Client nicht verändern kann.
  `azure_match_variable` muss mit dem Header übereinstimmen, aus dem
  Shieldon die Client-IP liest: Lesen Sie bei `SocketAddr`
  `X-Azure-SocketIP` (was `VisitorFactory.for_edge(TrustedEdge.AZURE)`
  liest), niemals `X-Azure-ClientIP` – andernfalls sperrt Shieldon eine
  vom Client geschriebene Adresse, und die Edge-Regel vergleicht eine
  andere. Setzen Sie `RemoteAddr` nur dann, wenn vor Front Door ein
  vertrauenswürdiger Proxy steht und Shieldon die von ihm weitergeleitete
  Adresse liest.
- Regeln des Application Gateway vergleichen `RemoteAddr`, die Adresse der
  Verbindung, und dessen `IPMatch` akzeptiert ausschließlich IPv4;
  IPv6-Sperren werden als nicht unterstützt ausgelassen.
- Die Front-Door-Referenzen geben nicht an, ob `IPMatch` IPv6 akzeptiert,
  sodass IPv6-Sperren auch dort ausgelassen werden, sofern `azure_ipv6`
  nicht gesetzt ist; testen Sie dies an Ihrer Richtlinie, bevor Sie es
  setzen, da ein abgelehnter Schreibvorgang auch die IPv4-Sperren stoppt.

Limits: 100 benutzerdefinierte Regeln pro Richtlinie bei beiden, geteilt
mit Ihren eigenen Regeln; 600 IP-Bereiche pro benutzerdefinierter Regel
(Front Door) und 540 pro Match-Bedingung beim Application Gateway (600 mit
CRS 3.2 oder DRS). `azure_values_per_rule` ist standardmäßig 600 bei
Front Door und 540 beim Application Gateway (höchstens 600), und die
Prioritäten beim Application Gateway reichen von 1 bis 100. Der Anbieter
weigert sich, mehr als `azure_max_rules` x `azure_values_per_rule`
Einträge zu schreiben (standardmäßig 6.000 bzw. 5.400); halten Sie
`max_entries` darunter.

## Die echte Client-IP hinter einer Edge {#the-real-client-ip-behind-an-edge}

Hinter einer Edge kommt die Verbindung von der Edge: Jede Sperre würde
die Adresse der Edge treffen. Erstellen Sie die Besucher mit
`VisitorFactory.for_edge()` und übergeben Sie diese an die Middleware.
Shieldon liest den Client dann aus dem Header der Edge – aber nur, wenn
die Verbindung aus den veröffentlichten Bereichen der Edge stammt (oder
von den `proxies`, die Sie angeben, etwa Ihrem eigenen Load Balancer
zwischen Edge und Server), indem `X-Forwarded-For` von rechts durchlaufen
wird. Immer nur eine Edge gleichzeitig: Die Edges senden unterschiedliche
Header.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Edge | Header | Vertraute Bereiche |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflares IP-Bereiche |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFronts Origin-seitige Server (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, abzüglich der eigenen Adresse des Load Balancers | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | das Service-Tag `AzureFrontDoor.Backend` |

- Googles Load Balancer hängt `client, load-balancer` an
  `X-Forwarded-For` an, sodass die Factory nach jedem Hop aus Googles
  Bereichen genau einen Eintrag überspringt – und nur dann.
- `X-Azure-SocketIP` ist die Adresse, die `SocketAddr`-Regeln von Front
  Door vergleichen; der vom Client beschreibbare `X-Azure-ClientIP` wird
  niemals gelesen.
- Ein AWS Application Load Balancer hat keine veröffentlichten Bereiche:
  Fügen Sie seine Subnetze zu `proxies` hinzu. Hinter CloudFront und
  einem ALB vertraut die Factory beiden.
- Die Bereiche werden mit Shieldon samt ihrem Veröffentlichungsdatum
  ausgeliefert und während einer Anfrage niemals abgerufen. Um aktuellere
  zu verwenden, rufen Sie die Liste von Cloudflare oder AWS
  (`EdgeRanges.SOURCES`) in einem wöchentlichen Job ab, parsen sie mit
  `EdgeRanges.parse(edge, body)` und speichern sie mit
  `EdgeRanges.write(edge, ranges, updated, source, directory)`; Azures
  Service-Tags-Datei wechselt jede Woche ihren Ort und wird von Hand
  heruntergeladen (`EdgeRanges.AZURE_DOWNLOAD`).
  `EdgeRanges.load(edge, directory)` zieht diese Datei den mitgelieferten
  Daten vor. Google dokumentiert seine Bereiche nur im Fließtext, sodass
  sie sich erst mit einem Shieldon-Release ändern.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

Der Header der Edge gilt ausschließlich für Shieldons eigenen `Visitor`:
Konfigurieren Sie für den Rest der Anwendung auch die Proxy-Behandlung
Ihres Frameworks (Werkzeugs `ProxyFix`, Djangos
`SECURE_PROXY_SSL_HEADER`, Uvicorns `--forwarded-allow-ips`). Mit einem
Load Balancer zwischen der Edge und Ihrer Anwendung siehe
[Betrieb auf mehreren Servern](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Siehe auch {#see-also}

- [fail2ban](fail2ban.md): Blockieren auf einem einzelnen, direkt
  erreichbaren Server ohne Edge.
- [Sperren, Freigaben und die Bereinigung](actions.md): die Sperren, die
  übertragen werden.
