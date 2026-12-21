# Regelkomponenten

[Gesamte Dokumentation](README.md)

Im PHP-Paket legt die Seite „Regelkomponenten“ des Admin-Panels die
Reihenfolge der Inspektionsstufen fest, schaltet sie ein und aus und
erstellt neue Komponenten ohne Code. Die Python-Portierung hat kein Panel,
liefert aber jeden Baustein, auf dem diese Seite aufbaut. So können Sie
Ihren eigenen Administratoren dasselbe anbieten oder alles im Code
belassen. Diese Seite erklärt, woher die Reihenfolge stammt, welche
Reihenfolgenprüfung eine Reihenfolge bewertet, wie Sie die Reihenfolge zur
Laufzeit ändern, welche Komponenten sich aus Daten aufbauen lassen und wie
der Testlauf eine Anfrage gegen die Pipeline prüft. Zu den Stufen selbst
siehe [Funktionsweise](how-it-works.md).

## Woher die Reihenfolge stammt {#where-the-order-comes-from}

Die einfachste Pipeline ist die Liste, die Sie `InspectionPipeline`
übergeben: Die Stufen laufen in dieser Reihenfolge, und eine weggelassene
Stufe kostet nichts. Damit sich die Reihenfolge ohne Deployment ändern
lässt, beschreiben Sie die Pipeline stattdessen als `PipelineLayout`: die
von Ihnen konfigurierten Stufen, Shieldons eigene Stufen
(`BuiltinStages.CLASSES`) und Ihre Komponenten, zusammen mit dem, was in
drei Laufzeiteinstellungen darüber gespeichert wurde:

- `pipeline.order`: die Reihenfolge, wird erst gespeichert, sobald sie vom
  Standard abweicht.
- `pipeline.enabled` und `pipeline.disabled`: die Stufen, die entgegen
  ihrem Standardwert ein- oder ausgeschaltet wurden. Eine Stufe, die nie
  umgeschaltet wurde, folgt weiterhin der Konfiguration.

Sie werden mit der Konfiguration zusammengeführt, sobald Sie das Layout
anordnen:

- Wenn nichts gespeichert ist, laufen die konfigurierten Stufen in ihrer
  Reihenfolge. Shieldons eigene Stufen, die die Konfiguration nicht
  enthält, werden ebenfalls aufgelistet, ausgeschaltet, jeweils nach der
  eingebauten Stufe vor ihnen in der Standardreihenfolge; die Komponenten
  stehen ausgeschaltet vor dem ersten Filter.
- Eine gespeicherte Reihenfolge bleibt erhalten. Eine seither
  hinzugekommene Stufe (eine zur Konfiguration hinzugefügte Klasse, eine
  neue Komponente) wird nach der Stufe vor ihr in der Standardreihenfolge
  einsortiert; eine entfernte Stufe wird ausgelassen und in
  `layout.unknown` aufgeführt.
- Eine Stufe in `pipeline.disabled` ist aus, eine in `pipeline.enabled`
  ist an, und jede andere ist an, wenn die Konfiguration sie aufführt.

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

Nur eingeschaltete Stufen werden gebaut. Eine ausgeschaltete Stufe führt
ihren Konstruktor also nie aus, und fehlerhafte Optionen können keine
Anfrage beeinträchtigen. `layout.entries` listet jede Stufe auf, ob an oder
aus, mit ihrer Beschreibung (ein Name, was sie entscheidet, was sie pro
Anfrage kostet) – genau das, was eine eigene Admin-Seite anzeigen würde.
Geben Sie dem `PipelineEntry` einer eigenen Stufe die Quelle
`StageSource.APP`.

## Die Reihenfolgenprüfung {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` bewertet die eingeschalteten
Stufen in ihrer Reihenfolge und gibt seine Befunde zurück;
`finding.is_error()` gibt an, welche abgelehnt werden müssen. Geprüft
werden nur Stufen, die angeben, was sie tun
([`DescribedStage`](extending.md#describing-your-stage)).

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Einige Regeln gelten für jede Stufe anhand ihrer Selbstbeschreibung:

| Befund | Art | Begründung |
|---|---|---|
| Eine Stufe, die `allow` zurückgeben kann, läuft nach einem Filter | Fehler bei Shieldons eigenen Stufen, Warnung bei einer Komponente oder Anwendungsstufe | Der durchgelassene Besucher wird zuerst gezählt und unter Umständen herausgefordert. Bei einer Komponente kann das beabsichtigt sein (alle zählen, danach eine API an der Cookie-Prüfung vorbeilassen). |
| Eine Stufe, die ablehnt oder herausfordert (kein Filter und kann nicht `allow` zurückgeben), läuft nach einem Filter | Warnung | Die Anfrage wird zuerst gezählt, und der Filter kann sie stattdessen herausfordern oder sperren. |
| Ein DNS-Lookup, der nicht `allow` zurückgeben kann, läuft vor einer günstigeren Stufe, die ablehnt | Warnung | Eine Anfrage, die die günstige Stufe ohnehin ablehnen würde, kostet einen Lookup. |
| Alle Stufen sind ausgeschaltet | Warnung | Jede Anfrage wird durchgelassen. |

Weitere Prüfungen schützen anhand der ID das, was Administratoren von
Shieldons eigenen Stufen erwarten:

| Befund | Art | Begründung |
|---|---|---|
| Die gespeicherten Regeln (`rule_list`) laufen nach einer blockierenden Stufe (kein Filter), außer der IP-Regel und einer Stufe, die `allow` zurückgeben kann (nächste Zeile) | Fehler | Eine mit `AllowIp` zugelassene Adresse kann trotzdem blockiert werden. |
| Eine Stufe, die `allow` zurückgeben kann, außer der IP-Regel, läuft vor den gespeicherten Regeln | Fehler bei den vertrauenswürdigen Crawlern, Warnung bei einer Komponente oder Anwendungsstufe | Wer dadurch durchgelassen wird, umgeht manuelle und temporäre Sperren. |
| Die IP-Regel (`ip`) läuft nach einer blockierenden Stufe, außer den gespeicherten Regeln | Fehler | Ihre Zulassungsliste gewinnt nicht mehr. |
| Die gespeicherten Regeln laufen vor der IP-Regel | Warnung | Eine Sperre sticht die IP-Zulassungsliste aus. |
| Eine Komponente oder Anwendungsstufe, die `allow` zurückgeben kann, läuft vor der IP-Regel | Warnung | Wer dadurch durchgelassen wird, umgeht die IP-Ablehnungsliste. |
| Eine blockierende Stufe (kein Filter), die nicht `allow` zurückgeben kann, außer der IP-Regel, den gespeicherten Regeln und einer Stufe, die Sperren anfordert, läuft vor den vertrauenswürdigen Crawlern | Warnung | Eine echte Suchmaschine, auf die sie zutrifft, wird blockiert, bevor sie verifiziert werden kann. |
| Eine Stufe, die Sperren anfordert (Honeypot, Scanner-Probes), läuft vor einer Stufe, die `allow` zurückgeben kann, außer der IP-Regel und den gespeicherten Regeln | Warnung | Wer von jener Stufe durchgelassen würde, etwa ein vertrauenswürdiger Crawler, wird stattdessen gesperrt. |
| Das Besucherlimit läuft ohne den Frequenzfilter davor | Warnung | Ein Bot, der seinen Cookie verwirft, belegt bei jeder Anfrage einen neuen Platz. |
| Die gespeicherten Regeln sind aus, während temporäre Sperren aktiv sind | Warnung | Sperren werden gespeichert, aber nichts reagiert auf sie. |

Belassen Sie daher den [Honeypot](honeypot.md#where-it-sits-in-the-order)
und die [Scanner-Probes](scanner-probes.md#hits-that-do-not-ban) unterhalb
der IP-Regel, der gespeicherten Regeln und der vertrauenswürdigen Crawler.

Die Warnungen, die die Firewall lockern (eine Komponente oder
Anwendungsstufe mit `allow` vor den gespeicherten Regeln oder der
IP-Regel, die gespeicherten Regeln aus bei aktiven temporären Sperren,
alle Stufen aus), weisen über `finding.problem.needs_confirmation()` darauf
hin: Eine eigene Admin-Seite sollte vor dem Speichern erneut nach dem
Passwort fragen, so wie es das PHP-Panel tut.

## Die Reihenfolge zur Laufzeit ändern {#changing-the-order-at-run-time}

`ArrangePipeline` speichert eine neue Reihenfolge und neue Schalter: Zuerst
läuft die Prüfung; eine Reihenfolge mit einem Fehler löst
`PipelineRefused` aus (dessen `findings` den Grund nennen), und nichts wird
gespeichert. Andernfalls wird nur das, was von der Konfiguration abweicht,
über [`UpdateSettings`](configuration.md#changing-a-setting) geschrieben,
sodass jeder Server es ab der nächsten Anfrage liest:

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

`order` nennt jede Stufe genau einmal und `disabled` jede Stufe, die danach
aus ist; jede Stufe, die dort fehlt, wird eingeschaltet.

`layout.reset()` liefert das Layout ohne gespeicherte Werte, und
`layout.to_settings()` die zu speichernden Werte sowie die zu verwerfenden
Schlüssel für ein eigenes Layout. Zwei Personen, die gleichzeitig
speichern, können die Prüfung jeweils allein bestehen; halten Sie einen
eigenen Lock um die Änderung, falls Ihre Admin-Seite das zulässt.

## Aus Daten aufgebaute Komponenten {#components-built-from-data}

Eine Komponente ist eine Stufe, die aus Daten statt aus Code aufgebaut
wird: ein Name, der Verwendungszweck, ein bis 20 Bedingungen, ob eine
Anfrage alle oder mindestens eine erfüllen muss, und anschließend `allow`,
`deny` oder `challenge`. `ComponentStage` führt sie an ihrer eigenen
Position in der Pipeline als `component:<id>` aus. Eine Bedingung prüft den
Pfad (ist gleich, beginnt mit, passt auf ein Muster), die Methode, einen
Header (ist gesetzt, ist gleich, enthält), den User-Agent (enthält, ist
gleich) oder die Adresse (in einem IPv4- oder IPv6-Bereich) und kann
negiert werden.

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

`Component.from_dict()` prüft alles und löst bei unpassenden Daten, etwa
einem von Hand bearbeiteten Datensatz, `InvalidComponent` aus (ein
`ValueError`, dessen `field` das fehlerhafte Feld benennt). Damit eine
Komponente an einem Layout teilnimmt, geben Sie ihr einen
`PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`; eine neue Komponente startet ausgeschaltet.
Bewahren Sie die Komponenten in einem eigenen Store hinter dem Vertrag
`ComponentRepository` auf (höchstens 100, `Component.MAX_COMPONENTS`).

### Wie ein Pfad abgeglichen wird {#how-a-path-is-matched}

- Der Pfad einer Anfrage wird auf zwei Arten gelesen, jeweils einmal
  dekodiert: so wie ein Router ihn abgleicht (`Visitor.router_path`:
  abschließendes `/` entfernt, dann dekodiert, sodass führende `//`, `.`,
  `..` und ein kodiertes `/` erhalten bleiben) und aufgelöst
  (`Visitor.normalized_path`), also bereinigt. Dadurch werden `/%61dmin`
  und `/admin/` auf beide Arten zu `/admin`, während `/x/../admin`,
  `//admin` und `/admin%2F` für einen Router andere Routen sind und
  aufgelöst `/admin` ergeben. Da ein `allow` beide Lesarten verlangt, liegt
  man damit auf der sicheren Seite. „Beginnt mit“ zählt ein leeres Segment
  niemals als unterhalb des Pfades liegend, sodass `/webhooks//x` nicht
  unter `/webhooks` fällt.
- Eine Komponente, die ablehnt oder herausfordert, greift, wenn ihre
  Bedingungen auf mindestens eine der beiden Lesarten zutreffen, sodass
  `/x/../admin` durch ein `deny` auf `/admin` weiterhin blockiert wird;
  eine Komponente, die durchlässt, greift nur, wenn die Bedingungen auf
  beide Lesarten zutreffen, sodass `/x/../webhooks` oder
  `/webhooks/../admin` sich kein für `/webhooks` gedachtes `allow`
  erschleichen können. Eine negierte Pfadbedingung folgt derselben Regel.
- Der Pfad einer Bedingung wird aufgelöst geschrieben (dekodiert, ohne
  `//`, `.`, `..` oder abschließendes `/`).
- „Ist gleich“ vergleicht den gesamten Pfad; „beginnt mit“ endet an einer
  Segmentgrenze, sodass `/webhooks` auf `/webhooks` und `/webhooks/github`
  zutrifft, nicht aber auf `/webhooksevil`; ein `*` im Muster steht für
  eine beliebige Zeichenfolge, `/` eingeschlossen.
- Eine Methode `GET` passt auch auf `HEAD`, das jedes Framework wie ein
  `GET` beantwortet.

Es gibt keine regulären Ausdrücke, sodass eine Bedingung nicht künstlich
verlangsamt werden kann; ein Muster enthält höchstens 8 `*`. Eine von einer
Komponente blockierte Anfrage erhält den Grund `custom_rule` und den Namen
der Komponente als Detail. Komponenten können weder den Query-String noch
den Body lesen (ein `Visitor` enthält keines von beiden). Für alles, was
eine Bedingung nicht ausdrücken kann, schreiben Sie eine
[eigene Stufe](extending.md#your-own-stage).

## Anfrage testen {#try-a-request}

`PipelineTrial` führt eine Beispielanfrage durch ein Layout und zeigt an,
welche Stufe sie entscheiden würde und warum. Dabei laufen nur die im
Arbeitsspeicher geprüften Stufen (die IP-, User-Agent- und Header-Regeln,
der Honeypot, die Scanner-Probes, die Komponenten und eine eigene Stufe,
die dies angibt): Die gespeicherten Regeln, die vertrauenswürdigen
Crawler, die Reverse-DNS-Regel und die Filter werden übersprungen, sodass
ein Testlauf nichts zählt, speichert oder abfragt.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Siehe auch {#see-also}

- [Funktionsweise](how-it-works.md): die Stufen und ihre Entscheidungen.
- [Erweiterung](extending.md): eigene Stufen, die am Layout und an der
  Prüfung teilnehmen.
- [Konfiguration](configuration.md#run-time-settings): die Einstellungen,
  die das Layout liest.
