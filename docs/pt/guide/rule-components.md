# Componentes de regras

[Toda a documentação](README.md)

No pacote PHP, a página Componentes de regras do painel administrativo
ordena os estágios de inspeção, ativa-os e desativa-os e cria novos
componentes sem código. A versão em Python não tem painel, mas traz todas as
peças sobre as quais essa página se apoia, então você pode oferecer o mesmo
aos seus próprios administradores ou manter tudo no código. Esta página
aborda de onde vem a ordem, a verificação de ordem que avalia uma ordem, a
alteração da ordem em tempo de execução, os componentes construídos a partir
de dados e o teste simulado (*dry run*) que avalia uma requisição contra o
pipeline. Para os estágios em si, consulte
[Como funciona](how-it-works.md).

## De onde vem a ordem {#where-the-order-comes-from}

O pipeline mais simples é a lista que você passa ao `InspectionPipeline`:
os estágios são executados nessa ordem, e um estágio que você deixa de fora
não custa nada. Para permitir que a ordem mude sem um deploy, descreva o
pipeline como um `PipelineLayout`: os estágios que você configura, os
estágios próprios do Shieldon (`BuiltinStages.CLASSES`) e seus componentes,
com o que foi armazenado sobre eles em três configurações de tempo de
execução:

- `pipeline.order`: a ordem, armazenada apenas quando difere do padrão.
- `pipeline.enabled` e `pipeline.disabled`: os estágios ativados ou
  desativados em relação ao seu padrão. Um estágio que nunca foi alternado
  continua seguindo a configuração.

Elas são mescladas com a configuração sempre que você monta o layout:

- Sem nada armazenado, os estágios configurados são executados na sua
  ordem. Os estágios próprios do Shieldon que a configuração deixa de fora
  também são listados, desativados, após o estágio integrado que os precede
  na ordem padrão; os componentes ficam antes do primeiro filtro,
  desativados.
- Uma ordem armazenada é mantida. Um estágio adicionado desde então (uma
  classe adicionada à configuração, um novo componente) é posicionado após
  o estágio que o precede na ordem padrão; um estágio que não existe mais é
  omitido e listado em `layout.unknown`.
- Um estágio em `pipeline.disabled` fica desativado, um em
  `pipeline.enabled` fica ativado e qualquer outro fica ativado quando a
  configuração o lista.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

Apenas os estágios ativados são construídos, portanto um estágio
desativado nunca executa seu construtor, e opções inválidas nele não podem
quebrar uma requisição. `layout.entries` lista todos os estágios, ativados
ou não, com sua descrição (um nome, o que decide, quanto custa em uma
requisição), que é o que uma página administrativa sua mostraria. Dê ao
`PipelineEntry` de um estágio próprio seu a origem `StageSource.APP`.

## A verificação de ordem {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` avalia os estágios ativados,
em ordem, e retorna seus achados; `finding.is_error()` indica quais devem
ser recusados. Apenas estágios que declaram o que são
([`DescribedStage`](extending.md#describing-your-stage)) são avaliados.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Algumas regras se aplicam a qualquer estágio, pelo que ele declara fazer:

| Achado | Tipo | Por quê |
|---|---|---|
| Um estágio que pode permitir é executado abaixo de um filtro | erro para estágios próprios do Shieldon, aviso para um componente ou estágio da aplicação | O visitante que ele deixa passar é contado, e pode ser desafiado, antes. Um componente pode fazer isso de propósito (contar todos, depois deixar uma API passar pela verificação de cookie). |
| Um estágio que nega ou desafia (não é filtro, e não pode permitir) é executado abaixo de um filtro | aviso | A requisição é contada primeiro, e o filtro pode desafiá-la ou bani-la em vez disso. |
| Uma consulta DNS que não pode permitir é executada antes de um estágio mais barato que nega | aviso | A requisição que o estágio barato negaria custa uma consulta. |
| Todos os estágios estão desativados | aviso | Toda requisição passa livremente. |

Outras protegem o que um administrador espera dos estágios próprios do
Shieldon, pelo seu id:

| Achado | Tipo | Por quê |
|---|---|---|
| As regras armazenadas (`rule_list`) são executadas abaixo de um estágio que bloqueia (não é filtro), exceto a regra de IP e um estágio que pode permitir (a próxima linha) | erro | Um endereço permitido com `AllowIp` ainda pode ser bloqueado. |
| Um estágio que pode permitir, exceto a regra de IP, é executado acima das regras armazenadas | erro para os rastreadores confiáveis, aviso para um componente ou estágio da aplicação | Quem ele deixa entrar pula os banimentos manuais e temporários. |
| A regra de IP (`ip`) é executada abaixo de um estágio que bloqueia, exceto as regras armazenadas | erro | Sua lista de permissão deixa de prevalecer. |
| As regras armazenadas são executadas acima da regra de IP | aviso | Um banimento prevalece sobre a lista de permissão de IP. |
| Um componente ou estágio da aplicação que pode permitir é executado acima da regra de IP | aviso | Quem ele deixa entrar pula a lista de negação de IP. |
| Um estágio que bloqueia (não é filtro) e não pode permitir, exceto a regra de IP, as regras armazenadas e um estágio que solicita banimentos, é executado acima dos rastreadores confiáveis | aviso | Um mecanismo de busca real que corresponda a ele é bloqueado antes de ser verificado. |
| Um estágio que solicita banimentos (o honeypot, as sondas de scanner) é executado acima de um estágio que pode permitir, exceto a regra de IP e as regras armazenadas | aviso | Quem aquele estágio deixaria entrar, como um rastreador confiável, é banido em vez disso. |
| O limite de usuários on-line é executado sem o filtro de frequência acima dele | aviso | Um bot que descarta seu cookie ocupa um lugar a cada requisição. |
| As regras armazenadas estão desativadas enquanto os banimentos temporários estão ativados | aviso | Banimentos são gravados e nada age sobre eles. |

Portanto, mantenha o [honeypot](honeypot.md#where-it-sits-in-the-order) e
as [sondas de scanner](scanner-probes.md#hits-that-do-not-ban) abaixo da
regra de IP, das regras armazenadas e dos rastreadores confiáveis.

Os avisos que afrouxam o firewall (um componente ou estágio da aplicação
que pode permitir acima das regras armazenadas ou da regra de IP, as regras
armazenadas desativadas enquanto banimentos temporários estão ativados,
todos os estágios desativados) indicam isso por meio de
`finding.problem.needs_confirmation()`: uma página administrativa sua deve
pedir a senha novamente antes de salvá-los, como faz o painel PHP.

## Alterando a ordem em tempo de execução {#changing-the-order-at-run-time}

`ArrangePipeline` armazena uma nova ordem e os interruptores: a verificação
roda primeiro, uma ordem com erro levanta `PipelineRefused` (seus
`findings` dizem por quê) e nada é armazenado; caso contrário, apenas o que
difere da configuração é gravado por meio de
[`UpdateSettings`](configuration.md#changing-a-setting), de modo que todo
servidor o lê a partir da requisição seguinte:

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` nomeia cada estágio uma vez e `disabled`, cada estágio que fica
desativado depois; qualquer estágio que ele deixe de fora é ativado.

`layout.reset()` devolve o layout sem nada armazenado, e
`layout.to_settings()`, os valores a armazenar e as chaves a descartar para
um layout seu. Duas pessoas salvando ao mesmo tempo podem, cada uma,
passar na verificação isoladamente; mantenha um lock próprio em torno da
alteração se a sua página administrativa permitir isso.

## Componentes construídos a partir de dados {#components-built-from-data}

Um componente é um estágio construído a partir de dados em vez de código:
um nome, para que serve, de uma a 20 condições, se uma requisição deve
atender a todas ou a qualquer uma delas, e então permitir, negar ou
desafiá-la. `ComponentStage` o executa na sua própria posição no pipeline,
como `component:<id>`. Uma condição lê o caminho (é igual a, começa com,
corresponde a um padrão), o método, um cabeçalho (está presente, é igual
a, contém), o user agent (contém, é igual a) ou o endereço (em uma faixa
IPv4 ou IPv6), e pode ser negada.

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` verifica tudo e levanta `InvalidComponent` (um
`ValueError` cujo `field` indica o que está errado) para dados que não se
encaixam, como uma linha editada manualmente. Para participar de um layout,
dê a cada um um `PipelineEntry(component.describe(), StageSource.PANEL,
False, component=component)`; um novo componente começa desativado.
Guarde-os em um store seu por trás do contrato `ComponentRepository` (no
máximo 100, `Component.MAX_COMPONENTS`).

### Como um caminho é correspondido {#how-a-path-is-matched}

- O caminho de uma requisição é lido de duas maneiras, ambas decodificadas
  uma vez: como um roteador o corresponde (`Visitor.router_path`: a `/`
  final removida, depois decodificado, de modo que `//` inicial, `.`, `..`
  e uma `/` codificada permanecem), e resolvido
  (`Visitor.normalized_path`), com esses elementos colapsados. Assim,
  `/%61dmin` e `/admin/` resultam em `/admin` de ambas as formas, enquanto
  `/x/../admin`, `//admin` e `/admin%2F` são outras rotas para um roteador
  e `/admin` quando resolvidos. Como uma permissão exige ambas as leituras,
  isso peca pelo excesso de cautela. "Começa com" nunca considera um
  segmento vazio como abaixo do caminho, portanto `/webhooks//x` não está
  sob `/webhooks`.
- Um componente que nega ou desafia corresponde quando suas condições se
  cumprem em qualquer uma das leituras, então `/x/../admin` ainda é
  bloqueado por uma negação em `/admin`; um que permite corresponde apenas
  quando se cumprem em ambas, de modo que `/x/../webhooks` ou
  `/webhooks/../admin` não podem se aproveitar de uma permissão escrita
  para `/webhooks`. Uma condição de caminho negada segue a mesma regra.
- O caminho de uma condição é escrito já resolvido (decodificado, sem
  `//`, `.`, `..` ou `/` final).
- "É igual a" compara o caminho inteiro; "começa com" para em um segmento,
  portanto `/webhooks` corresponde a `/webhooks` e `/webhooks/github`, mas
  não a `/webhooksevil`; o `*` de um padrão representa qualquer sequência
  de caracteres, incluindo `/`.
- Um método `GET` também corresponde a `HEAD`, que todo framework responde
  como um `GET`.

Não há expressões regulares, portanto uma condição não pode ser tornada
lenta; um padrão comporta no máximo 8 `*`. Uma requisição bloqueada por um
componente recebe o motivo `custom_rule` e o nome do componente como
detalhe. Componentes não podem ler a query string ou o corpo (um `Visitor`
não guarda nenhum dos dois). Para qualquer coisa que uma condição não
consiga expressar, escreva um
[estágio próprio seu](extending.md#your-own-stage).

## Testar uma requisição {#try-a-request}

`PipelineTrial` executa uma requisição de exemplo por um layout e informa
qual estágio a decidiria e por quê. Apenas os estágios verificados em
memória são executados (as regras de IP, de user agent e de cabeçalho, o
honeypot, as sondas de scanner, os componentes e um estágio seu que declare
isso): as regras armazenadas, os rastreadores confiáveis, a regra de DNS
reverso e os filtros são pulados, de modo que o teste não conta, não grava
e não consulta nada.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Veja também {#see-also}

- [Como funciona](how-it-works.md): os estágios e seus veredictos.
- [Extensão](extending.md): estágios próprios seus, que participam do
  layout e da verificação.
- [Configuração](configuration.md#run-time-settings): as configurações que
  o layout lê.
