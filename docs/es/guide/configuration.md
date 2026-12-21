# Configuración

[Toda la documentación](README.md)

Shieldon for Python se configura en código: usted construye las etapas con
sus opciones y se las entrega al `Firewall`. Algunas opciones también pueden
cambiarse en tiempo de ejecución; se guardan en la base de datos y se
superponen a su configuración estática. Esta página enumera las opciones y
los valores predeterminados de cada etapa, los ajustes en tiempo de
ejecución y cómo aplicarlos sin reiniciar, y las páginas que ven los
visitantes.

## Las etapas {#the-stages}

Cada opción es un argumento del constructor. La tabla indica qué necesita
cada etapa y sus opciones con sus valores predeterminados:

| Etapa | Necesita | Opciones (valores predeterminados) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Direcciones y rangos CIDR, IPv4 e IPv6. |
| `RuleListRule` | repositorio de reglas, reloj | `escalation=None`: un `Escalation(attempts=10, within=5, reset_after=1800)` convierte en permanentes los bloqueos temporales repetidos. |
| `TrustedBotRule` | resolvedor, almacén de contadores, reloj | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` y `lookups_total=100` (por minuto; `None` para no tener límite global), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | archivo trampa o conjunto de trampas | `ban_seconds=86400` (`None` para un bloqueo definitivo), `crawlers=()`, `ban_cross_site=False`. Consulte [Honeypot](honeypot.md). |
| `ProbeRule` | catálogo de sondas | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Consulte [Sondas de escáneres](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (fragmentos de texto plano, sin distinguir mayúsculas de minúsculas), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (un nombre de cabecera asociado a fragmentos), `require=()` (cabeceras que deben enviarse, como `Accept-Language`). |
| `RdnsRule` | resolvedor | `deny=()` (dominios), `require_hostname=False`, `require_forward_match=False`. Sin ninguna opción activada no consulta nada. |
| `FrequencyFilter` | almacén de contadores, reloj | `per_second`, `per_minute`, `per_hour`, `per_day`, cada uno `None` (desactivado) por defecto; `ipv6_prefix=64`. |
| `CookieFilter` | almacén de contadores, reloj | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Consulte [La cookie de JavaScript](javascript-cookie.md). |
| `RefererFilter` | almacén de contadores, reloj | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | almacén de contadores | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | almacén de contadores | `limit=1000` visitantes en línea, `period=300` segundos tras su última petición, `ipv6_prefix=64`. |

Y lo que recibe el `Firewall` además del pipeline:

| Argumento | Qué hace |
|---|---|
| `events` | Un despachador de eventos, para los registros y las [alertas](alerts.md). `EventDispatcher` es uno mínimo. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: bloquea a un visitante desafiado hasta que resuelva el CAPTCHA. Consulte [Bloqueos](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: almacena los bloqueos que solicitan el honeypot, las sondas de escáneres y sus propias etapas. Sin `counters`, bloquea en la primera petición en lugar de esperar a `ban_after`. |
| `clock` | El reloj para la hora de los eventos; `SystemClock` por defecto. |

El pipeline completo, en el orden en el que tienen sentido las etapas de
Shieldon, con los límites predeterminados del paquete PHP:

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

Omita las etapas que no desee: una etapa que no está en la lista no cuesta
nada. Cada constructor comprueba sus opciones y lanza `ValueError` (o
`TypeError`) para la que no encaje, de modo que una errata detiene el
proceso al arrancar en lugar de debilitar el firewall sin que nadie lo
note.

## Ajustes en tiempo de ejecución {#run-time-settings}

`SettingsSchema.defaults()` enumera los ajustes que pueden cambiar en
tiempo de ejecución y lo que acepta cada uno. Sus claves siguen la
configuración del paquete PHP:

| Claves | Qué contienen |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Las listas de la regla de IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Las opciones de las demás reglas. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Los límites y ventanas de los filtros. |
| `bans.temporary_seconds`, `bans.escalation.*` | La duración del bloqueo temporal y la escalada. |
| `honeypot.*`, `probes.*` | Los bloqueos, grupos, patrones y excepciones del honeypot y de las sondas de escáneres. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | El nombre del controlador CAPTCHA, las opciones de las páginas, la retención de los registros y los eventos de las alertas. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | El orden de las etapas y sus interruptores; consulte [Componentes de reglas](rule-components.md). |
| `edge.*` | Los [firewalls perimetrales](edge-firewalls.md), incluidas sus credenciales. |

Shieldon almacena y comprueba estos valores; su código los lee al construir
las etapas (véase más abajo), así que una clave que nunca lee no cambia
nada. Todo lo que nombra una clase, una conexión o un archivo permanece
estático a propósito: un ajuste nunca debe cargar código. Los valores
almacenados residen en un `SettingsRepository`, como
`SqlSettingsRepository`.

`Settings.resolve()` devuelve los ajustes vigentes: su configuración
estática (diccionarios anidados) con los valores almacenados superpuestos,
cada uno tipado y comprobado. Las cadenas procedentes del entorno se leen
según su tipo ("60" como 60, "false" como False); un valor que no encaja
lanza `InvalidSetting` (un `ValueError` cuya `key` nombra el ajuste) en
lugar de omitirse, de modo que una errata nunca debilita el firewall sin
que nadie lo note.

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

Construya sus etapas a partir de los ajustes vigentes, de modo que un
cambio hecho en tiempo de ejecución se aplique a partir de la siguiente
petición, como se muestra más abajo.

### Cambiar un ajuste {#changing-a-setting}

`UpdateSettings` los modifica. Solo se aceptan claves del esquema, cada una
tipada, y el resultado se resuelve sobre la configuración estática antes de
escribir nada, de modo que aquí se rechaza un valor que rompería la
siguiente petición:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` se llama con los ajustes que estarían vigentes y las claves
  modificadas, antes de escribir nada; lance `ValueError` para rechazarlos
  (por ejemplo, un controlador CAPTCHA cuyas claves no tiene).
- Pásele un despachador de eventos (`events=`) y despachará
  `SettingsUpdated` después de cada cambio.
- Añada ajustes propios con `schema.with_settings(...)`; consulte
  [Extensión](extending.md#your-own-settings).

### Aplicar los cambios sin reiniciar {#applying-changes-without-a-restart}

El middleware acepta una función en lugar del `Guard` y la llama una vez
por petición (el middleware ASGI, en un hilo de trabajo). Construya allí el
Guard a partir de los ajustes vigentes, consérvelo y descártelo cuando los
ajustes cambien. `SettingsUpdated` solo se despacha en el proceso que hizo
el cambio, así que un límite de tiempo hace que los demás workers se
pongan al día:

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

Mantenga los almacenes (la conexión a la base de datos, el almacén de
contadores) fuera de `build_guard()` y compártalos: solo las etapas y sus
límites necesitan volver a construirse.

### Credenciales {#credentials}

Las credenciales de los proveedores perimetrales
(`edge.providers.cloudflare.api_token`, ...) también pueden almacenarse, de
modo que un servicio perimetral puede configurarse sin desplegar. Se
almacenan selladas, nunca en claro: pase a `UpdateSettings` un `SecretBox`
(`secrets=`), un objeto con `seal(secret) -> str` y `open(sealed) -> str`
sobre su propio cifrado autenticado; de lo contrario, las rechaza. La
biblioteca estándar no ofrece cifrado autenticado, por lo que Shieldon no
incluye ningún `SecretBox`: escriba uno en su aplicación sobre una
biblioteca de su confianza, como `Fernet` o `AESGCM` de
[cryptography](https://cryptography.io/), con la clave guardada fuera de la
base de datos. `settings.secret(key, box)` vuelve a abrir uno y devuelve un
`Secret`, cuyo `repr()` nunca muestra el valor; un secreto almacenado que no
puede abrirse (porque la clave cambió o fue alterado) lanza
`UnreadableSecret`, que nombra el ajuste y nunca el valor.

## Las páginas que ven los visitantes {#the-pages-visitors-see}

`Guard` dibuja la página de bloqueo (403 o 503) y la página del desafío
(403, o 422 tras una respuesta incorrecta) con `DefaultPages`: páginas
sencillas en inglés sin recursos externos. Dos argumentos las modifican:

- `pages`: un objeto con `blocked(verdict)` y
  `challenge(form, styles, options)`, cada uno de los cuales devuelve un
  documento HTML completo, para dibujar las páginas con el estilo y el
  idioma de su sitio. `styles` es la hoja de estilos del CAPTCHA (el
  rompecabezas deslizante tiene una) para un `<style>` en el `<head>`, con
  `options.nonce`. `DefaultPages(show_reason=True)` añade el código de
  motivo, como `minutely_limit`, a la página de bloqueo.
- `form_options`: una función del visitante y de si su última respuesta
  falló, que devuelve las `FormOptions` del CAPTCHA: el idioma
  (`FormOptions("zh-TW")`), los textos por controlador (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) y el nonce de su
  Content-Security-Policy, que los controladores ponen en sus `<script>` y
  `<style>`.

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

## Véase también {#see-also}

- [Instalación](installation.md).
- [Bloqueos, autorizaciones y limpieza](actions.md): las acciones que
  modifican las reglas y los ajustes.
- [Extensión](extending.md#your-own-settings): ajustes propios.
