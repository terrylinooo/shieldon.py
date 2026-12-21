# Sonde degli scanner

[Tutta la documentazione](README.md)

Gli scanner di vulnerabilità provano gli stessi percorsi su ogni sito:
`/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, il nome di una web shell. La fase
`ProbeRule` rifiuta tali richieste e banna un client che continua a
provare. Questa pagina tratta il ban, il catalogo dei percorsi, come
scegliere i gruppi e scrivere i pattern, e perché le tue rotte vincono
sempre.

## Cosa fa {#what-it-does}

`ProbeRule` rifiuta una richiesta verso un percorso sonda, con qualsiasi
metodo, con la motivazione `scan_probe`, e banna il client una volta che ha
effettuato `ban_after` richieste di questo tipo entro `ban_window` secondi
(3 entro 10 minuti per impostazione predefinita) per `ban_seconds` (un
giorno; `None` per sempre, il che lo invia anche ai
[firewall edge](edge-firewalls.md)). Ciascuna sonda viene comunque
rifiutata: il conteggio risparmia soltanto una persona che ha seguito un
link obsoleto, mentre uno scanner ne prova decine.

- Il conteggio viene mantenuto nello store dei contatori che passi a
  `RequestedBans`, quindi è condiviso dai tuoi server quando lo è lo store.
  Senza uno store dei contatori, `RequestedBans` banna alla prima sonda.
- Somma la finestra corrente e quella precedente, in modo che uno scanner
  che distanzia le proprie sonde sul bordo della finestra venga comunque
  contato.
- Conta un client IPv6 in base alla sua rete (`ipv6_prefix`, /64 di
  default), come fa il filtro di frequenza; viene bannato ciascun indirizzo
  intercettato dal conteggio.
- Il ban viene segnalato tramite [avviso](alerts.md) come `probe_ban`;
  escludilo dai `kinds` degli avvisi su un sito pubblico, poiché le sonde
  sono il rumore di fondo di qualsiasi sito pubblico.

Il middleware vede ogni richiesta, quindi ogni sonda raggiunge la fase,
indipendentemente dalle tue rotte.

![Come una sonda di uno scanner incontra il firewall: il middleware vede ogni richiesta prima del tuo router; la fase delle sonde degli scanner confronta il percorso con il catalogo, lascia passare un percorso servito dalla tua app (AppRoutes) e rifiuta gli altri con un 403 registrato nei log come scan_probe, bannando l'indirizzo per un giorno alla terza sonda entro 10 minuti.](../../images/probes.svg)

## Il catalogo {#the-catalogue}

I percorsi sono organizzati in gruppi, mantenuti in
`shieldon.probes.default_catalogue.DefaultCatalogue` e aggiornati con il
pacchetto:

| Gruppo | Esempi |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, a qualsiasi profondità |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (non `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` a qualsiasi profondità; `/pma/`, `/adminer/` dalla radice |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | percorsi di Drupal, Joomla, Magento, TYPO3 e altri CMS |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` dalla radice |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` e i relativi archivi, `backup.zip`, `site.tar.gz` e altre copie degli editor; `/backup/`, `/backups/` dalla radice |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | percorsi di router, gateway VPN, Exchange, Tomcat, WebLogic e Solr |
| `php_files` | qualsiasi URL `.php`, `.asp`, `.aspx` o `.jsp`; disattivato di default |

Un pattern che è una parola ordinaria (`backups`, `adminer`, `actuator`)
corrisponde solo a partire dalla radice, quindi `/settings/backups` rimane
tuo. Un sito Python non serve alcun file `.php`, quindi lì attivare
`php_files` è di solito sicuro e intercetta ogni sonda PHP che gli altri
gruppi non nominano.

## Scegliere gruppi e pattern {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` restituisce i gruppi inclusi, senza quelli
disattivati di default (`DefaultCatalogue.OFF`, cioè `php_files`); passa
invece i nomi da escludere. `ProbeCatalogue` accetta i gruppi nell'ordine in
cui vengono provati e le eccezioni: percorsi che non sono mai sonde, come
quelli che il tuo web server serve senza passare dall'app, o che serviva in
passato (un sito che ha abbandonato WordPress conserva vecchi link a
`/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Costruisci il catalogo una sola volta, all'avvio: è in quel momento che
compila i suoi pattern. `probes.find(path)` indica quale pattern intercetta
un percorso, come il tester offerto dal pannello PHP. Accetta il percorso
così come lo vede la fase, decodificato e risolto (`/.env`, non `/%2eenv`);
per il percorso grezzo di una richiesta, passa il `visitor.normalized_path`
del visitatore. Le impostazioni di runtime `probes.disabled_groups`,
`probes.enabled_groups`, `probes.patterns`, `probes.exceptions` e le chiavi
del ban contengono le stesse scelte, se vuoi permettere a un amministratore
di modificarle; consulta
[Configurazione](configuration.md#run-time-settings).

## Scrivere un pattern {#writing-a-pattern}

Un pattern si scrive come quelli del catalogo, senza espressioni regolari:

| Pattern | Corrisponde a |
|---|---|
| `/wp-login.php` | Quel percorso, dalla radice. |
| `/wp-admin/` | Una `/` finale: il percorso e tutto ciò che sta sotto. |
| `/*.sql` | `*` sta per qualsiasi sequenza di caratteri all'interno di un segmento. |
| `**/.env` | Un primo segmento `**` corrisponde a qualsiasi profondità: `/.env`, `/api/.env` e `/django/core/.env` allo stesso modo. |

Maiuscole e minuscole vengono ignorate. Un pattern richiede almeno 3
caratteri oltre a `*` e `/`, e al massimo 8 asterischi, in modo che nessuno
possa intercettare ogni percorso; uno che non rispetta questi limiti
solleva `InvalidProbePattern`. Un pattern non può terminare un segmento con
un punto, che nessun percorso confrontato conserva.

I percorsi vengono confrontati decodificati e risolti, con un `\` letto come
`/`, ogni segmento troncato a un byte NUL e privato di punti e spazi finali,
quindi `/%2eenv`, `//.env`, `/x/../.env`, `/.ENV` e `/.env.` sono tutti
`/.env`.

## Una rotta della tua app vince sempre {#a-route-of-your-app-always-wins}

Un percorso servito dalla tua app non è mai una sonda, qualunque cosa dicano
i pattern: un'app che serve `/info.php` lo conserva. Passa a `ProbeRule` le
tue rotte come `AppRoutes`, un oggetto con un solo metodo,
`answering(visitor)`, che restituisce la rotta che serve il percorso del
visitatore oppure `None`. `StaticAppRoutes` accetta una lista di percorsi,
scritti come pattern:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Oppure interroga il router del tuo framework. Un `AppRoutes` non deve
sollevare eccezioni e non deve contare una rotta che risponde a qualsiasi
cosa (un catch-all come `/<path:anything>`, un fallback): renderebbe tuo
ogni percorso.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

La fase interroga il router solo per un percorso intercettato da un pattern,
quindi il router non viene consultato per le richieste ordinarie. Senza
`routes`, solo le eccezioni indicano quali percorsi sono tuoi.

### Single-page app e rotte catch-all {#single-page-apps-and-catch-all-routes}

Una single-page app, o una rotta catch-all, invia ogni percorso a un unico
handler, quindi nessun percorso sonda è mai "tuo" e la fase rifiuta
ciascuno di essi prima che l'handler venga eseguito. Se il tuo frontend
instrada un percorso elencato da un pattern (una pagina `/backups`, una
schermata `/adminer`), aggiungilo alle eccezioni oppure disattiva il suo
gruppo; `probes.find()` ti dice quale pattern intercetta un percorso.

## Richieste che non comportano il ban {#hits-that-do-not-ban}

Il resto funziona come per l'[honeypot](honeypot.md#hits-that-do-not-ban):

- Un indirizzo interno viene rifiutato ma mai bannato.
- Un ban manuale resta invariato.
- Un client che dichiara lo user agent di un crawler attendibile (uno dei
  `crawlers` che passi) senza essere verificato viene bannato per al
  massimo 10 minuti.
- La richiesta di un browser effettuata per un altro sito (un `<img>` sulla
  pagina di qualcuno che punta a `/.env`) viene rifiutata ma non bannata, a
  meno che tu non passi `ban_cross_site=True`; consulta
  [Bannare le richieste effettuate per altri siti](cross-site-bans.md) per
  sapere cosa intercetta questa opzione e cosa no.

Mantieni la fase sotto la regola IP, le regole salvate e i crawler
attendibili; consenti i tuoi scanner di sicurezza prima di puntarli verso
il sito. Una pagina in cache davanti all'app (una CDN, un file statico
servito dal web server) non raggiunge mai Python; e nemmeno una sonda a cui
risponde direttamente il web server, come `/.git/config` sotto una regola
che nega i dotfile.

## Vedi anche {#see-also}

- [Honeypot](honeypot.md).
- [Bannare le richieste effettuate per altri siti](cross-site-bans.md).
- [Componenti delle regole](rule-components.md#try-a-request): provare un
  percorso contro la pipeline.
