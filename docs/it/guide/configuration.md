# Configurazione

[Tutta la documentazione](README.md)

Shieldon for Python si configura nel codice: costruisci le fasi con le loro opzioni e le passi al `Firewall`. Alcune opzioni possono anche essere modificate a runtime, salvate nel database e sovrapposte alla configurazione statica. Questa pagina elenca le opzioni e i valori predefiniti di ogni fase, le impostazioni a runtime e come applicarle senza riavvio, e le pagine che vedono i visitatori.

## Le fasi {#the-stages}

Ogni opzione è un argomento del costruttore. La tabella elenca ciò di cui ha bisogno ogni fase e le sue opzioni con i rispettivi valori predefiniti:

| Fase | Richiede | Opzioni (valori predefiniti) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Indirizzi e intervalli CIDR, IPv4 e IPv6. |
| `RuleListRule` | repository delle regole, clock | `escalation=None`: un `Escalation(attempts=10, within=5, reset_after=1800)` rende permanenti i ban temporanei ripetuti. |
| `TrustedBotRule` | resolver, store dei contatori, clock | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` e `lookups_total=100` (al minuto; `None` per nessun limite globale), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | file trappola o insieme di trappole | `ban_seconds=86400` (`None` per un ban definitivo), `crawlers=()`, `ban_cross_site=False`. Consulta [Honeypot](honeypot.md). |
| `ProbeRule` | catalogo delle sonde | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Consulta [Sonde degli scanner](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (frammenti di testo semplice, senza distinzione tra maiuscole e minuscole), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (un nome di header associato a frammenti), `require=()` (header che devono essere inviati, come `Accept-Language`). |
| `RdnsRule` | resolver | `deny=()` (domini), `require_hostname=False`, `require_forward_match=False`. Senza alcuna opzione impostata non esegue alcuna ricerca. |
| `FrequencyFilter` | store dei contatori, clock | `per_second`, `per_minute`, `per_hour`, `per_day`, ciascuno `None` (disattivato) per impostazione predefinita; `ipv6_prefix=64`. |
| `CookieFilter` | store dei contatori, clock | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Consulta [Il cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | store dei contatori, clock | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | store dei contatori | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | store dei contatori | `limit=1000` visitatori online, `period=300` secondi dopo la loro ultima richiesta, `ipv6_prefix=64`. |

E cosa accetta il `Firewall` oltre alla pipeline:

| Argomento | Cosa fa |
|---|---|
| `events` | Un dispatcher di eventi, per i log e gli [avvisi](alerts.md). `EventDispatcher` ne è uno minimale. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: banna un visitatore sfidato finché non risolve il CAPTCHA. Consulta [Ban](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: salva i ban richiesti dall'honeypot, dalle sonde degli scanner e dalle tue fasi. Senza `counters` banna alla prima richiesta invece di attendere `ban_after`. |
| `clock` | Il clock per gli orari degli eventi; `SystemClock` per impostazione predefinita. |

L'intera pipeline, nell'ordine in cui le fasi di Shieldon hanno senso, con i limiti predefiniti del pacchetto PHP:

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

Ometti le fasi che non vuoi: una fase che non è nella lista non costa nulla. Ogni costruttore verifica le proprie opzioni e solleva `ValueError` (o `TypeError`) per quelle non valide, così un errore di battitura blocca il processo all'avvio invece di indebolire silenziosamente il firewall.

## Impostazioni a runtime {#run-time-settings}

`SettingsSchema.defaults()` elenca le impostazioni che possono cambiare a runtime e cosa accetta ciascuna. Le loro chiavi seguono la configurazione del pacchetto PHP:

| Chiavi | Cosa contengono |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Le liste della regola IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Le opzioni delle altre regole. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | I limiti e le finestre dei filtri. |
| `bans.temporary_seconds`, `bans.escalation.*` | La durata del ban temporaneo e l'escalation. |
| `honeypot.*`, `probes.*` | I ban, i gruppi, i pattern e le eccezioni dell'honeypot e delle sonde degli scanner. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | Il nome del driver CAPTCHA, le opzioni delle pagine, la conservazione dei log e gli eventi degli avvisi. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | L'ordine delle fasi e la loro attivazione; consulta [Componenti delle regole](rule-components.md). |
| `edge.*` | I [firewall edge](edge-firewalls.md), credenziali incluse. |

Shieldon salva e verifica questi valori; è il tuo codice a leggerli quando costruisce le fasi (vedi sotto), quindi una chiave che non leggi mai non cambia nulla. Tutto ciò che nomina una classe, una connessione o un file resta volutamente statico: un'impostazione non deve mai caricare codice. I valori salvati risiedono in un `SettingsRepository`, come `SqlSettingsRepository`.

`Settings.resolve()` restituisce le impostazioni in vigore: la tua configurazione statica (dict annidati) con i valori salvati sovrapposti, ciascuno tipizzato e verificato. Le stringhe provenienti dall'ambiente vengono lette secondo il loro tipo ("60" come 60, "false" come False); un valore non valido solleva `InvalidSetting` (un `ValueError` il cui `key` indica l'impostazione) invece di essere ignorato, così un errore di battitura non indebolisce mai il firewall senza che nessuno se ne accorga.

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

Costruisci le fasi a partire dalle impostazioni in vigore, così una modifica fatta a runtime si applica dalla richiesta successiva, come mostrato sotto.

### Modificare un'impostazione {#changing-a-setting}

`UpdateSettings` le modifica. Sono accettate solo le chiavi dello schema, ciascuna tipizzata, e il risultato viene risolto sopra la configurazione statica prima che venga scritto qualsiasi cosa, quindi un valore che romperebbe la richiesta successiva viene rifiutato qui:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` viene chiamato con le impostazioni che sarebbero in vigore e le chiavi modificate, prima che venga scritto qualsiasi cosa; solleva `ValueError` per rifiutarle (ad esempio un driver CAPTCHA di cui non possiedi le chiavi).
- Passagli un dispatcher di eventi (`events=`) e invierà `SettingsUpdated` dopo ogni modifica.
- Aggiungi impostazioni tue con `schema.with_settings(...)`; consulta [Estensione](extending.md#your-own-settings).

### Applicare le modifiche senza riavvio {#applying-changes-without-a-restart}

Il middleware accetta una funzione al posto del `Guard` e la chiama una volta per richiesta (quello ASGI in un thread worker). Costruisci lì il Guard a partire dalle impostazioni in vigore, conservalo e scartalo quando le impostazioni cambiano. `SettingsUpdated` viene inviato solo nel processo che ha effettuato la modifica, quindi un limite di tempo fa sì che gli altri worker si allineino:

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

Tieni gli store (la connessione al database, lo store dei contatori) fuori da `build_guard()` e condividili: solo le fasi e i loro limiti devono essere ricostruiti.

### Credenziali {#credentials}

Anche le credenziali dei provider edge (`edge.providers.cloudflare.api_token`, ...) possono essere salvate, così un edge può essere configurato senza un deploy. Vengono salvate cifrate, mai in chiaro: passa a `UpdateSettings` un `SecretBox` (`secrets=`), un oggetto con `seal(secret) -> str` e `open(sealed) -> str` basato su una tua cifratura autenticata, altrimenti le rifiuta. La libreria standard non offre cifratura autenticata, quindi Shieldon non include alcun `SecretBox`: scrivine uno nella tua applicazione basandoti su una libreria di cui ti fidi, come `Fernet` o `AESGCM` di [cryptography](https://cryptography.io/), con la chiave tenuta fuori dal database. `settings.secret(key, box)` lo riapre e restituisce un `Secret`, il cui `repr()` non mostra mai il valore; un segreto salvato che non può essere aperto (la chiave è cambiata, oppure è stato alterato) solleva `UnreadableSecret`, che indica l'impostazione e mai il valore.

## Le pagine che vedono i visitatori {#the-pages-visitors-see}

`Guard` disegna la pagina di blocco (403 o 503) e la pagina di sfida (403, oppure 422 dopo una risposta errata) con `DefaultPages`: semplici pagine in inglese senza risorse esterne. Due argomenti le modificano:

- `pages`: un oggetto con `blocked(verdict)` e `challenge(form, styles, options)`, ciascuno dei quali restituisce un documento HTML completo, per disegnare le pagine nello stile e nella lingua del tuo sito. `styles` è il foglio di stile del CAPTCHA (lo slider ne ha uno) da inserire in uno `<style>` nell'`<head>`, con `options.nonce`. `DefaultPages(show_reason=True)` aggiunge il codice di motivazione, come `minutely_limit`, alla pagina di blocco.
- `form_options`: una funzione del visitatore e dell'eventuale fallimento della sua ultima risposta, che restituisce i `FormOptions` del CAPTCHA: la lingua (`FormOptions("zh-TW")`), i testi per driver (`"image.label"`, `"pow.working"`, `"noscript"`, ...) e il nonce della tua Content-Security-Policy, che i driver applicano ai loro `<script>` e `<style>`.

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

## Vedi anche {#see-also}

- [Installazione](installation.md).
- [Ban, autorizzazioni e pulizia](actions.md): le azioni che modificano regole e impostazioni.
- [Estensione](extending.md#your-own-settings): impostazioni personalizzate.
