# Extensão

[Toda a documentação](README.md)

O Shieldon foi feito para ser estendido em alguns pontos bem definidos.
Esta página aborda como escrever um estágio próprio e descrevê-lo, como
solicitar um banimento a partir de um estágio, como adicionar um driver de
CAPTCHA, como adicionar configurações em tempo de execução e como
substituir os armazenamentos.

## Seu próprio estágio {#your-own-stage}

Um estágio é qualquer objeto com `inspect(visitor)`, que retorna um
`Verdict` ou `None` (o contrato `shieldon.inspection.stage.Stage`).
Coloque-o no pipeline no lugar a que ele pertence. Dê a ele também um
método `reset(visitor)` (`Resettable`) se ele contar por visitante, para
que um CAPTCHA resolvido reinicie a sua contagem. Dê aos seus vereditos
`Reason.CUSTOM_RULE` e informe no detalhe qual regra correspondeu: os logs
mostram ambos, e os motivos embutidos ficam reservados aos estágios
embutidos.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

Retorne `None` para deixar o próximo estágio decidir. Quando nenhum
estágio decide, o veredito do pipeline é `Verdict.undecided_allow()`, cuja
ação é `Action.ALLOW`: teste um veredito com `is_allowed()` ou pela sua
`action`, nunca comparando-o com `Verdict.allow()`.

Um estágio roda em toda requisição, na thread da requisição: mantenha-o
barato e deixe qualquer coisa lenta (um banco de dados, DNS) atrás de um
cache. Ele não deve lançar exceção para uma requisição que não consiga
classificar; um estágio que lança exceção faz a requisição falhar, já que o
firewall falha fechado.

### Descrevendo o seu estágio {#describing-your-stage}

Para dar a ele um nome, uma descrição, suas opções e o que ele decide,
herde de `DescribedStage`: o seu método de classe `describe()` é lido sem
construir o estágio, de modo que um estágio desativado não custa nada. O id
é o nome que uma ordem armazenada usa (uma letra minúscula, seguida de
letras minúsculas, dígitos, `_`, `.` e `-`, no máximo 64 caracteres),
portanto mantenha-o depois de publicado; a
[verificação de ordem](rule-components.md#the-order-check) avalia o estágio
pelo seu tipo, vereditos e custo.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings` lista os prefixos de chave das configurações em tempo de
execução que são as suas opções ([suas próprias configurações](#your-own-settings)),
para que uma página de administração própria as mostre ao lado do estágio.
`StageCost.MEMORY` informa ao `PipelineTrial` que ele pode executar o
estágio em uma requisição de exemplo; declare-o apenas quando o estágio lê
somente a requisição e não guarda nada.

### Solicitando um banimento {#asking-for-a-ban}

Um estágio pode pedir ao firewall que bana o visitante, como fazem o
honeypot e as sondas de scanner: retorne
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (ou
`BanRequest.for_good()`) e descreva-o com `bans=True`, para que a
verificação de ordem avise quando ele rodar acima de um estágio que deixa
visitantes passarem. `BanRequest.for_seconds(3600).waiting_for(3, 600)`
aguarda a terceira requisição desse tipo vinda do endereço em até 600
segundos, contada no armazenamento de contadores que você passa a
`RequestedBans`. Um endereço interno nunca é banido, nem um banimento
manual é substituído. O banimento gera um [alerta](alerts.md) como
`stage_ban`; um banimento definitivo é enviado aos
[firewalls de borda](edge-firewalls.md).

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## Seu próprio CAPTCHA {#your-own-captcha}

Um driver é qualquer objeto com `form(visitor, options)`, que retorna o
HTML dos campos a serem colocados no formulário de desafio, e
`verify(visitor, input)`, que informa se os campos enviados o resolvem (o
contrato `CaptchaInterface`). Herde de `HasStyles` (um único método,
`styles()`) quando o seu formulário precisar de uma folha de estilos; o
middleware a coloca no `<head>` da página de desafio. Passe-o ao `Guard`
como qualquer outro driver:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

Um driver real vincula a sua resposta ao visitante e a consome uma única
vez, como fazem os drivers auto-hospedados com seus tokens assinados e o
armazenamento de contadores; escape tudo o que ele colocar no formulário.

## Suas próprias configurações {#your-own-settings}

Adicione configurações ao schema para tornar as suas próprias opções
editáveis em tempo de execução, validadas como as do Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Passe o schema a `Settings.resolve()` e a `UpdateSettings`; veja
[Configurações em tempo de execução](configuration.md#run-time-settings).

## Outros armazenamentos {#other-stores}

Todo armazenamento é um contrato (um `typing.Protocol` em
`shieldon.contracts`), de modo que um armazenamento próprio não precisa de
classe base:

| Contrato | Do Shieldon | O que guarda |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Banimentos e permissões. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Requisições bloqueadas. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Configurações em tempo de execução. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | As execuções da sincronização com a borda. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Contadores e pools. |
| `Cache` | nenhum: escreva um sobre o seu cache, veja [Armazenamento](storage.md#a-cache-of-your-own) | O que `CacheCounterStore` e `CachedResolver` guardam. |
| `ComponentRepository` | nenhum | [Componentes](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | Consultas DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | Eventos: qualquer objeto com `dispatch(event)`. |

A suíte de testes executa os mesmos testes de contrato em todo
armazenamento que o Shieldon inclui; execute-os também no seu, a partir do
repositório do pacote.

## Veja também {#see-also}

- [Como funciona](how-it-works.md): o pipeline ao qual o seu estágio se
  junta.
- [Componentes de regras](rule-components.md): a verificação de ordem e o
  dry run.
- [PORTING.md](../../../PORTING.md): como a versão em Python segue o código
  PHP.
