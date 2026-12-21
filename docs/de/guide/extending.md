# Erweitern

[Gesamte Dokumentation](README.md)

Shieldon ist darauf ausgelegt, an einigen klar definierten Stellen
erweitert zu werden. Diese Seite beschreibt, wie Sie eine eigene
Prüfstufe schreiben und beschreiben, aus einer Stufe heraus eine Sperre
anfordern, einen CAPTCHA-Treiber ergänzen, Laufzeiteinstellungen
hinzufügen und die Stores austauschen.

## Ihre eigene Prüfstufe {#your-own-stage}

Eine Stufe ist ein beliebiges Objekt mit `inspect(visitor)`, das ein
`Verdict` oder `None` zurückgibt (der Vertrag
`shieldon.inspection.stage.Stage`). Fügen Sie sie an der passenden Stelle
in die Pipeline ein. Geben Sie ihr zusätzlich eine Methode
`reset(visitor)` (`Resettable`), falls sie pro Besucher zählt, damit ein
gelöstes CAPTCHA ihren Zähler zurücksetzt. Geben Sie ihren Entscheidungen
`Reason.CUSTOM_RULE` mit und nennen Sie die ausgelöste Regel im Detail:
Die Protokolle zeigen beides an, während die eingebauten Gründe den
eingebauten Stufen vorbehalten bleiben.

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

Geben Sie `None` zurück, damit die nächste Stufe entscheidet. Wenn keine
Stufe eine Entscheidung trifft, lautet die Entscheidung der Pipeline
`Verdict.undecided_allow()`, deren Aktion `Action.ALLOW` ist: Prüfen Sie
eine Entscheidung daher mit `is_allowed()` oder anhand ihrer `action`, niemals
durch einen Vergleich mit `Verdict.allow()`.

Eine Stufe läuft bei jeder Anfrage im Thread der Anfrage: Halten Sie sie
schlank und legen Sie alles Langsame (eine Datenbank, DNS) hinter einen
Cache. Sie darf für eine Anfrage, die sie nicht einordnen kann, keine
Exception werfen; eine Stufe, die eine Exception wirft, lässt die Anfrage
fehlschlagen, da die Firewall nach dem Fail-Closed-Prinzip arbeitet.

### Ihre Stufe beschreiben {#describing-your-stage}

Um der Stufe einen Namen, eine Beschreibung, ihre Optionen und ihre
möglichen Entscheidungen zu geben, leiten Sie stattdessen von
`DescribedStage` ab: Ihre Klassenmethode `describe()` wird gelesen, ohne
die Stufe zu instanziieren, sodass eine ausgeschaltete Stufe keinerlei
Kosten verursacht. Die ID ist der Bezeichner, den eine gespeicherte
Reihenfolge verwendet (ein Kleinbuchstabe, gefolgt von Kleinbuchstaben,
Ziffern, `_`, `.` und `-`, höchstens 64 Zeichen), behalten Sie sie nach
der Veröffentlichung also unverändert bei; die
[Reihenfolgeprüfung](rule-components.md#the-order-check) bewertet die
Stufe anhand ihrer Art, ihrer Entscheidungen und ihrer Kosten.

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

`settings` nennt die Schlüsselpräfixe der Laufzeiteinstellungen, die als
Optionen zu dieser Stufe gehören ([Ihre eigenen
Einstellungen](#your-own-settings)), damit eine eigene Admin-Seite sie
neben der Stufe anzeigen kann. `StageCost.MEMORY` teilt `PipelineTrial`
mit, dass es die Stufe auf einer Beispielanfrage ausführen darf; geben
Sie dies nur an, wenn die Stufe ausschließlich die Anfrage liest und
nichts speichert.

### Eine Sperre anfordern {#asking-for-a-ban}

Eine Stufe kann die Firewall bitten, den Besucher zu sperren, genau wie
es der Honeypot und die Scanner-Probes tun: Geben Sie
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (oder
`BanRequest.for_good()`) zurück und beschreiben Sie die Stufe mit
`bans=True`, damit die Reihenfolgeprüfung warnt, wenn sie oberhalb einer
Stufe läuft, die Besucher durchlässt.
`BanRequest.for_seconds(3600).waiting_for(3, 600)` wartet auf die dritte
derartige Anfrage von derselben Adresse innerhalb von 600 Sekunden,
gezählt in dem Zähler-Store, den Sie `RequestedBans` übergeben. Eine
interne Adresse wird niemals gesperrt, und eine manuelle Sperre wird
niemals ersetzt. Die Sperre löst eine [Benachrichtigung](alerts.md) als
`stage_ban` aus; eine dauerhafte Sperre wird an die
[Edge-Firewalls](edge-firewalls.md) übertragen.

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

## Ihr eigenes CAPTCHA {#your-own-captcha}

Ein Treiber ist ein beliebiges Objekt mit `form(visitor, options)`, das
das HTML der Felder für das Challenge-Formular zurückgibt, und
`verify(visitor, input)`, das angibt, ob die gesendeten Felder die
Aufgabe lösen (der Vertrag `CaptchaInterface`). Leiten Sie von
`HasStyles` ab (eine Methode, `styles()`), wenn sein Formular ein
Stylesheet benötigt; die Middleware fügt es in den `<head>` der
Challenge-Seite ein. Übergeben Sie ihn `Guard` wie jeden anderen Treiber:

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

Ein echter Treiber bindet seine Antwort an den Besucher und verbraucht
sie genau einmal, wie es die selbst gehosteten Treiber mit ihren
signierten Token und dem Zähler-Store tun; maskieren Sie alles, was er
in das Formular schreibt.

## Ihre eigenen Einstellungen {#your-own-settings}

Fügen Sie dem Schema Einstellungen hinzu, damit Ihre eigenen Optionen zur
Laufzeit bearbeitet werden können – geprüft wie die von Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Übergeben Sie das Schema an `Settings.resolve()` und `UpdateSettings`;
siehe [Laufzeiteinstellungen](configuration.md#run-time-settings).

## Weitere Stores {#other-stores}

Jeder Store ist ein Vertrag (ein `typing.Protocol` in
`shieldon.contracts`), sodass ein eigener Store keine Basisklasse
benötigt:

| Vertrag | Von Shieldon | Was er speichert |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Sperren und Freigaben. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Blockierte Anfragen. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Laufzeiteinstellungen. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Die Läufe der Edge-Synchronisierung. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Zähler und Pools. |
| `Cache` | keiner: schreiben Sie einen über Ihrem Cache, siehe [Speicher](storage.md#a-cache-of-your-own) | Was `CacheCounterStore` und `CachedResolver` speichern. |
| `ComponentRepository` | keiner | [Komponenten](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | DNS-Abfragen. |
| `EventDispatcherInterface` | `EventDispatcher` | Ereignisse: ein beliebiges Objekt mit `dispatch(event)`. |

Die Testsuite führt dieselben Vertragstests für jeden mitgelieferten
Store von Shieldon aus; führen Sie sie aus dem Repository des Pakets auch
für Ihren Store aus.

## Siehe auch {#see-also}

- [Funktionsweise](how-it-works.md): die Pipeline, in die sich Ihre Stufe
  einreiht.
- [Regelkomponenten](rule-components.md): die Reihenfolgeprüfung und der
  Probelauf.
- [PORTING.md](../../../PORTING.md): wie die Portierung dem PHP-Quellcode
  folgt.
