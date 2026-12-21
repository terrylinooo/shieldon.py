# Come funziona

[Tutta la documentazione](README.md)

Questa pagina spiega cosa fa Shieldon con una richiesta: i termini che usa, i livelli in cui difende, la pipeline di ispezione attraversata da ogni richiesta, i verdetti che può emettere, le regole e i filtri che li determinano e i ban che ne seguono. Le pagine collegate da qui trattano ciascun elemento nel dettaglio.

## Terminologia {#terms}

| Termine | Significato |
|---|---|
| Fase (*Stage*) | Un passaggio della pipeline di ispezione: una regola o un filtro. |
| Regola (*Rule*) | Una fase che decide in base a come appare la richiesta (indirizzo, user agent, header, percorso). |
| Filtro (*Filter*) | Una fase che decide in base a come si comporta il client nel tempo (i suoi conteggi). |
| Componente (*Component*) | Una fase costruita a partire da dati anziché da codice (condizioni e un'azione); consulta [Componenti delle regole](rule-components.md). |
| Verdetto (*Verdict*) | Ciò che decide una fase: allow, deny, challenge o queue. |
| Bloccata (*Blocked*) | Una richiesta che ha ricevuto qualsiasi verdetto diverso da allow. |
| Crawler attendibile (*Trusted crawler*) | Un crawler di un motore di ricerca (Google, Bing e altri) verificato tramite DNS. |
| Ban temporaneo | Un ban che inizia quando una fase (di solito un filtro) sottopone una sfida a un visitatore; termina dopo un certo tempo oppure quando il visitatore risolve il CAPTCHA. |
| Ban permanente | Un ban che non termina mai da solo e che un CAPTCHA non può rimuovere: un ban per escalation, un ban manuale senza scadenza o un ban richiesto da una fase senza scadenza. Questi, insieme ai ban manuali con scadenza, possono essere inviati ai [firewall edge](edge-firewalls.md). |
| Ban manuale | Un ban che il tuo codice crea con `BanIp`, con o senza scadenza. Un CAPTCHA non può rimuoverlo. |
| Ban richiesto da una fase | Un ban che una fase richiede quando nega l'accesso, come quello dell'honeypot: dura un giorno per impostazione predefinita, oppure non ha scadenza. |

## Livelli {#layers}

![Livelli di Shieldon: le richieste attraversano la blocklist edge (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) che scarta i client bannati, poi un livello server opzionale con fail2ban, quindi il middleware ASGI o WSGI e la pipeline di ispezione della tua app Python che restituiscono allow, deny 403, challenge CAPTCHA o queue 503; i ban con scadenza restano nell'app mentre i ban permanenti (per escalation, disattivati di default) e i ban manuali vengono inviati all'edge e possono essere scritti in un log per fail2ban.](../../images/layers.svg)

Shieldon difende su più livelli. Dall'esterno verso l'interno, una richiesta incontra:

- **Edge.** Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF, davanti al server. I ban permanenti possono essere inviati lì, in modo che un client bannato venga scartato prima che costi risorse al server. Dietro un edge, Shieldon legge l'indirizzo reale del client dall'header dell'edge. Consulta [Firewall edge](edge-firewalls.md).
- **Server** (opzionale). fail2ban, tra l'edge e l'app. Shieldon non modifica mai il firewall del server, ma poche righe tue possono scrivere ogni ban permanente in un log letto da fail2ban, così che il firewall del server scarti il client prima dell'esecuzione di Python. Questo è adatto a un singolo server raggiunto direttamente dai visitatori; dietro un edge, il server vede soltanto l'indirizzo dell'edge. Consulta [fail2ban](fail2ban.md).
- **Applicazione.** Il middleware viene eseguito davanti al tuo codice. Le sue regole decidono in base all'aspetto della richiesta, i suoi filtri in base al comportamento del client; un client sospetto riceve un CAPTCHA e un ban temporaneo, e uno che insiste può essere bannato definitivamente.

## La pipeline di ispezione {#the-inspection-pipeline}

![Come una richiesta attraversa la pipeline di ispezione: le fasi vengono eseguite in ordine, prima la regola IP e le regole salvate, poi i crawler attendibili, l'honeypot, le sonde degli scanner e le altre regole, infine i filtri; decide la prima fase che restituisce un verdetto; allow lascia passare la richiesta all'app, deny risponde 403, challenge mostra un CAPTCHA e avvia un ban temporaneo, queue risponde 503; una richiesta non decisa da alcuna fase viene consentita.](../../images/pipeline.svg)

Ogni richiesta diventa un `Visitor` (IP, user agent, header, sessione, metodo, percorso), costruito da `VisitorFactory` a partire dall'environ WSGI o dallo scope ASGI. Il `Firewall` lo fa passare attraverso l'`InspectionPipeline`: le fasi che elenchi, in ordine. La prima fase che restituisce un verdetto decide; un visitatore che supera ogni fase viene consentito.

L'ordine in cui le fasi proprie di Shieldon hanno senso (`BuiltinStages.CLASSES`) e l'ordine predefinito del pacchetto PHP:

| Fase | Attiva nei valori predefiniti del pacchetto PHP | In base a cosa decide |
|---|---|---|
| `IpRule` | Sì | Le liste di autorizzazione e rifiuto IP. |
| `RuleListRule` | Sì | Le autorizzazioni e i ban salvati nel database. |
| `TrustedBotRule` | Sì | Crawler attendibili: motori di ricerca, verificati tramite DNS. |
| `HoneypotRule` | Sì (non fa nulla finché non esiste il file trappola) | Una richiesta verso un [URL esca](honeypot.md). |
| `ProbeRule` | Sì | Un percorso provato dagli [scanner di vulnerabilità](scanner-probes.md). |
| `UserAgentRule` | Sì | Lo user agent. |
| `HeaderRule` | Sì (le sue liste partono vuote) | Gli header della richiesta. |
| `RdnsRule` | No | Il nome DNS inverso del client. |
| `FrequencyFilter` | Sì | Quante richieste ha inviato il client. |
| `CookieFilter` | No | Se il client ha eseguito lo script del [cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | No | Richieste prive di `Referer`. |
| `MultiSessionFilter` | No | Sessioni per client. |
| `SessionLimitFilter` | No | Visitatori online contemporaneamente. |

In Python la pipeline contiene esattamente le fasi che elenchi. Mantieni le regole prima dei filtri: un IP consentito o un crawler attendibile salta tutte le fasi successive alla propria regola. `OrderJudge` verifica un ordine e indica gli errori che trova; consulta [Componenti delle regole](rule-components.md#the-order-check). Una richiesta su cui nessuna fase decide ottiene `Verdict.undecided_allow()`, cioè un'autorizzazione: verifica un verdetto con `verdict.is_allowed()`, mai confrontandolo con `Verdict.allow()`.

## Verdetti {#verdicts}

| Verdetto | Cosa riceve il visitatore dal middleware |
|---|---|
| allow | La tua applicazione. |
| deny | Una pagina 403. |
| challenge | Una pagina 403 con un [CAPTCHA](captcha.md). Risolverlo rimuove il ban temporaneo del visitatore, azzera i suoi conteggi e lo rimanda alla pagina richiesta. |
| queue | Una pagina 503 che informa che il sito è occupato (il limite di utenti online). |

`Retry-After` viene inviato volutamente anche con le pagine 403 quando il blocco termina: un ban temporaneo ha una fine, ed è l'header che i client già leggono per «riprova più tardi». Per un visitatore che ha appena fatto scattare un filtro, corrisponde alla durata del ban temporaneo, non alla finestra del filtro.

I codici di motivazione interni (come `minutely_limit`) non vengono mai mostrati a meno che non passi `DefaultPages(show_reason=True)`: utile per l'assistenza, ma rivela a uno scraper quale limite ha raggiunto. Consulta [Configurazione](configuration.md#the-pages-visitors-see).

## Regole {#rules}

Le **regole** decidono in base all'aspetto della richiesta:

- `IpRule`: indirizzi IPv4 e IPv6 e intervalli CIDR. Vince la lista di autorizzazione; `deny_all=True` rifiuta tutti quelli non consentiti.
- `RuleListRule`: le autorizzazioni e i ban salvati nel database (autorizzazioni e ban manuali, ban temporanei, i ban richiesti dalle fasi). Passale un `Escalation` per trasformare i ban temporanei in permanenti (vedi sotto).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook e Twitter, più qualsiasi crawler aggiunto da te, verificati tramite DNS inverso e diretto. Un crawler attendibile viene consentito; gli impostori che usano il suo user agent vengono rifiutati. Ogni esito viene ricordato per indirizzo e i nuovi indirizzi vengono verificati entro un budget di lookup per client e complessivo, così un'ondata di finti crawler non può bloccare tutti i worker in ricerche DNS.
- `HoneypotRule`: banna un client che richiede un URL esca; consulta [Honeypot](honeypot.md).
- `ProbeRule`: rifiuta i percorsi provati dagli scanner di vulnerabilità, come `/.env` o `/wp-login.php`, e banna un client che continua a provare; consulta [Sonde degli scanner](scanner-probes.md).
- `UserAgentRule`: frammenti di user agent da rifiutare e, facoltativamente, uno user agent vuoto.
- `HeaderRule`: valori di header da rifiutare e header inviati da ogni browser che una richiesta deve possedere.
- `RdnsRule`: rifiuta gli hostname sotto i domini che elenchi e, facoltativamente, i client privi di hostname o il cui hostname non risolve all'indietro. Esegue una ricerca DNS a ogni richiesta (messa in cache per indirizzo se le passi un `CachedResolver`) senza budget di lookup, quindi usala solo dietro qualcosa che limiti tali richieste, come un CDN o un rate limit sul proxy.

[Configurazione](configuration.md#the-stages) elenca le opzioni di ciascuna regola.

## Filtri {#filters}

I **filtri** contano ciò che fa ciascun client e sottopongono una sfida al client che supera un limite:

- `FrequencyFilter`: richieste al secondo, minuto, ora e giorno (`None`, il valore predefinito, disattiva un singolo limite).
- `CookieFilter`: un cookie impostato tramite JavaScript; consulta [Il cookie JavaScript](javascript-cookie.md).
- `RefererFilter`: richieste prive di `Referer`.
- `MultiSessionFilter`: sessioni distinte per client. Passa al middleware una funzione `session_id`; consulta [Middleware e framework](middleware.md#sessions).
- `SessionLimitFilter`: visitatori online contemporaneamente. Invece di una sfida, un visitatore oltre il limite viene messo in coda (un 503). I visitatori sono contati per sessione, quindi un bot che scarta il cookie di sessione occupa un nuovo posto a ogni richiesta: mantieni il filtro di frequenza davanti.

Un client è un indirizzo IPv4 o una rete IPv6 (un `/64` per impostazione predefinita, `ipv6_prefix`). I conteggi sono mantenuti nello store dei contatori, che ogni worker deve condividere: `SqlCounterStore`, oppure `CacheCounterStore` sopra una tua cache. Consulta [Archiviazione](storage.md#counter-stores).

## Ban {#bans}

- **Ban temporanei.** Passa al `Firewall` un `TemporaryBans` e un visitatore sfidato da una fase (di solito un filtro) viene bannato per i suoi `seconds` (un'ora) e vede il CAPTCHA a ogni richiesta finché non lo risolve o il ban termina. Senza di esso, la sfida dura solo quanto la finestra che è scattata.
- **Escalation** (disattivata a meno che tu non passi a `RuleListRule` un `Escalation`). Un visitatore bannato che continua a inviare richieste in rapida successione viene bannato definitivamente: `attempts` (10) richieste, ciascuna al massimo `within` (5) secondi dopo la precedente; una pausa più lunga di `reset_after` (1.800) secondi fa ripartire il conteggio. Costa una scrittura su database per ogni richiesta proveniente da un visitatore bannato. Usala con cautela: un ban permanente non scade mai e anche gli utenti reali possono farlo scattare (chi ricarica la pagina di sfida, una single-page app che invia più richieste per vista, molti utenti dietro un unico IP condiviso, crawler dei social media che recuperano un link più volte). Le risposte al CAPTCHA non contano: il middleware accetta il modulo della sfida senza ispezionarlo.
- **Ban manuali**: si creano con `BanIp` e si rimuovono con `UnbanIp`; consulta [Ban, autorizzazioni e pulizia](actions.md). Un CAPTCHA non può rimuoverli.
- **Ban richiesti da una fase.** L'[honeypot](honeypot.md) e le [sonde degli scanner](scanner-probes.md) bannano direttamente il client, per un giorno di default, tramite il `RequestedBans` che passi al `Firewall`; anche una [tua fase personalizzata](extending.md#asking-for-a-ban) può farlo.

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

I ban vengono letti da `RuleListRule`. Se non è nella pipeline, i ban temporanei vengono comunque salvati ma nulla agisce su di essi, quindi ometti anche `TemporaryBans`. I ban permanenti possono essere inviati ai [firewall edge](edge-firewalls.md) e a [fail2ban](fail2ban.md).

## Vedi anche {#see-also}

- [Componenti delle regole](rule-components.md): ordinare le fasi, attivarle o disattivarle e costruirne di tue a partire dai dati.
- [Configurazione](configuration.md): ogni opzione di regole, filtri e ban.
- [Limitazioni note](known-limitations.md).
