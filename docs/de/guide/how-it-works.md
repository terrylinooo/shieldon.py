# Funktionsweise

[Gesamte Dokumentation](README.md)

Diese Seite erklärt, was Shieldon mit einer Anfrage macht: die
verwendeten Begriffe, die Schutzebenen, die Inspektions-Pipeline, die
jede Anfrage durchläuft, die möglichen Entscheidungen, die Regeln und
Filter, die zu diesen Entscheidungen führen, sowie die daraus folgenden
Sperren. Die hier verlinkten Seiten behandeln jeden Baustein im Detail.

## Begriffe {#terms}

| Begriff | Bedeutung |
|---|---|
| Stufe | Ein Schritt der Inspektions-Pipeline: eine Regel oder ein Filter. |
| Regel | Eine Stufe, die anhand der Eigenschaften der Anfrage entscheidet (Adresse, User-Agent, Header, Pfad). |
| Filter | Eine Stufe, die anhand des Client-Verhaltens über die Zeit entscheidet (Zähler). |
| Komponente | Eine Stufe, die aus Daten statt aus Code aufgebaut ist (Bedingungen und eine Aktion); siehe [Regelkomponenten](rule-components.md). |
| Entscheidung | Was eine Stufe entscheidet: allow, deny, challenge oder queue. |
| Blockiert | Eine Anfrage, die eine andere Entscheidung als allow erhalten hat. |
| Vertrauenswürdiger Crawler | Ein Suchmaschinen-Crawler (Google, Bing und andere), der per DNS verifiziert wurde. |
| Temporäre Sperre | Eine Sperre, die beginnt, wenn eine Stufe (meist ein Filter) einen Besucher herausfordert; sie endet nach einer gewissen Zeit oder sobald der Besucher das CAPTCHA löst. |
| Dauerhafte Sperre | Eine Sperre, die nie von selbst abläuft und durch kein CAPTCHA aufgehoben werden kann: eine eskalierte Sperre, eine manuelle Sperre ohne Ablaufzeit oder eine von einer Stufe angeforderte Sperre ohne Ablaufzeit. Diese sowie manuelle Sperren mit Ablaufzeit lassen sich an die [Edge-Firewalls](edge-firewalls.md) übertragen. |
| Manuelle Sperre | Eine Sperre, die Ihr Code mit `BanIp` anlegt, mit oder ohne Ablaufzeit. Ein CAPTCHA kann sie nicht aufheben. |
| Von einer Stufe angeforderte Sperre | Eine Sperre, die eine Stufe beim Ablehnen anfordert, etwa beim Honeypot: standardmäßig für einen Tag oder ohne Ablaufzeit. |

## Schutzebenen {#layers}

![Die Schutzebenen von Shieldon: Anfragen passieren zunächst die Edge-Sperrliste (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), die gesperrte Clients verwirft, danach eine optionale Server-Ebene mit fail2ban und schließlich die ASGI- oder WSGI-Middleware sowie die Inspektions-Pipeline Ihrer Python-Anwendung mit den Ergebnissen allow, deny 403, challenge CAPTCHA oder queue 503; ablaufende Sperren bleiben in der Anwendung, während dauerhafte Sperren (durch Eskalation, standardmäßig deaktiviert) und manuelle Sperren an das Edge übertragen und für fail2ban in ein Protokoll geschrieben werden können.](../../images/layers.svg)

Shieldon verteidigt in mehreren Ebenen. Von außen nach innen trifft eine
Anfrage auf:

- **Edge.** Cloudflare, AWS WAF, Google Cloud Armor oder Azure WAF vor
  dem Server. Dauerhafte Sperren lassen sich dorthin übertragen, sodass
  ein gesperrter Client verworfen wird, bevor er den Server irgendetwas
  kostet. Hinter einem Edge liest Shieldon die echte Adresse des Clients
  aus dem Header des Edge-Anbieters. Siehe [Edge-Firewalls](edge-firewalls.md).
- **Server** (optional). fail2ban zwischen Edge und Anwendung. Shieldon
  verändert niemals die Firewall des Servers selbst, aber ein paar eigene
  Zeilen können jede dauerhafte Sperre in ein Protokoll schreiben, das
  fail2ban einliest, sodass die Server-Firewall den Client verwirft,
  bevor Python überhaupt läuft. Dies eignet sich für einen einzelnen
  Server, den Besucher direkt erreichen; hinter einem Edge sieht der
  Server nur die Adresse des Edge-Dienstes. Siehe [fail2ban](fail2ban.md).
- **Anwendung.** Die Middleware läuft vor Ihrem Code. Ihre Regeln
  entscheiden anhand der Merkmale einer Anfrage, ihre Filter anhand des
  Client-Verhaltens; ein verdächtiger Client erhält ein CAPTCHA und eine
  temporäre Sperre, und wer weitermacht, kann dauerhaft gesperrt werden.

## Die Inspektions-Pipeline {#the-inspection-pipeline}

![Wie eine Anfrage die Inspektions-Pipeline durchläuft: Die Stufen laufen der Reihe nach, zuerst die IP-Regel und die gespeicherten Regeln, dann die vertrauenswürdigen Crawler, der Honeypot, die Scanner-Probes und die übrigen Regeln, danach die Filter; die erste Stufe, die eine Entscheidung zurückgibt, bestimmt das Ergebnis; allow lässt die Anfrage zur Anwendung durch, deny antwortet mit 403, challenge zeigt ein CAPTCHA und startet eine temporäre Sperre, queue antwortet mit 503; eine Anfrage, über die keine Stufe entscheidet, wird durchgelassen.](../../images/pipeline.svg)

Jede Anfrage wird zu einem `Visitor` (IP, User-Agent, Header, Session,
Methode, Pfad), den `VisitorFactory` aus dem WSGI-Environ oder dem
ASGI-Scope erzeugt. Die `Firewall` führt ihn durch die
`InspectionPipeline`: die Stufen, die Sie auflisten, in dieser
Reihenfolge. Die erste Stufe, die eine Entscheidung liefert, gibt den
Ausschlag; ein Besucher, der alle Stufen passiert, wird durchgelassen.

Die Reihenfolge, in der die eigenen Stufen von Shieldon sinnvoll sind
(`BuiltinStages.CLASSES`), und die Standardreihenfolge des PHP-Pakets:

| Stufe | In den Standardwerten des PHP-Pakets aktiv | Entscheidungsgrundlage |
|---|---|---|
| `IpRule` | Ja | Die IP-Zulassungs- und Ablehnungslisten. |
| `RuleListRule` | Ja | Die in der Datenbank gespeicherten Freigaben und Sperren. |
| `TrustedBotRule` | Ja | Vertrauenswürdige Crawler: Suchmaschinen, per DNS verifiziert. |
| `HoneypotRule` | Ja (tut nichts, bis die Fallen-Datei existiert) | Eine Anfrage an eine [Köder-URL](honeypot.md). |
| `ProbeRule` | Ja | Ein Pfad, den [Schwachstellen-Scanner](scanner-probes.md) testen. |
| `UserAgentRule` | Ja | Der User-Agent. |
| `HeaderRule` | Ja (Listen sind anfangs leer) | Die Header der Anfrage. |
| `RdnsRule` | Nein | Der Reverse-DNS-Name des Clients. |
| `FrequencyFilter` | Ja | Wie viele Anfragen der Client gesendet hat. |
| `CookieFilter` | Nein | Ob der Client das Skript des [JavaScript-Cookies](javascript-cookie.md) ausgeführt hat. |
| `RefererFilter` | Nein | Anfragen ohne `Referer`. |
| `MultiSessionFilter` | Nein | Sessions pro Client. |
| `SessionLimitFilter` | Nein | Gleichzeitig aktive Besucher. |

In Python enthält die Pipeline genau die Stufen, die Sie auflisten.
Belassen Sie die Regeln vor den Filtern: Eine erlaubte IP oder ein
vertrauenswürdiger Crawler überspringt jede Stufe nach seiner Regel.
`OrderJudge` prüft eine Reihenfolge und benennt die gefundenen Fehler;
siehe [Regelkomponenten](rule-components.md#the-order-check). Eine
Anfrage, über die keine Stufe entscheidet, erhält
`Verdict.undecided_allow()`, also ein Durchlassen: Prüfen Sie eine
Entscheidung mit `verdict.is_allowed()`, niemals durch einen Vergleich
mit `Verdict.allow()`.

## Entscheidungen {#verdicts}

| Entscheidung | Was der Besucher von der Middleware erhält |
|---|---|
| allow | Ihre Anwendung. |
| deny | Eine 403-Seite. |
| challenge | Eine 403-Seite mit einem [CAPTCHA](captcha.md). Das Lösen hebt die temporäre Sperre des Besuchers auf, setzt seine Zähler zurück und leitet ihn zur ursprünglich angeforderten Seite weiter. |
| queue | Eine 503-Seite mit dem Hinweis, dass die Website ausgelastet ist (das Besucherlimit). |

`Retry-After` wird bewusst auch bei den 403-Seiten mitgesendet, wenn
die Blockierung ein Ende hat: Eine temporäre Sperre läuft ab, und Clients werten
genau diesen Header bereits als „später wiederkommen“ aus. Bei einem
Besucher, der gerade einen Filter ausgelöst hat, entspricht der Wert der
Dauer der temporären Sperre, nicht dem Zeitfenster des Filters.

Interne Grundcodes (wie `minutely_limit`) werden niemals angezeigt, es
sei denn, Sie übergeben `DefaultPages(show_reason=True)`: hilfreich für
den Support, verrät einem Scraper jedoch, welches Limit er erreicht hat.
Siehe [Konfiguration](configuration.md#the-pages-visitors-see).

## Regeln {#rules}

**Regeln** entscheiden anhand der Eigenschaften der Anfrage:

- `IpRule`: IPv4- und IPv6-Adressen sowie CIDR-Bereiche. Die
  Zulassungsliste gewinnt; `deny_all=True` lehnt jeden ab, der nicht
  zugelassen ist.
- `RuleListRule`: die in der Datenbank gespeicherten Freigaben und
  Sperren (manuelle Freigaben und Sperren, temporäre Sperren, von Stufen
  angeforderte Sperren). Übergeben Sie ihr eine `Escalation`, um
  temporäre Sperren in dauerhafte umzuwandeln (siehe unten).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook und Twitter
  sowie beliebige weitere von Ihnen ergänzte Crawler, verifiziert per
  Rückwärts- und Vorwärts-DNS. Ein vertrauenswürdiger Crawler wird
  durchgelassen; Nachahmer, die deren User-Agent verwenden, werden
  abgelehnt. Jedes Ergebnis wird pro Adresse gespeichert, und neue
  Adressen werden innerhalb eines Lookup-Budgets pro Client und insgesamt
  geprüft, sodass eine Flut gefälschter Crawler nicht sämtliche Worker in
  DNS-Abfragen blockieren kann.
- `HoneypotRule`: sperrt einen Client, der eine Köder-URL aufruft; siehe
  [Honeypot](honeypot.md).
- `ProbeRule`: lehnt die Pfade ab, die Schwachstellen-Scanner testen, wie
  `/.env` oder `/wp-login.php`, und sperrt einen Client, der es weiter
  versucht; siehe [Scanner-Probes](scanner-probes.md).
- `UserAgentRule`: abzulehnende Teilzeichenketten von User-Agents sowie
  optional ein leerer User-Agent.
- `HeaderRule`: abzulehnende Header-Werte sowie Header, die jeder Browser
  sendet und die eine Anfrage enthalten muss.
- `RdnsRule`: lehnt Hostnamen unter den von Ihnen angegebenen Domains ab
  sowie optional Clients ohne Hostnamen oder mit einem Hostnamen, der
  nicht zurückauflöst. Diese Regel führt bei jeder Anfrage einen
  DNS-Lookup durch (pro Adresse gecacht, wenn Sie ihr einen
  `CachedResolver` übergeben) und hat kein Lookup-Budget; setzen Sie sie
  daher nur hinter etwas ein, das dies begrenzt, etwa einem CDN oder
  einem Proxy-Rate-Limit.

[Konfiguration](configuration.md#the-stages) listet die Optionen jeder
Regel auf.

## Filter {#filters}

**Filter** zählen, was jeder Client tut, und fordern einen Client heraus,
der einen Grenzwert überschreitet:

- `FrequencyFilter`: Anfragen pro Sekunde, Minute, Stunde und Tag
  (`None`, der Standardwert, deaktiviert ein einzelnes Limit).
- `CookieFilter`: ein per JavaScript gesetzter Cookie; siehe
  [Das JavaScript-Cookie](javascript-cookie.md).
- `RefererFilter`: Anfragen ohne `Referer`.
- `MultiSessionFilter`: unterschiedliche Sessions pro Client. Übergeben
  Sie der Middleware eine `session_id`-Funktion; siehe
  [Middleware und Frameworks](middleware.md#sessions).
- `SessionLimitFilter`: gleichzeitig aktive Besucher. Statt einer
  Herausforderung wird ein Besucher oberhalb des Limits in die
  Warteschlange gestellt (503). Besucher werden anhand der Session
  gezählt, sodass ein Bot, der sein Session-Cookie verwirft, bei jeder
  Anfrage einen neuen Platz belegt: Belassen Sie den Frequenzfilter
  davor.

Ein Client ist eine IPv4-Adresse oder ein IPv6-Netz (standardmäßig ein
`/64`, `ipv6_prefix`). Die Zähler werden im Zähler-Store gehalten, den
sich alle Worker teilen müssen: `SqlCounterStore` oder
`CacheCounterStore` über einem eigenen Cache. Siehe
[Speicher](storage.md#counter-stores).

## Sperren {#bans}

- **Temporäre Sperren.** Übergeben Sie der `Firewall` ein
  `TemporaryBans`, und ein Besucher, den eine Stufe (meist ein Filter)
  herausfordert, wird für dessen `seconds` (eine Stunde) gesperrt und
  sieht bei jeder Anfrage das CAPTCHA, bis er es löst oder die Sperre
  abläuft. Ohne dies gilt die Herausforderung nur so lange wie das
  ausgelöste Zeitfenster.
- **Eskalation** (deaktiviert, solange Sie `RuleListRule` keine
  `Escalation` übergeben). Ein gesperrter Besucher, der weiterhin in
  schneller Folge Anfragen sendet, wird dauerhaft gesperrt: `attempts`
  (10) Anfragen, jeweils höchstens `within` (5) Sekunden nach der
  vorherigen; eine Pause von mehr als `reset_after` (1.800) Sekunden
  setzt den Zähler zurück. Dies kostet einen Datenbank-Schreibvorgang pro
  Anfrage eines gesperrten Besuchers. Setzen Sie dies mit Bedacht ein:
  Eine dauerhafte Sperre läuft nie ab, und auch Menschen lösen sie aus
  (jemand, der die Herausforderungsseite neu lädt, eine
  Single-Page-App, die pro Ansicht mehrere Anfragen absetzt, viele
  Nutzer hinter einer gemeinsam genutzten IP-Adresse,
  Social-Media-Crawler, die einen Link mehrfach abrufen). Die Antworten
  auf das CAPTCHA zählen nicht: Die Middleware nimmt das
  Herausforderungsformular entgegen, ohne es zu inspizieren.
- **Manuelle Sperren** werden mit `BanIp` angelegt und mit `UnbanIp`
  aufgehoben; siehe [Sperren, Freigaben und die Bereinigung](actions.md).
  Ein CAPTCHA kann sie nicht aufheben.
- **Von einer Stufe angeforderte Sperren.** Der [Honeypot](honeypot.md)
  und die [Scanner-Probes](scanner-probes.md) sperren den Client selbst,
  standardmäßig für einen Tag, über die `RequestedBans`, die Sie der
  `Firewall` übergeben; auch eine
  [eigene Stufe](extending.md#asking-for-a-ban) kann dies tun.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Sperren werden von `RuleListRule` ausgewertet. Ohne diese Stufe in der
Pipeline werden temporäre Sperren zwar noch gespeichert, aber nichts
reagiert auf sie; lassen Sie in diesem Fall auch `TemporaryBans` weg.
Dauerhafte Sperren lassen sich an die [Edge-Firewalls](edge-firewalls.md)
und an [fail2ban](fail2ban.md) übertragen.

## Siehe auch {#see-also}

- [Regelkomponenten](rule-components.md): die Stufen anordnen, umschalten
  und eigene aus Daten aufbauen.
- [Konfiguration](configuration.md): alle Optionen der Regeln, Filter und
  Sperren.
- [Bekannte Einschränkungen](known-limitations.md).
