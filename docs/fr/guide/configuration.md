# Configuration

[Toute la documentation](README.md)

Shieldon pour Python se configure dans le code : vous construisez les
étapes avec leurs options et les remettez au `Firewall`. Certaines options
peuvent aussi être modifiées à l'exécution, stockées en base de données et
superposées à votre configuration statique. Cette page répertorie les
options de chaque étape et leurs valeurs par défaut, les paramètres
d'exécution et la manière de les appliquer sans redémarrage, ainsi que les
pages que voient les visiteurs.

## Les étapes {#the-stages}

Chaque option est un argument du constructeur. Le tableau indique ce dont
chaque étape a besoin, ainsi que ses options avec leurs valeurs par
défaut :

| Étape | Dépendances | Options (valeurs par défaut) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Adresses et plages CIDR, IPv4 et IPv6. |
| `RuleListRule` | dépôt de règles, horloge | `escalation=None` : une `Escalation(attempts=10, within=5, reset_after=1800)` rend permanents les bannissements temporaires répétés. |
| `TrustedBotRule` | résolveur, stockage de compteurs, horloge | `bots=None` (`TrustedBot.defaults()` : Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` et `lookups_total=100` (par minute ; `None` pour aucune limite globale), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | fichier piège ou ensemble de pièges | `ban_seconds=86400` (`None` pour un bannissement définitif), `crawlers=()`, `ban_cross_site=False`. Voir [Pot de miel](honeypot.md). |
| `ProbeRule` | catalogue de sondes | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Voir [Sondes de scanners](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (fragments en texte brut, insensibles à la casse), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (un nom d'en-tête associé à des fragments), `require=()` (en-têtes qui doivent être envoyés, tels que `Accept-Language`). |
| `RdnsRule` | résolveur | `deny=()` (domaines), `require_hostname=False`, `require_forward_match=False`. Sans aucune option définie, elle n'effectue aucune résolution. |
| `FrequencyFilter` | stockage de compteurs, horloge | `per_second`, `per_minute`, `per_hour`, `per_day`, chacun à `None` (désactivé) par défaut ; `ipv6_prefix=64`. |
| `CookieFilter` | stockage de compteurs, horloge | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Voir [Le cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | stockage de compteurs, horloge | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | stockage de compteurs | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | stockage de compteurs | `limit=1000` visiteurs en ligne, `period=300` secondes après leur dernière requête, `ipv6_prefix=64`. |

Et ce que le `Firewall` accepte en plus du pipeline :

| Argument | Rôle |
|---|---|
| `events` | Un distributeur d'événements, pour les journaux et les [alertes](alerts.md). `EventDispatcher` en est une implémentation minimale. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)` : bannir un visiteur soumis à un défi jusqu'à ce qu'il résolve le CAPTCHA. Voir [Bannissements](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)` : enregistrer les bannissements que demandent le pot de miel, les sondes de scanners et vos propres étapes. Sans `counters`, il bannit dès la première requête au lieu d'attendre `ban_after`. |
| `clock` | L'horloge qui horodate les événements ; `SystemClock` par défaut. |

Le pipeline complet, dans l'ordre où les étapes de Shieldon ont un sens,
avec les limites par défaut du paquet PHP :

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

Laissez de côté les étapes dont vous ne voulez pas : une étape absente de
la liste ne coûte rien. Chaque constructeur vérifie ses options et lève
`ValueError` (ou `TypeError`) pour une option non conforme, de sorte
qu'une faute de frappe arrête le processus au démarrage au lieu
d'affaiblir silencieusement le pare-feu.

## Paramètres d'exécution {#run-time-settings}

`SettingsSchema.defaults()` répertorie les paramètres modifiables à
l'exécution, et ce que chacun accepte. Leurs clés suivent la configuration
du paquet PHP :

| Clés | Contenu |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Les listes de la règle IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Les options des autres règles. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Les limites et fenêtres des filtres. |
| `bans.temporary_seconds`, `bans.escalation.*` | La durée du bannissement temporaire et l'escalade. |
| `honeypot.*`, `probes.*` | Les bannissements, groupes, motifs et exceptions du pot de miel et des sondes de scanners. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | Le nom du pilote CAPTCHA, les options des pages, la durée de conservation des journaux et les événements des alertes. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | L'ordre des étapes et leur activation ; voir [Composants de règles](rule-components.md). |
| `edge.*` | Les [pare-feux en périphérie](edge-firewalls.md), identifiants compris. |

Shieldon stocke et vérifie ces valeurs ; c'est votre code qui les lit
lorsqu'il construit les étapes (voir plus bas), si bien qu'une clé que
vous ne lisez jamais ne change rien. Tout ce qui désigne une classe, une
connexion ou un fichier reste statique à dessein : un paramètre ne doit
jamais charger de code. Les valeurs stockées résident dans un
`SettingsRepository`, tel que `SqlSettingsRepository`.

`Settings.resolve()` fournit les paramètres en vigueur : votre
configuration statique (des dictionnaires imbriqués) surmontée des valeurs
stockées, chacune typée et vérifiée. Les chaînes provenant de
l'environnement sont lues selon leur type (« 60 » comme 60, « false »
comme False) ; une valeur non conforme lève `InvalidSetting` (une
`ValueError` dont l'attribut `key` nomme le paramètre) au lieu d'être
ignorée, de sorte qu'une faute de frappe n'affaiblit jamais le pare-feu à
votre insu.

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

Construisez vos étapes à partir des paramètres en vigueur, afin qu'une
modification effectuée à l'exécution s'applique dès la requête suivante,
comme ci-dessous.

### Modifier un paramètre {#changing-a-setting}

`UpdateSettings` les modifie. Seules les clés du schéma sont acceptées,
chacune typée, et le résultat est résolu par-dessus la configuration
statique avant toute écriture, si bien qu'une valeur qui casserait la
requête suivante est refusée dès cette étape :

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` est appelé avec les paramètres qui seraient en vigueur et les
  clés modifiées, avant toute écriture ; levez `ValueError` pour les
  refuser (par exemple, un pilote CAPTCHA dont vous n'avez pas les clés).
- Fournissez-lui un distributeur d'événements (`events=`) et il distribue
  `SettingsUpdated` après chaque modification.
- Ajoutez vos propres paramètres avec `schema.with_settings(...)` ; voir
  [Extension](extending.md#your-own-settings).

### Appliquer les modifications sans redémarrage {#applying-changes-without-a-restart}

Le middleware accepte une fonction à la place du `Guard`, et l'appelle une
fois par requête (celui en ASGI, dans un thread de travail). Construisez-y
le Guard à partir des paramètres en vigueur, conservez-le, et
abandonnez-le lorsque les paramètres changent. `SettingsUpdated` n'est
distribué que dans le processus qui a effectué la modification ; une
limite de durée permet donc aux autres workers de suivre :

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

Gardez les stockages (la connexion à la base de données, le stockage de
compteurs) en dehors de `build_guard()` et partagez-les : seules les
étapes et leurs limites doivent être reconstruites.

### Identifiants {#credentials}

Les identifiants des fournisseurs de périphérie
(`edge.providers.cloudflare.api_token`, ...) peuvent aussi être stockés,
de sorte qu'une périphérie peut être configurée sans redéploiement. Ils
sont stockés scellés, jamais en clair : fournissez à `UpdateSettings` une
`SecretBox` (`secrets=`), un objet doté de `seal(secret) -> str` et de
`open(sealed) -> str` reposant sur votre propre chiffrement authentifié,
faute de quoi il les refuse. La bibliothèque standard ne propose aucun
chiffrement authentifié ; Shieldon ne fournit donc pas de `SecretBox` :
écrivez-en une dans votre application en vous appuyant sur une
bibliothèque de confiance, comme `Fernet` ou `AESGCM` de
[cryptography](https://cryptography.io/), en conservant la clé hors de la
base de données. `settings.secret(key, box)` en rouvre un et renvoie un
`Secret`, dont le `repr()` n'affiche jamais la valeur ; un secret stocké
qui ne peut pas être ouvert (la clé a changé, ou il a été altéré) lève
`UnreadableSecret`, qui nomme le paramètre et jamais la valeur.

## Les pages que voient les visiteurs {#the-pages-visitors-see}

`Guard` dessine la page de blocage (403 ou 503) et la page de défi (403,
ou 422 après une mauvaise réponse) avec `DefaultPages` : des pages simples
en anglais, sans ressource externe. Deux arguments permettent de les
modifier :

- `pages` : un objet doté de `blocked(verdict)` et de
  `challenge(form, styles, options)`, chacune renvoyant un document HTML
  complet, pour dessiner les pages dans le style et la langue de votre
  site. `styles` est la feuille de style du CAPTCHA (le puzzle à glissière
  en a une), destinée à un `<style>` dans le `<head>`, avec
  `options.nonce`. `DefaultPages(show_reason=True)` ajoute le code de
  motif, tel que `minutely_limit`, à la page de blocage.
- `form_options` : une fonction du visiteur et du fait que sa dernière
  réponse a échoué ou non, qui renvoie les `FormOptions` du CAPTCHA : la
  langue (`FormOptions("zh-TW")`), les textes par pilote (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) et votre nonce Content-Security-Policy,
  que les pilotes placent sur leurs `<script>` et `<style>`.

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

## Voir aussi {#see-also}

- [Installation](installation.md).
- [Bannissements, autorisations et nettoyage](actions.md) : les actions qui
  modifient les règles et les paramètres.
- [Extension](extending.md#your-own-settings) : vos propres paramètres.
