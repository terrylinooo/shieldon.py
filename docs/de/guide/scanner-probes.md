# Scanner-Probes

[Gesamte Dokumentation](README.md)

Schwachstellen-Scanner probieren auf jeder Website dieselben Pfade aus:
`/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php` oder den Namen einer Webshell. Die
Stufe `ProbeRule` lehnt solche Anfragen ab und sperrt einen Client, der
weitere Versuche unternimmt. Diese Seite behandelt die Sperre, den
Pfadkatalog, die Auswahl von Gruppen und das Schreiben von Mustern sowie
den Grund, warum Ihre eigenen Routen immer Vorrang haben.

## Was sie tut {#what-it-does}

`ProbeRule` lehnt eine Anfrage an einen Probe-Pfad – mit beliebiger
Methode – mit dem Grund `scan_probe` ab und sperrt den Client, sobald er
innerhalb von `ban_window` Sekunden `ban_after` solcher Anfragen gestellt
hat (standardmäßig 3 innerhalb von 10 Minuten), für `ban_seconds` (einen
Tag; `None` dauerhaft, was die Sperre auch an die
[Edge-Firewalls](edge-firewalls.md) weitergibt). Jede Probe wird in jedem
Fall abgelehnt: Der Zähler verschont lediglich einen Menschen, der einem
einzelnen veralteten Link gefolgt ist, während ein Scanner Dutzende
durchprobiert.

- Der Zähler wird in dem Zähler-Store gehalten, den Sie `RequestedBans`
  übergeben, und ist daher über Ihre Server hinweg gemeinsam, sofern der
  Store geteilt wird. Ohne Zähler-Store sperrt `RequestedBans` bereits bei
  der ersten Probe.
- Es werden das aktuelle und das vorherige Zeitfenster addiert, sodass ein
  Scanner, der seine Probes genau an die Fenstergrenze legt, dennoch
  gezählt wird.
- Ein IPv6-Client wird anhand seines Netzes gezählt (`ipv6_prefix`,
  standardmäßig /64), wie beim Frequenzfilter; jede Adresse, die der
  Zähler erfasst, wird gesperrt.
- Die Sperre wird als `probe_ban` [gemeldet](alerts.md); lassen Sie sie auf
  einer öffentlichen Website aus den `kinds` der Benachrichtigungen weg, da
  Probes zum Grundrauschen jeder öffentlichen Website gehören.

Die Middleware sieht jede Anfrage, sodass jede Probe die Stufe erreicht,
unabhängig von Ihren Routen.

![Wie eine Scanner-Probe auf die Firewall trifft: Die Middleware sieht jede Anfrage vor Ihrem Router; die Stufe für Scanner-Probes vergleicht den Pfad mit dem Katalog, lässt einen Pfad, den Ihre App bedient (AppRoutes), durch und lehnt die übrigen mit einem 403 ab, protokolliert als scan_probe, wobei die Adresse bei der dritten Probe innerhalb von 10 Minuten für einen Tag gesperrt wird.](../../images/probes.svg)

## Der Katalog {#the-catalogue}

Die Pfade sind in Gruppen organisiert, liegen in
`shieldon.probes.default_catalogue.DefaultCatalogue` und werden mit dem
Paket aktualisiert:

| Gruppe | Beispiele |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/` in beliebiger Tiefe |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (nicht `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` in beliebiger Tiefe; `/pma/`, `/adminer/` ab dem Root-Verzeichnis |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Pfade von Drupal, Joomla, Magento, TYPO3 und anderen CMS |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` ab dem Root-Verzeichnis |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` und deren Archive, `backup.zip`, `site.tar.gz` sowie andere Editor-Kopien; `/backup/`, `/backups/` ab dem Root-Verzeichnis |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | Pfade von Routern, VPN-Gateways, Exchange, Tomcat, WebLogic und Solr |
| `php_files` | jede `.php`-, `.asp`-, `.aspx`- oder `.jsp`-URL; standardmäßig ausgeschaltet |

Ein Muster, das ein gewöhnliches Wort ist (`backups`, `adminer`,
`actuator`), greift nur ab dem Root-Verzeichnis, sodass
`/settings/backups` weiterhin Ihnen gehört. Eine Python-Website liefert
keine `.php`-Datei aus, daher ist das Einschalten von `php_files` dort
meist unbedenklich und fängt jede PHP-Probe ab, die die anderen Gruppen
nicht benennen.

## Gruppen und Muster auswählen {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` liefert die mitgelieferten Gruppen ohne die
standardmäßig ausgeschalteten (`DefaultCatalogue.OFF`, also `php_files`);
übergeben Sie stattdessen die Namen der Gruppen, die wegfallen sollen.
`ProbeCatalogue` nimmt die Gruppen in der Reihenfolge entgegen, in der sie
geprüft werden, sowie die Ausnahmen: Pfade, die niemals Probes sind, etwa
solche, die Ihr Webserver ohne die Anwendung ausliefert oder früher
ausgeliefert hat (eine Website, die von WordPress weggezogen ist, behält
alte Links auf `/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Bauen Sie den Katalog einmal beim Start: Dabei kompiliert er seine
Muster. `probes.find(path)` gibt an, welches Muster auf einen Pfad
zutrifft – das Gegenstück zum Tester im PHP-Panel. Der Pfad wird so
erwartet, wie die Stufe ihn sieht, dekodiert und aufgelöst (`/.env`, nicht
`/%2eenv`); für einen rohen Anfragepfad übergeben Sie den
`visitor.normalized_path` des Besuchers. Die Laufzeiteinstellungen
`probes.disabled_groups`, `probes.enabled_groups`, `probes.patterns`,
`probes.exceptions` und die Schlüssel der Sperre enthalten dieselben
Optionen, falls Sie einen Administrator diese ändern lassen möchten; siehe
[Konfiguration](configuration.md#run-time-settings).

## Muster schreiben {#writing-a-pattern}

Ein Muster wird wie im Katalog geschrieben, ohne reguläre Ausdrücke:

| Muster | Treffer |
|---|---|
| `/wp-login.php` | Genau dieser Pfad ab dem Root-Verzeichnis. |
| `/wp-admin/` | Abschließendes `/`: der Pfad und alles darunter. |
| `/*.sql` | `*` steht für beliebige Zeichen innerhalb eines Segments. |
| `**/.env` | Ein erstes Segment `**` greift in beliebiger Tiefe: gleichermaßen auf `/.env`, `/api/.env` und `/django/core/.env`. |

Groß- und Kleinschreibung werden ignoriert. Ein Muster benötigt außer `*`
und `/` mindestens 3 Zeichen und höchstens 8 Sternchen, sodass keines
jeden Pfad abdecken kann; ein Muster, das dem nicht entspricht, löst
`InvalidProbePattern` aus. Ein Muster darf ein Segment nicht mit einem
Punkt beenden, da kein verglichener Pfad diesen behält.

Pfade werden dekodiert und aufgelöst verglichen, ein `\` wird als `/`
gelesen, jedes Segment wird am NUL-Byte abgeschnitten und von
abschließenden Punkten sowie Leerzeichen befreit, sodass `/%2eenv`,
`//.env`, `/x/../.env`, `/.ENV` und `/.env.` alle zu `/.env` werden.

## Eine Route Ihrer App hat immer Vorrang {#a-route-of-your-app-always-wins}

Ein Pfad, den Ihre App bedient, ist niemals eine Probe, ganz gleich, was
die Muster besagen: Eine Anwendung, die `/info.php` ausliefert, behält
diesen Pfad. Übergeben Sie `ProbeRule` Ihre Routen als `AppRoutes`, ein
Objekt mit einer einzigen Methode, `answering(visitor)`, die die Route
zurückgibt, die den Pfad des Besuchers bedient, oder `None`.
`StaticAppRoutes` nimmt eine Liste von Pfaden entgegen, die als Muster
geschrieben werden:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Oder fragen Sie den Router Ihres Frameworks. Ein `AppRoutes` darf keine
Ausnahme auslösen und darf keine Route mitzählen, die auf alles antwortet
(eine Catch-all-Route wie `/<path:anything>`, ein Fallback): Solche Routen
würden jeden Pfad zu Ihrem machen.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

Die Stufe fragt nur bei einem Pfad nach, auf den ein Muster zutrifft,
sodass der Router bei gewöhnlichen Anfragen nicht konsultiert wird. Ohne
`routes` bestimmen allein die Ausnahmen, welche Pfade Ihnen gehören.

### Single-Page-Apps und Catch-all-Routen {#single-page-apps-and-catch-all-routes}

Eine Single-Page-App oder eine Catch-all-Route leitet jeden Pfad an
denselben Handler weiter, sodass kein Probe-Pfad jemals „Ihnen“ gehört
und die Stufe jeden davon ablehnt, bevor der Handler ausgeführt wird.
Wenn Ihr Frontend einen Pfad routet, den ein Muster auflistet (eine
`/backups`-Seite, eine `/adminer`-Ansicht), nehmen Sie ihn in die
Ausnahmen auf oder schalten Sie seine Gruppe aus; `probes.find()` zeigt
Ihnen, welches Muster auf einen Pfad zutrifft.

## Treffer, die nicht sperren {#hits-that-do-not-ban}

Alles Übrige funktioniert wie beim
[Honeypot](honeypot.md#hits-that-do-not-ban):

- Eine interne Adresse wird abgelehnt, aber niemals gesperrt.
- Eine manuelle Sperre bleibt unverändert bestehen.
- Ein Client, der den User-Agent eines vertrauenswürdigen Crawlers angibt
  (eines der `crawlers`, die Sie übergeben), ohne verifiziert zu werden,
  wird für höchstens 10 Minuten gesperrt.
- Eine Browser-Anfrage, die für eine andere Website gestellt wurde (ein
  `<img>` auf einer fremden Seite, das auf `/.env` zeigt), wird abgelehnt,
  aber nicht gesperrt, sofern Sie nicht `ban_cross_site=True` übergeben;
  unter [Anfragen für andere Websites sperren](cross-site-bans.md) lesen
  Sie, was dieser Schalter abfängt und was nicht.

Belassen Sie die Stufe unterhalb der IP-Regel, der gespeicherten Regeln
und der vertrauenswürdigen Crawler; geben Sie Ihre eigenen
Sicherheits-Scanner frei, bevor Sie sie auf die Website richten. Eine vor
der Anwendung gecachte Seite (ein CDN, eine vom Webserver direkt
ausgelieferte statische Datei) erreicht Python niemals; ebenso wenig eine
Probe, die der Webserver selbst beantwortet, wie `/.git/config` unter
einer Regel, die Dotfiles sperrt.

## Siehe auch {#see-also}

- [Honeypot](honeypot.md).
- [Anfragen für andere Websites sperren](cross-site-bans.md).
- [Regelkomponenten](rule-components.md#try-a-request): einen Pfad gegen
  die Pipeline testen.
