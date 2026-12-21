# Konfiguration

[Gesamte Dokumentation](README.md)

Shieldon for Python wird im Code konfiguriert: Sie bauen die Stufen mit
ihren Optionen auf und übergeben sie der `Firewall`. Einige Optionen
lassen sich auch zur Laufzeit ändern; sie werden in der Datenbank
gespeichert und über Ihre statische Konfiguration gelegt. Diese Seite
listet die Optionen und Standardwerte jeder Stufe auf, die
Laufzeiteinstellungen und wie Sie sie ohne Neustart anwenden, sowie die
Seiten, die Besucher sehen.

## Die Stufen {#the-stages}

Jede Option ist ein Konstruktorargument. Die Tabelle zeigt, was jede
Stufe benötigt, und ihre Optionen mit ihren Standardwerten:

| Stufe | Benötigt | Optionen (Standardwerte) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Adressen und CIDR-Bereiche, IPv4 und IPv6. |
| `RuleListRule` | Regel-Repository, Uhr | `escalation=None`: Eine `Escalation(attempts=10, within=5, reset_after=1800)` macht wiederholte temporäre Sperren dauerhaft. |
| `TrustedBotRule` | Resolver, Zähler-Store, Uhr | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` und `lookups_total=100` (pro Minute; `None` für kein globales Limit), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | Fallen-Datei oder Fallen-Set | `ban_seconds=86400` (`None` für dauerhaft), `crawlers=()`, `ban_cross_site=False`. Siehe [Honeypot](honeypot.md). |
| `ProbeRule` | Probe-Katalog | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Siehe [Scanner-Probes](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (Klartext-Teilzeichenketten, ohne Beachtung der Groß-/Kleinschreibung), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (ein Header-Name, dem Teilzeichenketten zugeordnet sind), `require=()` (Header, die gesendet werden müssen, etwa `Accept-Language`). |
| `RdnsRule` | Resolver | `deny=()` (Domains), `require_hostname=False`, `require_forward_match=False`. Ohne gesetzte Option schlägt sie nichts nach. |
| `FrequencyFilter` | Zähler-Store, Uhr | `per_second`, `per_minute`, `per_hour`, `per_day`, jeweils standardmäßig `None` (aus); `ipv6_prefix=64`. |
| `CookieFilter` | Zähler-Store, Uhr | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Siehe [Der JavaScript-Cookie](javascript-cookie.md). |
| `RefererFilter` | Zähler-Store, Uhr | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | Zähler-Store | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | Zähler-Store | `limit=1000` gleichzeitig aktive Besucher, `period=300` Sekunden nach ihrer letzten Anfrage, `ipv6_prefix=64`. |

Und was die `Firewall` neben der Pipeline entgegennimmt:

| Argument | Wirkung |
|---|---|
| `events` | Ein Event-Dispatcher für Protokolle und [Benachrichtigungen](alerts.md). `EventDispatcher` ist ein minimaler. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: sperrt einen herausgeforderten Besucher, bis er das CAPTCHA löst. Siehe [Sperren](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: speichert die Sperren, die der Honeypot, die Scanner-Probes und Ihre eigenen Stufen anfordern. Ohne `counters` sperrt es bereits bei der ersten Anfrage, statt `ban_after` abzuwarten. |
| `clock` | Die Uhr für die Zeitstempel der Events; standardmäßig `SystemClock`. |

Die vollständige Pipeline, in der Reihenfolge, in der die Stufen von
Shieldon sinnvoll sind, mit den Standardgrenzwerten des PHP-Pakets:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Lassen Sie die Stufen weg, die Sie nicht möchten: Eine Stufe, die nicht in
der Liste steht, kostet nichts. Jeder Konstruktor prüft seine Optionen
und löst bei einer unpassenden `ValueError` (oder `TypeError`) aus, sodass
ein Tippfehler den Prozess beim Start anhält, statt die Firewall
unbemerkt zu schwächen.

## Laufzeiteinstellungen {#run-time-settings}

`SettingsSchema.defaults()` listet die Einstellungen auf, die sich zur
Laufzeit ändern dürfen, und was jede akzeptiert. Ihre Schlüssel folgen
der Konfiguration des PHP-Pakets:

| Schlüssel | Inhalt |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Die Listen der IP-Regel. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Die Optionen der übrigen Regeln. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Die Grenzwerte und Zeitfenster der Filter. |
| `bans.temporary_seconds`, `bans.escalation.*` | Die Dauer der temporären Sperre und die Eskalation. |
| `honeypot.*`, `probes.*` | Die Sperren, Gruppen, Muster und Ausnahmen des Honeypots und der Scanner-Probes. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | Der Name des CAPTCHA-Treibers, die Optionen der Seiten, die Aufbewahrungsdauer der Protokolle und die Events der Benachrichtigungen. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | Die Reihenfolge der Stufen und ihre Schalter; siehe [Regelkomponenten](rule-components.md). |
| `edge.*` | Die [Edge-Firewalls](edge-firewalls.md), einschließlich ihrer Zugangsdaten. |

Shieldon speichert und prüft diese Werte; Ihr Code liest sie, wenn er die
Stufen aufbaut (siehe unten), sodass ein Schlüssel, den Sie nie lesen,
nichts ändert. Alles, was eine Klasse, eine Verbindung oder eine Datei
benennt, bleibt bewusst statisch: Eine Einstellung darf niemals Code
laden. Die gespeicherten Werte liegen in einem `SettingsRepository`, etwa
`SqlSettingsRepository`.

`Settings.resolve()` liefert die geltenden Einstellungen: Ihre statische
Konfiguration (verschachtelte Dicts), darüber die gespeicherten Werte,
jeweils typisiert und geprüft. Zeichenketten aus der Umgebung werden als
ihr Typ gelesen ("60" als 60, "false" als False); ein unpassender Wert
löst `InvalidSetting` aus (ein `ValueError`, dessen `key` die Einstellung
benennt), statt übersprungen zu werden, sodass ein Tippfehler die
Firewall niemals unbemerkt schwächt.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

Bauen Sie Ihre Stufen aus den geltenden Einstellungen auf, damit eine zur
Laufzeit vorgenommene Änderung ab der nächsten Anfrage gilt, wie unten
gezeigt.

### Eine Einstellung ändern {#changing-a-setting}

`UpdateSettings` ändert sie. Nur Schlüssel des Schemas werden akzeptiert,
jeder typisiert, und das Ergebnis wird über der statischen Konfiguration
aufgelöst, bevor irgendetwas geschrieben wird, sodass ein Wert, der die
nächste Anfrage zum Scheitern bringen würde, bereits hier abgelehnt wird:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` wird mit den Einstellungen, die dann gelten würden, und den
  geänderten Schlüsseln aufgerufen, bevor irgendetwas geschrieben wird;
  lösen Sie `ValueError` aus, um sie abzulehnen (etwa einen
  CAPTCHA-Treiber, dessen Schlüssel Ihnen fehlen).
- Übergeben Sie einen Event-Dispatcher (`events=`), dann wird nach jeder
  Änderung `SettingsUpdated` ausgelöst.
- Fügen Sie mit `schema.with_settings(...)` eigene Einstellungen hinzu;
  siehe [Erweiterung](extending.md#your-own-settings).

### Änderungen ohne Neustart anwenden {#applying-changes-without-a-restart}

Die Middleware nimmt anstelle des `Guard` auch eine Funktion entgegen und
ruft sie einmal pro Anfrage auf (die ASGI-Middleware in einem
Worker-Thread). Bauen Sie dort den Guard aus den geltenden Einstellungen
auf, behalten Sie ihn und verwerfen Sie ihn, wenn sich die Einstellungen
ändern. `SettingsUpdated` wird nur in dem Prozess ausgelöst, der die
Änderung vorgenommen hat; ein Zeitlimit sorgt dafür, dass die übrigen
Worker nachziehen:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

Halten Sie die Stores (die Datenbankverbindung, den Zähler-Store) aus
`build_guard()` heraus und nutzen Sie sie gemeinsam: Nur die Stufen und
ihre Grenzwerte müssen neu aufgebaut werden.

### Zugangsdaten {#credentials}

Die Zugangsdaten der Edge-Anbieter (`edge.providers.cloudflare.api_token`,
...) können ebenfalls gespeichert werden, sodass sich ein Edge ohne
Deployment einrichten lässt. Sie werden versiegelt gespeichert, niemals im
Klartext: Übergeben Sie `UpdateSettings` eine `SecretBox` (`secrets=`),
ein Objekt mit `seal(secret) -> str` und `open(sealed) -> str` auf Basis
Ihrer eigenen authentifizierten Verschlüsselung, andernfalls lehnt es sie
ab. Die Standardbibliothek bietet keine authentifizierte Verschlüsselung,
daher liefert Shieldon keine `SecretBox` mit: Schreiben Sie eine in Ihrer
Anwendung auf Basis einer Bibliothek, der Sie vertrauen, etwa `Fernet`
oder `AESGCM` aus [cryptography](https://cryptography.io/), und bewahren
Sie den Schlüssel außerhalb der Datenbank auf.
`settings.secret(key, box)` öffnet einen Wert wieder und gibt ein
`Secret` zurück, dessen `repr()` den Wert niemals zeigt; ein
gespeichertes Secret, das sich nicht öffnen lässt (der Schlüssel hat sich
geändert, oder es wurde verändert), löst `UnreadableSecret` aus, das die
Einstellung benennt, niemals aber den Wert.

## Die Seiten, die Besucher sehen {#the-pages-visitors-see}

`Guard` zeichnet die Sperrseite (403 oder 503) und die
Herausforderungsseite (403, oder 422 nach einer falschen Antwort) mit
`DefaultPages`: schlichte englische Seiten ohne externe Ressourcen. Zwei
Argumente ändern sie:

- `pages`: ein Objekt mit `blocked(verdict)` und
  `challenge(form, styles, options)`, die jeweils ein vollständiges
  HTML-Dokument zurückgeben, um die Seiten im Stil und in der Sprache
  Ihrer Website darzustellen. `styles` ist das Stylesheet des CAPTCHAs
  (der Slider hat eines) für ein `<style>` im `<head>`, mit
  `options.nonce`. `DefaultPages(show_reason=True)` ergänzt die
  Sperrseite um den Grundcode, etwa `minutely_limit`.
- `form_options`: eine Funktion des Besuchers und der Frage, ob seine
  letzte Antwort falsch war, die die `FormOptions` des CAPTCHAs
  zurückgibt: die Sprache (`FormOptions("zh-TW")`), die Texte pro Treiber
  (`"image.label"`, `"pow.working"`, `"noscript"`, ...) und Ihre
  Content-Security-Policy-Nonce, die die Treiber an ihre `<script>`- und
  `<style>`-Elemente setzen.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## Siehe auch {#see-also}

- [Installation](installation.md).
- [Sperren, Freigaben und die Bereinigung](actions.md): die Aktionen, die
  Regeln und Einstellungen ändern.
- [Erweiterung](extending.md#your-own-settings): eigene Einstellungen.
