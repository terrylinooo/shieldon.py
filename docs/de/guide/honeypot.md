# Honeypot

[Gesamte Dokumentation](README.md)

Scanner extrahieren API-Endpunkte aus den Skripten einer Website und
probieren sie aus. Der Honeypot liefert ihnen gezielt Fundstellen:
Köder-URLs, die wie Zahlungs-, Bestell- und Konto-Endpunkte aussehen, in
Ihrem gebauten JavaScript versteckt sind und niemals von einem Menschen
aufgerufen werden. Diese Seite beschreibt, was beim Aufruf einer solchen
URL geschieht, welche Anfragen ohne Sperre abgelehnt werden, wie Sie die
Fallen einrichten und wie sie dauerhaft funktionsfähig bleiben.

![Der Honeypot: TrapGenerator schreibt Köderpfade nach shieldon-honeypot.json; Ihr Frontend-Build schreibt sie in das gebaute JavaScript; ein Scanner, der einen Köder aufruft, erreicht die Middleware und wird abgelehnt und gesperrt, während eine Cross-Site-Browseranfrage standardmäßig abgelehnt, aber nicht gesperrt wird.](../../images/honeypot.svg)

## Was eine Falle tut {#what-a-trap-does}

Eine Anfrage an eine Falle – mit beliebiger Methode – wird abgelehnt und
die Adresse für `ban_seconds` gesperrt (einen Tag; `None` dauerhaft, was
die Sperre auch an die [Edge-Firewalls](edge-firewalls.md) weitergibt;
eine ablaufende Sperre bleibt in der Anwendung). Sie erhält den Grund
`honeypot` und wird als `honeypot_ban` [gemeldet](alerts.md). Die Stufe
fordert die Sperre nur an: Geben Sie der `Firewall` ein `RequestedBans`,
damit sie gespeichert wird.

## Treffer, die nicht sperren {#hits-that-do-not-ban}

Einige Treffer werden abgelehnt, ohne eine Sperre auszulösen, damit
niemand den Honeypot gegen Ihre eigenen Besucher richten kann:

- Eine Browser-Anfrage, die nicht vom eigenen Skript der Website über
  `fetch` ausgelöst wurde: Nur `Sec-Fetch-Site` `same-origin` (oder
  `none`), `Sec-Fetch-Dest` `empty`, `Sec-Fetch-Mode` `cors` (oder
  `same-origin`) und fehlendes `Sec-Purpose` führen zu einer Sperre. Ein
  `<img>` auf einer anderen Website, das auf eine Falle zeigt, ein Link
  dorthin sowie ein `<a ping>` oder `<link rel=prefetch>` in von Ihren
  Nutzern gepostetem HTML sperren niemanden. Eine Anfrage ohne diese
  Header (Scanner, Skripte, Kommandozeilen-Clients) wird gesperrt, sofern
  sie kein `Sec-Purpose` sendet (ein Prefetch oder Prerender).

  Die Header stammen vom Client selbst: Ein Scanner, der bei jeder Anfrage
  `Sec-Fetch-Site: cross-site` mitschickt, entgeht der Sperre. Jede seiner
  Anfragen an eine Falle wird zwar weiterhin abgelehnt, seine Adresse wird
  jedoch nicht für den Rest der Website gesperrt. Um ihn trotzdem zu
  sperren, übergeben Sie `ban_cross_site=True`: Eine Anfrage mit
  `Sec-Fetch-Site: cross-site` oder `same-site` sperrt dann unabhängig von
  den übrigen Headern. Der Preis dafür ist genau der Angriff, den der
  Standard verhindert: Jede beliebige Seite, die Ihre Besucher öffnen, kann
  dann eine Falle in ein `<img>` einbauen und sie dadurch sperren lassen.
  Eine Falle ist in Ihren Skripten versteckt, sodass eine Seite zunächst
  Ihr Bundle auslesen müsste, um eine zu finden; siehe
  [Anfragen für andere Websites sperren](cross-site-bans.md).
- Eine interne Adresse (Loopback, privat, CGNAT). Hinter einem Proxy, dem
  die `VisitorFactory` nicht vertraut, sieht jeder Client aus wie der
  Proxy; ihn zu sperren würde alle aussperren. Richten Sie zuerst Ihre
  vertrauenswürdigen Proxys ein; siehe
  [Installation](installation.md#behind-a-cdn-or-a-load-balancer).

## Einrichtung {#setting-it-up}

1. Erzeugen Sie die Fallen-Datei einmalig und committen Sie sie mit der
   Anwendung:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Dies schreibt Pfade wie `/api/v2/payments/paypal/capture/8f3a1c` oder
   `/billing/invoices/2210984/pdf`, jeweils mit einem Namen
   (`paymentsPaypalCapture`). `allowed` gibt an, ob ein Pfad verwendet
   werden darf: Lehnen Sie die Pfade ab, die Ihre App bedient, und der
   Generator erzeugt einen anderen.

2. Bringen Sie die Pfade in Ihr gebautes JavaScript, wo Scanner suchen und
   keine Seite sie aufruft. Die Datei ist reines JSON; lesen Sie sie in
   Ihrem Build ein und schreiben Sie ein Modul, das Ihr Bundle importiert,
   etwa eine Endpunkt-Map:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Importieren Sie es aus einem Skript, das Ihre Seiten laden (und
   verweisen Sie darauf, damit der Bundler es behält), als Zeichenketten,
   die jeder Scanner beim Lesen des Skripts für Endpunkte hält. Der Code
   wird niemals aufgerufen: Er sendet keine Anfragen.

3. Setzen Sie `HoneypotRule` in der Pipeline unterhalb der IP-Regel und
   der gespeicherten Regeln ein und geben Sie der `Firewall` ein
   `RequestedBans`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Deployen Sie gemeinsam mit der Fallen-Datei. Die Middleware sieht jede
   Anfrage, sodass eine Falle die Stufe unabhängig von Ihren Routen
   erreicht; eine Route ist nicht nötig. Auf
   [mehreren Servern](several-servers.md) wird die Datei wie der Code bei
   jedem Deploy mit ausgeliefert.

## Fallen verwalten {#managing-the-traps}

Verwenden Sie pro Prozess ein einziges `TrapFile`: Es liest die Datei
einmal und behält das Gelesene, solange sich die Datei nicht ändert,
sodass jede Anfrage ein `stat()` kostet. `traps.problem()` nennt den
Grund, warum eine Datei nicht verwendet werden kann (fehlt, nicht lesbar,
kein gültiges Fallen-Set); `traps.load()` löst niemals eine Ausnahme aus,
und ohne Fallen lässt die Stufe jeden durch.

Um die Fallen zu rotieren, schreiben Sie eine neue Datei, bauen das
Frontend neu und deployen beides zusammen. Die Stufe liest eine neue Datei
bei der nächsten Anfrage ein. Eine Anfrage trifft eine Falle unabhängig
von Groß-/Kleinschreibung und Methode, wobei Query-String und
abschließendes `/` ignoriert werden.

## Position in der Reihenfolge {#where-it-sits-in-the-order}

Belassen Sie `HoneypotRule` unterhalb der IP-Regel, der gespeicherten
Regeln und der vertrauenswürdigen Crawler (die
[Reihenfolgenprüfung](rule-components.md#the-order-check) warnt
andernfalls): Eine zugelassene Adresse und ein vertrauenswürdiger Crawler,
der Skripte rendert und möglicherweise einer gefundenen URL folgt,
überspringen die Stufe dadurch.

Ein Client, der den User-Agent eines Crawlers vorgibt (eines der
`crawlers`, die Sie übergeben), den die Stufe für vertrauenswürdige
Crawler nicht verifizieren konnte (Lookup-Budget aufgebraucht oder
DNS-Fehler), wird für höchstens 10 Minuten gesperrt; steht diese Stufe
nicht darüber, prüft nichts die Behauptung. Lassen Sie `crawlers` dann
leer, und der Client wird wie jeder andere gesperrt. Ein Besucher, der
bereits unter einer temporären Sperre steht, erhält bei einer Falle wie
auf jeder anderen Seite die Herausforderungsseite: Die Sperre folgt erst
nach der temporären Sperre. Geben Sie Ihre eigenen Monitore und
Sicherheits-Scanner frei, bevor Sie sie auf die Website richten.

## Siehe auch {#see-also}

- [Scanner-Probes](scanner-probes.md): die andere Stufe, die bei einer
  URL sperrt, die kein Besucher aufruft.
- [Anfragen für andere Websites sperren](cross-site-bans.md).
