# Honeypot

[Tutta la documentazione](README.md)

Gli scanner estraggono gli endpoint API dagli script di un sito e li
provano. L'honeypot ne offre loro alcuni da trovare: URL esca che sembrano
endpoint per pagamenti, ordini e account, nascosti nel tuo JavaScript
compilato, che nessuna persona richiede mai. Questa pagina spiega cosa
succede quando ne viene richiesto uno, le richieste che vengono rifiutate
senza ban, come configurare le trappole e come mantenerle funzionanti.

![L'honeypot: TrapGenerator scrive percorsi esca in shieldon-honeypot.json; la build del tuo frontend li scrive nel JavaScript compilato; uno scanner che richiede un'esca raggiunge il middleware e viene rifiutato e bannato, mentre una richiesta browser cross-site viene rifiutata ma non bannata per impostazione predefinita.](../../images/honeypot.svg)

## Cosa fa una trappola {#what-a-trap-does}

Una richiesta verso una trappola, con qualsiasi metodo, viene rifiutata e
l'indirizzo viene bannato per `ban_seconds` (un giorno; `None` per sempre,
il che lo invia anche ai [firewall edge](edge-firewalls.md); un ban che
scade resta nell'applicazione). Riceve la motivazione `honeypot` e viene
segnalata tramite [avviso](alerts.md) come `honeypot_ban`. La fase si limita
a richiedere il ban: passa al `Firewall` un `RequestedBans` per salvarlo.

## Richieste che non comportano il ban {#hits-that-do-not-ban}

Alcune richieste vengono rifiutate senza ban, in modo che nessuno possa
ritorcere l'honeypot contro i tuoi stessi visitatori:

- La richiesta di un browser che non proviene da uno script del sito
  stesso: vengono bannate solo le richieste con `Sec-Fetch-Site`
  `same-origin` (o `none`), `Sec-Fetch-Dest` `empty`, `Sec-Fetch-Mode`
  `cors` (o `same-origin`) e senza `Sec-Purpose`. Un `<img>` su un altro
  sito che punta a una trappola, un link verso di essa e un `<a ping>` o
  `<link rel=prefetch>` nell'HTML pubblicato dai tuoi utenti non bannano
  nessuno. Una richiesta priva di tutti questi header (scanner, script,
  client a riga di comando) viene bannata, a meno che non invii
  `Sec-Purpose` (un prefetch o prerender).

  Gli header sono ciò che dichiara il client: uno scanner che invia
  `Sec-Fetch-Site: cross-site` a ogni richiesta sfugge al ban. Ciascuna
  delle sue richieste verso una trappola viene comunque rifiutata, ma il
  suo indirizzo non viene bannato per il resto del sito. Per bannarlo
  comunque, passa `ban_cross_site=True`: una richiesta che dichiara
  `Sec-Fetch-Site: cross-site` o `same-site` comporta allora il ban,
  qualunque cosa dicano gli altri suoi header. Il prezzo è l'attacco
  prevenuto dal comportamento predefinito: qualsiasi pagina aperta dai tuoi
  visitatori può allora inserire una trappola in un `<img>` e farli
  bannare. Una trappola è nascosta nei tuoi script, quindi una pagina deve
  leggere il tuo bundle per trovarne una; consulta
  [Bannare le richieste effettuate per altri siti](cross-site-bans.md).
- Un indirizzo interno (loopback, privato, CGNAT). Dietro un proxy che la
  `VisitorFactory` non considera attendibile, ogni client appare come il
  proxy; bannarlo bannerebbe tutti. Imposta prima come attendibili i tuoi
  proxy; consulta
  [Installazione](installation.md#behind-a-cdn-or-a-load-balancer).

## Configurazione {#setting-it-up}

1. Crea il file delle trappole una volta e committalo con l'applicazione:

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

   Questo scrive percorsi come `/api/v2/payments/paypal/capture/8f3a1c` o
   `/billing/invoices/2210984/pdf`, con un nome per ciascuno
   (`paymentsPaypalCapture`). `allowed` indica se un percorso può essere
   usato: rifiuta i percorsi serviti dalla tua applicazione e il generatore
   ne crea un altro.

2. Inserisci i percorsi nel tuo JavaScript compilato, dove gli scanner
   guardano e nessuna pagina li chiama. Il file è semplice JSON; leggilo
   durante la build e scrivi un modulo importato dal tuo bundle, come una
   mappa degli endpoint:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Importalo da uno script caricato dalle tue pagine (e fai riferimento a
   esso, in modo che il bundler lo mantenga), come stringhe che qualsiasi
   scanner che legge lo script scambierebbe per endpoint. Il codice non
   viene mai chiamato: non effettua alcuna richiesta.

3. Inserisci `HoneypotRule` nella pipeline sotto la regola IP e le regole
   salvate, e passa al `Firewall` un `RequestedBans`:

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

4. Distribuisci in produzione insieme al file delle trappole. Il middleware
   vede ogni richiesta, quindi una trappola raggiunge la fase
   indipendentemente dalle tue rotte; non serve alcuna rotta. Su
   [più server](several-servers.md), il file viene distribuito con ogni
   deploy, come il codice.

## Gestione delle trappole {#managing-the-traps}

Mantieni un solo `TrapFile` per processo: legge il file una volta e
conserva quanto letto finché il file resta invariato, quindi ogni richiesta
costa una chiamata `stat()`. `traps.problem()` indica perché un file non può
essere usato (mancante, illeggibile, non un insieme di trappole valido);
`traps.load()` non solleva mai eccezioni e, senza trappole, la fase lascia
passare tutti.

Per ruotare le trappole, scrivi un nuovo file, ricompila il frontend e
distribuisci entrambi insieme. La fase legge un nuovo file alla richiesta
successiva. Una richiesta corrisponde a una trappola indipendentemente da
maiuscole/minuscole e dal metodo, con la query string e una `/` finale
ignorate.

## Posizione nell'ordine {#where-it-sits-in-the-order}

Mantieni `HoneypotRule` sotto la regola IP, le regole salvate e i crawler
attendibili (altrimenti il
[controllo di ordinamento](rule-components.md#the-order-check) avvisa): un
indirizzo consentito e un crawler attendibile, che esegue il rendering degli
script e può seguire un URL trovato, la saltano.

Un client che dichiara lo user agent di un crawler (uno dei `crawlers` che
passi) che la fase dei crawler attendibili non è riuscita a verificare
(budget di lookup esaurito o DNS in errore) viene bannato per al massimo 10
minuti; senza quella fase sopra, nulla verifica la dichiarazione, quindi
lascia vuoto `crawlers` e verrà bannato come chiunque altro. Un visitatore
già soggetto a un ban temporaneo riceve la pagina di sfida su una trappola,
come su qualsiasi pagina: il ban arriva dopo il ban temporaneo. Consenti i
tuoi monitor e i tuoi scanner di sicurezza prima di puntarli verso il sito.

## Vedi anche {#see-also}

- [Sonde degli scanner](scanner-probes.md): l'altra fase che banna per un
  URL che nessun visitatore richiede.
- [Bannare le richieste effettuate per altri siti](cross-site-bans.md).
