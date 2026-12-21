# Anfragen für andere Websites sperren

[Gesamte Dokumentation](README.md)

Der [Honeypot](honeypot.md) und die [Scanner-Probes](scanner-probes.md)
sperren einen Client, wenn er eine URL anfordert, die kein Besucher Ihrer
Website aufruft. Diese Seite erklärt, warum eine Anfrage, die ein Browser
für eine andere Website ausgelöst hat, standardmäßig zwar abgelehnt, aber
nicht gesperrt wird, was der Schalter erfasst, der auch solche Anfragen
sperrt, und welchen Preis er hat.

## Das Risiko {#the-risk}

Beide URLs sind öffentlich, sodass jeder sie in eine Seite einbinden
kann: Ein `<img src="https://your-site/.env">` in einem Forum veranlasst
den Browser jedes Lesers, diese URL anzufordern, und zwar von der Adresse
des Lesers aus. Würde man diese Anfragen sperren, könnte jede beliebige
Seite Ihre Besucher sperren lassen.

## Was Browser senden {#what-browsers-send}

Browser geben in `Sec-Fetch-Site` an, woher eine Anfrage stammt:

| Wert | Anfrage |
|---|---|
| `same-origin` | Von Ihren eigenen Seiten. |
| `none` | Eine direkt eingegebene Adresse oder ein Lesezeichen. |
| `same-site` | Von einem anderen Origin derselben Website (eine benachbarte Subdomain). |
| `cross-site` | Von einer beliebigen anderen Website. |

Standardmäßig wird eine Anfrage für eine andere Website oder einen anderen
Origin (`cross-site` oder `same-site`) abgelehnt, sperrt aber niemanden.
Jede Stage hat einen Schalter, um auch diese Anfragen zu sperren; beide
sind standardmäßig deaktiviert:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Die Laufzeiteinstellungen `honeypot.ban_cross_site` und
`probes.ban_cross_site` enthalten dieselben Schalter; siehe
[Konfiguration](configuration.md#run-time-settings).

## Der Schalter {#the-switch}

- **Aus** (Standard): Niemand kann Ihre Besucher durch das Einbetten der
  URL sperren lassen. Da der Header jedoch nur eine Angabe des Clients ist,
  wird ein Scanner, der bei jeder Anfrage `Sec-Fetch-Site: cross-site`
  sendet, jedes Mal abgelehnt und niemals gesperrt.
- **An**: Diese Scanner werden gesperrt – ebenso wie jeder Besucher, dessen
  Browser von einer Seite auf einer beliebigen Website dazu veranlasst
  wurde, die URL anzufordern (über ein Bild, einen Link-Ping, ein Prefetch
  oder einen angeklickten Link), solange diese Seite online bleibt.

Der Schalter erfasst nur einen naiven Scanner, der `cross-site` fälscht.
Ein Scanner, der dasselbe sendet wie eine eingegebene Adresse
(`Sec-Fetch-Site: none` mit `Sec-Fetch-Dest: document`), wird unabhängig
von der Schalterstellung jedes Mal abgelehnt, aber niemals gesperrt: Eine
Person, die die URL einfügt, sendet dieselben Header.

## Warum es zwei Schalter gibt {#why-there-are-two-switches}

Die Schalter sind getrennt, weil das Risiko unterschiedlich ist. Ein
Probe-Pfad ist jedem bekannt, sodass jede Seite ihn einbetten kann. Eine
Honeypot-Falle ist in Ihren Skripten verborgen, und eine Seite muss zuerst
Ihr Bundle auslesen, um eine zu finden; den Schalter des Honeypots
einzuschalten ist daher weniger riskant. Lassen Sie den Schalter für Probes
ausgeschaltet, es sei denn, solche Scanner belasten Sie stärker als dieses
Risiko.

Ein Browser, der zu alt ist, um `Sec-Fetch-*` zu senden (Safari vor 2023),
wird in beiden Fällen gesperrt – genau wie ein Scanner.

## Siehe auch {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): die weiteren Treffer, die
  der Honeypot ohne Sperre ablehnt.
- [Scanner-Probes](scanner-probes.md#hits-that-do-not-ban).
