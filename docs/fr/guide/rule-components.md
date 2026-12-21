# Composants de règles

[Toute la documentation](README.md)

Dans le paquet PHP, la page Composants de règles (*Rule components*) du
panneau d'administration ordonne les étapes d'inspection, les active et
les désactive, et crée de nouveaux composants sans code. Le portage Python
n'a pas de panneau, mais il fournit chacune des briques sur lesquelles
repose cette page : vous pouvez donc offrir la même chose à vos propres
administrateurs, ou tout garder dans le code. Cette page explique d'où
provient l'ordre, la vérification de l'ordre qui juge un ordre, la
modification de l'ordre à l'exécution, les composants construits à partir
de données et le test à blanc (*dry run*) qui évalue une requête sur le
pipeline. Pour le détail des étapes elles-mêmes, consultez
[Comment ça fonctionne](how-it-works.md).

## D'où vient l'ordre {#where-the-order-comes-from}

Le pipeline le plus simple est la liste que vous passez à
`InspectionPipeline` : les étapes s'exécutent dans cet ordre, et une étape
que vous omettez ne coûte rien. Pour que l'ordre puisse changer sans
déploiement, décrivez plutôt le pipeline sous forme de `PipelineLayout` :
les étapes que vous configurez, les étapes propres à Shieldon
(`BuiltinStages.CLASSES`) et vos composants, avec ce qui a été enregistré
par-dessus dans trois paramètres d'exécution :

- `pipeline.order` : l'ordre, enregistré uniquement lorsqu'il diffère de
  celui par défaut.
- `pipeline.enabled` et `pipeline.disabled` : les étapes activées ou
  désactivées par rapport à leur état par défaut. Une étape que vous
  n'avez jamais basculée continue de suivre la configuration.

Ils sont fusionnés avec la configuration chaque fois que vous agencez le
layout :

- Sans rien d'enregistré, les étapes configurées s'exécutent dans leur
  ordre. Les étapes propres à Shieldon omises par la configuration sont
  également listées, désactivées, après l'étape intégrée qui les précède
  dans l'ordre par défaut ; les composants sont placés avant le premier
  filtre, désactivés.
- Un ordre enregistré est conservé. Une étape ajoutée depuis (une classe
  ajoutée à la configuration, un nouveau composant) est insérée après
  l'étape qui la précède dans l'ordre par défaut ; une étape disparue est
  omise et listée dans `layout.unknown`.
- Une étape présente dans `pipeline.disabled` est désactivée, une présente
  dans `pipeline.enabled` est activée, et toute autre est activée lorsque
  la configuration la mentionne.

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

Seules les étapes activées sont construites : une étape désactivée
n'exécute donc jamais son constructeur, et des options invalides ne
peuvent pas faire échouer une requête. `layout.entries` liste chaque
étape, activée ou non, avec sa description (un nom, ce qu'elle décide, ce
qu'elle coûte sur une requête), c'est-à-dire ce qu'afficherait une page
d'administration à vous. Donnez au `PipelineEntry` d'une étape à vous la
source `StageSource.APP`.

## Vérification de l'ordre {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` évalue les étapes activées,
dans l'ordre, et renvoie ses constats ; `finding.is_error()` indique
lesquels doivent être refusés. Seules les étapes qui déclarent ce qu'elles
font ([`DescribedStage`](extending.md#describing-your-stage)) sont
évaluées.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Certaines règles s'appliquent à n'importe quelle étape, d'après ce qu'elle
déclare faire :

| Constat | Gravité | Raison |
|---|---|---|
| Une étape pouvant autoriser s'exécute après un filtre | erreur pour les étapes de Shieldon, avertissement pour un composant ou une étape de l'application | Le visiteur qu'elle laisse passer est d'abord compté, et peut être soumis à un défi. Un composant peut le vouloir intentionnellement (compter tout le monde, puis laisser une API passer le contrôle du cookie). |
| Une étape qui refuse ou soumet un défi (qui n'est pas un filtre et ne peut pas autoriser) s'exécute après un filtre | avertissement | La requête est d'abord comptée, et le filtre peut lui soumettre un défi ou la bannir à la place. |
| Une résolution DNS qui ne peut pas autoriser s'exécute avant une étape moins coûteuse qui refuse | avertissement | La requête que l'étape peu coûteuse aurait refusée entraîne une résolution DNS. |
| Toutes les étapes sont désactivées | avertissement | Toutes les requêtes sont laissées passer. |

D'autres protègent ce qu'un administrateur attend des étapes propres à
Shieldon, d'après leur identifiant :

| Constat | Gravité | Raison |
|---|---|---|
| Les règles stockées (`rule_list`) s'exécutent après une étape qui bloque (autre qu'un filtre), à l'exception de la règle IP et d'une étape pouvant autoriser (ligne suivante) | erreur | Une adresse autorisée avec `AllowIp` peut tout de même être bloquée. |
| Une étape pouvant autoriser, autre que la règle IP, s'exécute avant les règles stockées | erreur pour les robots de confiance, avertissement pour un composant ou une étape de l'application | Ceux qu'elle laisse entrer contournent les bannissements manuels et temporaires. |
| La règle IP (`ip`) s'exécute après une étape qui bloque, autre que les règles stockées | erreur | Sa liste d'autorisation ne l'emporte plus. |
| Les règles stockées s'exécutent avant la règle IP | avertissement | Un bannissement l'emporte sur la liste d'autorisation IP. |
| Un composant ou une étape de l'application pouvant autoriser s'exécute avant la règle IP | avertissement | Ceux qu'il laisse entrer contournent la liste de refus IP. |
| Une étape qui bloque (autre qu'un filtre) et ne peut pas autoriser, autre que la règle IP, les règles stockées et une étape demandant des bannissements, s'exécute avant les robots de confiance | avertissement | Un véritable moteur de recherche qu'elle cible est bloqué avant d'être vérifié. |
| Une étape qui demande des bannissements (le pot de miel, les sondes de scanners) s'exécute avant une étape pouvant autoriser, autre que la règle IP et les règles stockées | avertissement | Quiconque cette étape laisserait entrer, comme un robot de confiance, est banni à la place. |
| La limite de visiteurs simultanés s'exécute sans le filtre de fréquence au-dessus d'elle | avertissement | Un robot qui jette son cookie occupe une nouvelle place à chaque requête. |
| Les règles stockées sont désactivées alors que les bannissements temporaires sont actifs | avertissement | Les bannissements sont enregistrés mais rien n'agit dessus. |

Conservez donc le [pot de miel](honeypot.md#where-it-sits-in-the-order) et
les [sondes de scanners](scanner-probes.md#hits-that-do-not-ban) en
dessous de la règle IP, des règles stockées et des robots de confiance.

Les avertissements qui assouplissent le pare-feu (un composant ou une
étape de l'application pouvant autoriser placé au-dessus des règles
stockées ou de la règle IP, les règles stockées désactivées alors que les
bannissements temporaires sont actifs, toutes les étapes désactivées) le
signalent via `finding.problem.needs_confirmation()` : une page
d'administration à vous devrait redemander le mot de passe avant de les
enregistrer, comme le fait le panneau PHP.

## Modifier l'ordre à l'exécution {#changing-the-order-at-run-time}

`ArrangePipeline` enregistre un nouvel ordre et de nouveaux
interrupteurs : la vérification s'exécute d'abord, un ordre comportant une
erreur lève `PipelineRefused` (ses `findings` expliquent pourquoi) et rien
n'est enregistré ; sinon, seul ce qui diffère de la configuration est
écrit via [`UpdateSettings`](configuration.md#changing-a-setting), de
sorte que chaque serveur le lit dès la requête suivante :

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

`order` nomme chaque étape une seule fois et `disabled` chaque étape
désactivée à l'issue de l'opération ; toute étape qu'il omet est activée.

`layout.reset()` donne le layout sans rien d'enregistré, et
`layout.to_settings()` les valeurs à enregistrer et les clés à oublier
pour un layout à vous. Deux personnes enregistrant en même temps peuvent
chacune passer la vérification séparément ; posez votre propre verrou
autour de la modification si votre page d'administration autorise des
enregistrements simultanés.

## Composants construits à partir de données {#components-built-from-data}

Un composant est une étape construite à partir de données plutôt que de
code : un nom, son rôle, de 1 à 20 conditions, et s'il faut qu'une requête
remplisse toutes les conditions ou au moins une, puis l'autoriser, la
refuser ou lui soumettre un défi. `ComponentStage` l'exécute à sa propre
place dans le pipeline, sous le nom `component:<id>`. Une condition lit le
chemin (est égal à, commence par, correspond à un motif), la méthode, un
en-tête (est présent, est égal à, contient), l'agent utilisateur
(contient, est égal à) ou l'adresse (dans une plage IPv4 ou IPv6), et peut
être inversée.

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

`Component.from_dict()` vérifie tout et lève `InvalidComponent` (une
`ValueError` dont `field` indique ce qui ne va pas) pour des données qui
ne correspondent pas, comme une ligne modifiée à la main. Pour qu'un
composant prenne part à un layout, donnez-lui un
`PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)` ; un nouveau composant démarre désactivé.
Conservez-les dans un stockage à vous derrière le contrat
`ComponentRepository` (100 au maximum, `Component.MAX_COMPONENTS`).

### Comment un chemin est comparé {#how-a-path-is-matched}

- Le chemin d'une requête est lu de deux façons, toutes deux décodées une
  fois : tel qu'un routeur le fait correspondre (`Visitor.router_path` :
  le `/` final retiré, puis décodé, de sorte qu'un `//` initial, `.`, `..`
  et un `/` encodé restent présents), et résolu
  (`Visitor.normalized_path`), en les normalisant. Ainsi `/%61dmin` et
  `/admin/` deviennent `/admin` dans les deux cas, tandis que
  `/x/../admin`, `//admin` et `/admin%2F` représentent d'autres routes pour
  un routeur et `/admin` une fois résolus. Puisqu'une autorisation exige
  les deux lectures, cela penche du côté de la sécurité. « Commence par »
  ne compte jamais un segment vide comme étant situé sous le chemin, donc
  `/webhooks//x` n'est pas sous `/webhooks`.
- Un composant qui refuse ou soumet un défi correspond lorsque ses
  conditions sont remplies selon l'une ou l'autre lecture, si bien que
  `/x/../admin` reste bloqué par un refus sur `/admin` ; un composant qui
  autorise ne correspond que lorsqu'elles sont remplies selon les deux
  lectures, si bien que `/x/../webhooks` ou `/webhooks/../admin` ne peuvent
  pas emprunter une autorisation écrite pour `/webhooks`. Une condition de
  chemin inversée suit la même règle.
- Le chemin d'une condition s'écrit sous forme résolue (décodé, sans `//`,
  `.`, `..` ni `/` final).
- « Est égal à » compare le chemin entier ; « commence par » s'arrête à une
  limite de segment, donc `/webhooks` correspond à `/webhooks` et
  `/webhooks/github` mais pas à `/webhooksevil` ; dans un motif, `*`
  représente n'importe quelle suite de caractères, `/` compris.
- Une méthode `GET` correspond également à `HEAD`, à laquelle tout
  framework répond comme à un `GET`.

Il n'y a aucune expression régulière, si bien qu'une condition ne peut pas
être ralentie ; un motif comporte au plus 8 `*`. Une requête bloquée par
un composant reçoit le motif `custom_rule`, avec le nom du composant comme
détail. Les composants ne peuvent lire ni la chaîne de requête (*query
string*) ni le corps (un `Visitor` ne contient ni l'un ni l'autre). Pour
tout ce qu'une condition ne peut pas exprimer, écrivez une
[étape à vous](extending.md#your-own-stage).

## Tester une requête {#try-a-request}

`PipelineTrial` exécute une requête d'exemple à travers un layout et
indique quelle étape la trancherait et pourquoi. Seules les étapes
évaluées en mémoire s'exécutent (les règles IP, d'agent utilisateur et
d'en-têtes, le pot de miel, les sondes de scanners, les composants, et une
étape à vous qui le déclare) : les règles stockées, les robots de
confiance, la règle DNS inverse et les filtres sont ignorés, de sorte
qu'un essai ne compte rien, n'enregistre rien et n'effectue aucune
résolution.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Voir aussi {#see-also}

- [Comment ça fonctionne](how-it-works.md) : les étapes et leurs verdicts.
- [Extension](extending.md) : vos propres étapes, qui prennent part au
  layout et à la vérification.
- [Configuration](configuration.md#run-time-settings) : les paramètres que
  lit le layout.
