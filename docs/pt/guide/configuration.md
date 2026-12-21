# Configuração

[Toda a documentação](README.md)

O Shieldon for Python é configurado em código: você monta os estágios com suas
opções e os entrega ao `Firewall`. Algumas opções também podem ser alteradas em
tempo de execução, armazenadas no banco de dados e sobrepostas à sua
configuração estática. Esta página lista as opções e os padrões de cada
estágio, as configurações em tempo de execução e como aplicá-las sem
reiniciar, e as páginas que os visitantes veem.

## Os estágios {#the-stages}

Cada opção é um argumento do construtor. A tabela lista o que cada estágio
precisa e suas opções com os respectivos padrões:

| Estágio | Precisa de | Opções (padrões) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Endereços e faixas CIDR, IPv4 e IPv6. |
| `RuleListRule` | repositório de regras, relógio | `escalation=None`: uma `Escalation(attempts=10, within=5, reset_after=1800)` transforma banimentos temporários repetidos em permanentes. |
| `TrustedBotRule` | resolvedor, armazenamento de contadores, relógio | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` e `lookups_total=100` (por minuto; `None` para nenhum limite global), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | arquivo de armadilhas ou conjunto de armadilhas | `ban_seconds=86400` (`None` para banir em definitivo), `crawlers=()`, `ban_cross_site=False`. Consulte [Honeypot](honeypot.md). |
| `ProbeRule` | catálogo de sondas | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Consulte [Sondas de scanner](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (fragmentos de texto simples, sem diferenciar maiúsculas de minúsculas), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (um nome de cabeçalho mapeado para fragmentos), `require=()` (cabeçalhos que devem ser enviados, como `Accept-Language`). |
| `RdnsRule` | resolvedor | `deny=()` (domínios), `require_hostname=False`, `require_forward_match=False`. Sem nenhuma opção definida, ele não consulta nada. |
| `FrequencyFilter` | armazenamento de contadores, relógio | `per_second`, `per_minute`, `per_hour`, `per_day`, cada um `None` (desativado) por padrão; `ipv6_prefix=64`. |
| `CookieFilter` | armazenamento de contadores, relógio | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Consulte [O cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | armazenamento de contadores, relógio | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | armazenamento de contadores | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | armazenamento de contadores | `limit=1000` visitantes on-line, `period=300` segundos após sua última requisição, `ipv6_prefix=64`. |

E o que o `Firewall` recebe além do pipeline:

| Argumento | O que faz |
|---|---|
| `events` | Um despachante de eventos, para logs e [alertas](alerts.md). `EventDispatcher` é um despachante mínimo. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: bane um visitante desafiado até que ele resolva o CAPTCHA. Consulte [Banimentos](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: armazena os banimentos solicitados pelo honeypot, pelas sondas de scanner e pelos seus próprios estágios. Sem `counters`, ele bane já na primeira requisição em vez de esperar por `ban_after`. |
| `clock` | O relógio usado para os horários dos eventos; `SystemClock` por padrão. |

O pipeline completo, na ordem em que os estágios do Shieldon fazem sentido, com
os limites padrão do pacote PHP:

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

Deixe de fora os estágios que você não quiser: um estágio que não está na lista
não custa nada. Cada construtor verifica suas opções e lança `ValueError` (ou
`TypeError`) para uma que não sirva, de modo que um erro de digitação
interrompe o processo na inicialização em vez de enfraquecer o firewall
silenciosamente.

## Configurações em tempo de execução {#run-time-settings}

`SettingsSchema.defaults()` lista as configurações que podem mudar em tempo de
execução e o que cada uma aceita. Suas chaves seguem a configuração do pacote
PHP:

| Chaves | O que contêm |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | As listas da regra de IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | As opções das demais regras. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Os limites e as janelas dos filtros. |
| `bans.temporary_seconds`, `bans.escalation.*` | A duração do banimento temporário e a escalada. |
| `honeypot.*`, `probes.*` | Os banimentos, grupos, padrões e exceções do honeypot e das sondas de scanner. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | O nome do driver de CAPTCHA, as opções das páginas, a retenção dos logs e os eventos dos alertas. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | A ordem dos estágios e suas chaves de ativação; consulte [Componentes de regras](rule-components.md). |
| `edge.*` | Os [firewalls de borda](edge-firewalls.md), incluindo suas credenciais. |

O Shieldon armazena e valida esses valores; o seu código os lê ao montar os
estágios (veja abaixo), de modo que uma chave que você nunca lê não altera
nada. Tudo o que nomeia uma classe, uma conexão ou um arquivo permanece
estático propositalmente: uma configuração nunca deve carregar código. Os
valores armazenados ficam em um `SettingsRepository`, como o
`SqlSettingsRepository`.

`Settings.resolve()` fornece as configurações em vigor: a sua configuração
estática (dicts aninhados) com os valores armazenados por cima, cada um
tipado e validado. Strings vindas do ambiente são lidas conforme o seu tipo
("60" como 60, "false" como False); um valor que não sirva lança
`InvalidSetting` (um `ValueError` cujo `key` nomeia a configuração) em vez de
ser ignorado, de modo que um erro de digitação nunca enfraquece o firewall sem
que se perceba.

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

Monte os seus estágios a partir das configurações em vigor, para que uma
alteração feita em tempo de execução valha a partir da próxima requisição,
como mostrado abaixo.

### Alterar uma configuração {#changing-a-setting}

`UpdateSettings` as altera. Apenas chaves do schema são aceitas, cada uma
tipada, e o resultado é resolvido sobre a configuração estática antes que
qualquer coisa seja gravada, de modo que um valor que quebraria a próxima
requisição é recusado aqui:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` é chamado com as configurações que estariam em vigor e as chaves
  alteradas, antes que qualquer coisa seja gravada; lance `ValueError` para
  recusá-las (um driver de CAPTCHA cujas chaves você não tem, por exemplo).
- Passe a ele um despachante de eventos (`events=`) e ele despacha
  `SettingsUpdated` após cada alteração.
- Adicione configurações próprias com `schema.with_settings(...)`; consulte
  [Extensão](extending.md#your-own-settings).

### Aplicar alterações sem reiniciar {#applying-changes-without-a-restart}

O middleware aceita uma função no lugar do `Guard` e a chama uma vez por
requisição (o ASGI, em uma thread de worker). Monte o Guard ali a partir das
configurações em vigor, guarde-o e descarte-o quando as configurações mudarem.
`SettingsUpdated` é despachado apenas no processo que fez a alteração, então um
limite de tempo faz com que os demais workers acompanhem:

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

Mantenha os armazenamentos (a conexão com o banco de dados, o armazenamento de
contadores) fora de `build_guard()` e compartilhe-os: apenas os estágios e seus
limites precisam ser montados de novo.

### Credenciais {#credentials}

As credenciais dos provedores de borda (`edge.providers.cloudflare.api_token`,
...) também podem ser armazenadas, de modo que uma borda pode ser configurada
sem um deploy. Elas são armazenadas seladas, nunca em texto claro: passe ao
`UpdateSettings` um `SecretBox` (`secrets=`), um objeto com
`seal(secret) -> str` e `open(sealed) -> str` sobre a sua própria criptografia
autenticada, ou ele as recusa. A biblioteca padrão não tem criptografia
autenticada, então o Shieldon não traz nenhum `SecretBox`: escreva um na sua
aplicação sobre uma biblioteca em que você confie, como o `Fernet` ou o
`AESGCM` da [cryptography](https://cryptography.io/), com a chave mantida fora
do banco de dados. `settings.secret(key, box)` abre um deles novamente e
retorna um `Secret`, cujo `repr()` nunca exibe o valor; um segredo armazenado
que não possa ser aberto (a chave mudou ou ele foi alterado) lança
`UnreadableSecret`, nomeando a configuração e nunca o valor.

## As páginas que os visitantes veem {#the-pages-visitors-see}

O `Guard` desenha a página de bloqueio (403 ou 503) e a página de desafio
(403, ou 422 após uma resposta errada) com `DefaultPages`: páginas simples em
inglês, sem recursos externos. Dois argumentos as alteram:

- `pages`: um objeto com `blocked(verdict)` e
  `challenge(form, styles, options)`, cada um retornando um documento HTML
  completo, para desenhar as páginas no estilo e no idioma do seu site.
  `styles` é a folha de estilos do CAPTCHA (o quebra-cabeça deslizante tem
  uma), para um `<style>` no `<head>`, com `options.nonce`.
  `DefaultPages(show_reason=True)` adiciona o código de motivo, como
  `minutely_limit`, à página de bloqueio.
- `form_options`: uma função do visitante e de se a sua última resposta
  falhou, que retorna as `FormOptions` do CAPTCHA: o idioma
  (`FormOptions("zh-TW")`), os textos por driver (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) e o nonce da sua Content-Security-Policy,
  que os drivers colocam em seus `<script>` e `<style>`.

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

## Veja também {#see-also}

- [Instalação](installation.md).
- [Banimentos, permissões e a limpeza](actions.md): as ações que alteram regras
  e configurações.
- [Extensão](extending.md#your-own-settings): configurações próprias.
