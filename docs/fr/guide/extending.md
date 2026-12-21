# Extension

[Toute la documentation](README.md)

Shieldon est conçu pour être étendu à quelques points bien définis. Cette
page explique comment écrire votre propre étape et la décrire, demander un
bannissement depuis une étape, ajouter un pilote CAPTCHA, ajouter des
paramètres d'exécution et remplacer les stockages.

## Votre propre étape {#your-own-stage}

Une étape est n'importe quel objet doté de `inspect(visitor)`, qui renvoie un
`Verdict` ou `None` (le contrat `shieldon.inspection.stage.Stage`). Placez-la
dans le pipeline à l'endroit qui lui convient. Donnez-lui aussi une méthode
`reset(visitor)` (`Resettable`) si elle compte par visiteur, afin qu'un
CAPTCHA résolu remette son compteur à zéro. Attribuez à ses verdicts
`Reason.CUSTOM_RULE` et indiquez dans le détail quelle règle a correspondu :
les journaux affichent les deux, et les motifs intégrés restent réservés aux
étapes intégrées.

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

Renvoyez `None` pour laisser l'étape suivante décider. Lorsqu'aucune étape ne
tranche, le verdict du pipeline est `Verdict.undecided_allow()`, dont l'action
est `Action.ALLOW` : testez un verdict avec `is_allowed()` ou son `action`,
jamais en le comparant à `Verdict.allow()`.

Une étape s'exécute à chaque requête, dans le thread de la requête : gardez-la
légère, et placez tout ce qui est lent (une base de données, le DNS) derrière
un cache. Elle ne doit pas lever d'exception pour une requête qu'elle ne sait
pas classer ; une étape qui lève une exception fait échouer la requête,
puisque le pare-feu échoue en mode fermé.

### Décrire votre étape {#describing-your-stage}

Pour lui donner un nom, une description, ses options et ce qu'elle décide,
héritez plutôt de `DescribedStage` : sa méthode de classe `describe()` est lue
sans construire l'étape, de sorte qu'une étape désactivée ne coûte rien.
L'identifiant est ce que nomme un ordre enregistré (une lettre minuscule,
suivie de lettres minuscules, chiffres, `_`, `.` et `-`, 64 caractères au
plus) ; conservez-le donc une fois publié. La
[vérification de l'ordre](rule-components.md#the-order-check) juge l'étape
d'après son type, ses verdicts et son coût.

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

`settings` liste les préfixes de clés des paramètres d'exécution qui
constituent ses options ([vos propres paramètres](#your-own-settings)), pour
qu'une page d'administration de votre cru les affiche à côté de l'étape.
`StageCost.MEMORY` indique à `PipelineTrial` qu'il peut exécuter l'étape sur
une requête d'exemple ; ne le déclarez que lorsque l'étape lit uniquement la
requête et ne conserve rien.

### Demander un bannissement {#asking-for-a-ban}

Une étape peut demander au pare-feu de bannir le visiteur, comme le font le
pot de miel et les sondes de scanners : renvoyez
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (ou
`BanRequest.for_good()`), et décrivez-la avec `bans=True` afin que la
vérification de l'ordre avertisse lorsqu'elle s'exécute au-dessus d'une étape
qui laisse passer les visiteurs.
`BanRequest.for_seconds(3600).waiting_for(3, 600)` attend la troisième requête
de ce type provenant de l'adresse en 600 secondes, comptée dans le stockage de
compteurs que vous donnez à `RequestedBans`. Une adresse interne n'est jamais
bannie, et un bannissement manuel n'est jamais remplacé. Le bannissement fait
l'objet d'une [alerte](alerts.md) en tant que `stage_ban` ; un bannissement
définitif est poussé vers les [pare-feux en périphérie](edge-firewalls.md).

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

## Votre propre CAPTCHA {#your-own-captcha}

Un pilote est n'importe quel objet doté de `form(visitor, options)`, qui
renvoie le HTML des champs à placer dans le formulaire de défi, et de
`verify(visitor, input)`, qui indique si les champs envoyés le résolvent (le
contrat `CaptchaInterface`). Héritez de `HasStyles` (une seule méthode,
`styles()`) lorsque son formulaire a besoin d'une feuille de style ; le
middleware la place dans le `<head>` de la page de défi. Donnez-le à `Guard`
comme n'importe quel autre pilote :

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

Un vrai pilote lie sa réponse au visiteur et ne l'accepte qu'une fois, comme
le font les pilotes auto-hébergés avec leurs jetons signés et le stockage de
compteurs ; échappez tout ce qu'il place dans le formulaire.

## Vos propres paramètres {#your-own-settings}

Ajoutez des paramètres au schéma pour rendre vos propres options modifiables
à l'exécution, vérifiées comme celles de Shieldon :

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Donnez le schéma à `Settings.resolve()` et à `UpdateSettings` ; consultez
[Paramètres d'exécution](configuration.md#run-time-settings).

## Autres stockages {#other-stores}

Chaque stockage est un contrat (un `typing.Protocol` dans
`shieldon.contracts`), si bien qu'un stockage de votre cru n'a besoin d'aucune
classe de base :

| Contrat | Implémentations de Shieldon | Ce qu'il conserve |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Bannissements et autorisations. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Requêtes bloquées. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Paramètres d'exécution. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Les exécutions de la synchronisation en périphérie. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Compteurs et bassins. |
| `Cache` | aucune : écrivez-en une au-dessus de votre cache, consultez [Stockage](storage.md#a-cache-of-your-own) | Ce que conservent `CacheCounterStore` et `CachedResolver`. |
| `ComponentRepository` | aucune | [Composants](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | Résolutions DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | Événements : n'importe quel objet doté de `dispatch(event)`. |

La suite de tests exécute les mêmes tests de contrat sur chaque stockage
fourni par Shieldon ; exécutez-les aussi sur le vôtre, depuis le dépôt du
paquet.

## Voir aussi {#see-also}

- [Fonctionnement](how-it-works.md) : le pipeline que rejoint votre étape.
- [Composants de règles](rule-components.md) : la vérification de l'ordre et
  la simulation.
- [PORTING.md](../../../PORTING.md) : comment le portage suit le code source
  PHP.
