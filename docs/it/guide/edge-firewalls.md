# Firewall edge

[Tutta la documentazione](README.md)

Shieldon decide chi viene bannato; un firewall edge (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) può bloccare quei client prima che
raggiungano il server. Questa pagina illustra cosa viene inviato e cosa
non lo viene mai, come configurare la sincronizzazione, configurazione e
limiti di ogni provider, e come leggere il vero indirizzo del client
dietro un edge.

- [Cosa viene inviato](#what-is-pushed)
- [Cosa non viene mai inviato](#what-is-never-pushed)
- [Come funziona la sincronizzazione](#how-the-sync-works)
- [Configurazione](#setting-it-up)
- [Provider](#providers)
- [Il vero IP del client dietro un edge](#the-real-client-ip-behind-an-edge)

## Cosa viene inviato {#what-is-pushed}

- **Ban permanenti e ban manuali**: ogni ban manuale (con o senza
  scadenza), i ban temporanei convertiti in permanenti tramite
  escalation e i ban definitivi richiesti da una fase (quelli
  dell'[honeypot](honeypot.md) e delle [sonde degli scanner](scanner-probes.md),
  con `ban_seconds=None`). Un ban con scadenza richiesto da una fase non
  viene inviato: farebbe ruotare continuamente la lista edge e potrebbe
  spingere i ban manuali oltre il limite massimo.
- **I ban temporanei restano nell'applicazione.** Il firewall sottopone a
  una sfida quei visitatori e risolvere il CAPTCHA rimuove il ban, cosa
  che un client bloccato sull'edge non potrebbe mai fare.
- **Prima i ban manuali, poi i più recenti, fino a un limite massimo**
  (`max_entries`, 1.000 per impostazione predefinita), così i ban
  automatici non prendono mai il posto di un ban manuale. I ban più
  vecchi oltre il limite restano nel firewall, che continua a rifiutarli.
  Mantieni il limite entro il massimo consentito dal provider (vedi ogni
  [provider](#providers)).

`DesiredBlocklist.pushes(rule)` è la verifica: indica se una regola
memorizzata è tra quelle che la sincronizzazione invia.

## Cosa non viene mai inviato {#what-is-never-pushed}

Una voce non viene mai inviata quando condivide qualsiasi indirizzo con:

- un intervallo a uso speciale: privato, loopback, link-local, CGNAT,
  documentazione, benchmarking, multicast e spazio riservato;
- `never_block`: indirizzi e intervalli elencati da te, come gli
  indirizzi del server stesso, i suoi load balancer e l'ufficio;
- `allowed`: la lista di IP consentiti usata dal tuo `IpRule`;
- un crawler verificato da `TrustedBotRule`, quando passi il suo
  `is_verified` come `is_trusted_bot`.

## Come funziona la sincronizzazione {#how-the-sync-works}

Ogni esecuzione legge la lista del provider, la confronta con i ban che
dovrebbero esserci e applica la differenza, partendo dalle rimozioni,
così i ban revocati e scaduti escono dalla lista, mentre un'esecuzione
fallita, un disservizio del provider o una modifica manuale vengono
corretti dall'esecuzione successiva. Shieldon rimuove tutto ciò che non
ha inserito lui stesso, quindi **assegna a Shieldon una lista tutta sua**,
bloccata da una regola WAF. Non è necessario alcun SDK cloud: con ogni
provider si dialoga tramite il client HTTP della libreria standard, con
le richieste AWS firmate con Signature Version 4 e la chiave del service
account di Google firmata da un firmatario RSA integrato. Qui nulla viene
eseguito nel percorso della richiesta, quindi un disservizio dell'edge
non rallenta mai il tuo sito.

## Configurazione {#setting-it-up}

Esegui la sincronizzazione da cron, per esempio ogni cinque minuti, su un
solo server, con lo stesso store delle regole della tua applicazione:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` costruisce un provider per ogni gruppo
  di impostazioni completo e tralascia quelli con impostazioni vuote o
  mancanti. Uno impostato ma malformato viene tralasciato e segnalato (un
  `InvalidEdgeSetting` che indica la chiave responsabile, al suo callable
  `report` o al logger `shieldon.edge`), mentre gli altri continuano a
  sincronizzarsi. Le chiavi di ogni provider sono elencate sotto
  [Provider](#providers).
- `run()` non solleva mai eccezioni per un provider: ogni risultato indica
  cosa è cambiato (`added`, `removed`, `held`, `excluded`, `over_cap`) e,
  in caso di errore, il motivo (`error`), con le credenziali oscurate;
  `summary()` restituisce una sola riga.
- Esegui una sola sincronizzazione alla volta per lista: usa un tuo lock
  se due server potrebbero eseguirla contemporaneamente.
- Per avere un ban sull'edge prima della prossima esecuzione, esegui la
  sincronizzazione anche dopo un ban, da un thread o dalla tua coda di
  task, mai all'interno della richiesta.

### Conservare ogni esecuzione {#keeping-each-run}

`SyncEdge` esegue lo stesso `EdgeSync` e conserva ogni esecuzione in un
`EdgeStateRepository` (`SqlEdgeStateRepository`), per un tuo health check
o una tua pagina di amministrazione; emette `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Un dry run non modifica nulla e non registra nulla. Le impostazioni a
runtime `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots` e
`edge.providers.<provider>.<field>` (i campi descritti sotto, con le
credenziali cifrate; consulta [Configurazione](configuration.md#credentials))
contengono le stesse scelte, nel caso tu voglia lasciarle modificare a un
amministratore.

## Provider {#providers}

I nomi dei provider sono `cloudflare`, `aws`, `google` e `azure`.
Ciascuna sezione indica la configurazione con i privilegi minimi, le
impostazioni lette da `EdgeProviders.from_settings()` e i limiti entro cui
mantenere `max_entries`.

### Cloudflare {#cloudflare}

Una **IP list** a livello di account, utilizzata da una **WAF custom rule**
su ogni zona che deve bloccare i client.

1. Crea una custom list di tipo IP nell'account (Manage Account >
   Configurations > Lists), per esempio `shieldon_bans`. Non usarla per
   nient'altro: la sincronizzazione rimuove tutto ciò che non vi ha
   inserito.
2. Aggiungi una WAF custom rule alla zona, espressione `ip.src in $shieldon_bans`,
   azione Block
   ([uso delle liste nelle espressioni](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Crea un token API con il solo permesso **Account Filter Lists Edit**
   per quell'account.
4. Imposta `cloudflare_api_token`, `cloudflare_account_id` e
   `cloudflare_list_id` (32 caratteri esadecimali ciascuno per gli ID;
   l'ID della lista si trova nell'URL della lista nella dashboard).

Limiti ([custom lists](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Una IP list accetta indirizzi e intervalli IPv4 da /8 a /32 e
  indirizzi e intervalli IPv6 da /12 a /128; quelli più ampi vengono
  rifiutati.
- Voci complessive tra tutte le custom list: 10.000 su Free, Pro e
  Business, 500.000 su Enterprise; una sola custom list su Free. Imposta
  `max_entries` al di sotto del limite del tuo piano meno quanto occupano
  le altre liste.
- Al massimo 1.000.000 di modifiche di voci e al massimo 30.000 richieste
  API che modificano voci in 12 ore. Ogni batch corrisponde a una
  richiesta; con il batch predefinito di 1.000 e un'esecuzione ogni
  cinque minuti nessuno dei due limiti è vicino.

### AWS WAF {#aws-waf}

Due **IP set**, uno `IPV4` e uno `IPV6` (un IP set contiene una sola
versione di indirizzo), ciascuno richiamato da una IP set reference
statement in una regola Block della web ACL. Un solo provider gestisce
entrambi; forniscigli un solo set e i ban dell'altra versione verranno
esclusi come non supportati.

1. Crea gli IP set nella Region della web ACL (per CloudFront, scope
   `CLOUDFRONT` in `us-east-1`), per esempio `shieldon-v4` (IPv4) e
   `shieldon-v6` (IPv6), vuoti. Non usarli per nient'altro.
2. Aggiungi una regola alla web ACL: corrispondenza "IP set" su ciascun
   set, azione Block (oppure una sola regola con una condizione OR su
   entrambi).
3. Crea un'identità IAM per la sincronizzazione con questa sola policy (i
   due ARN si trovano nella pagina di ciascun IP set):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Con `aws_scope` `CLOUDFRONT` i set sono globali, quindi i loro ARN
   sono `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Imposta `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` con `aws_ipv4_set_id`, `aws_ipv6_set_name` con
   `aws_ipv6_set_id` e `aws_scope` (`REGIONAL`, predefinito, oppure
   `CLOUDFRONT`). Con credenziali temporanee, imposta anche
   `aws_session_token`; tali credenziali scadono, quindi ciò che esegue la
   sincronizzazione deve aggiornarle.

Sono supportate le Region commerciali e GovCloud (`us-gov-*`); Cina
(`cn-*`) e Region isolate (`*-iso*-*`) vengono rifiutate come errore di
impostazione di `aws_region`. Gli indirizzi escono in notazione CIDR
(`192.0.2.44/32`).

Limiti ([quote AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10.000 indirizzi in notazione CIDR per IP set (fisso; il provider rifiuta
di scriverne di più, quindi mantieni `max_entries` entro 10.000 per
versione); 100 IP set per account e Region per impostazione predefinita;
una chiamata al secondo a un'azione Update e cinque al secondo a un'azione
Get, per account e Region, entro cui il batch di 10.000 mantiene
ampiamente ogni esecuzione.

### Google Cloud Armor {#google-cloud-armor}

Una regola di policy di sicurezza Cloud Armor contiene solo dieci
intervalli, quindi i ban vengono inviati ad **address group** di Network
Security richiamati da un'unica regola deny. Un gruppo è IPv4 o IPv6,
fissato alla creazione così come la sua capacità, quindi il provider ne
gestisce due, uno per versione (uno dei due può essere omesso). Gli
address group richiedono **Cloud Armor Enterprise** e funzionano solo con
policy di sicurezza di backend globali.

1. Abilita la Network Security API (`networksecurity.googleapis.com`).
2. Crea i gruppi, ad esempio:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Aggiungi una regola deny alla policy di sicurezza di backend, con
   espressione
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Crea un service account e una relativa chiave JSON, e assegnagli sul
   progetto un ruolo personalizzato con i soli permessi
   `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` e
   `networksecurity.operations.get`. Funziona anche il ruolo predefinito
   Compute Network Admin, ma concede molto di più.
5. Imposta `google_credentials` (la chiave JSON stessa, oppure il
   percorso del file che la contiene, leggibile solo dalla
   sincronizzazione), `google_ipv4_group` e/o `google_ipv6_group`, e
   facoltativamente `google_project_id` (per impostazione predefinita il
   `project_id` della chiave) e `google_location` (`global`).

Limiti ([quote](https://docs.cloud.google.com/armor/quotas)): un gruppo
contiene fino alla capacità impostata alla creazione, al massimo 150.000
intervalli IPv4 o 50.000 intervalli IPv6; una chiamata modifica al massimo
50.000 intervalli IPv4 o 20.000 IPv6. Mantieni `max_entries` entro la
capacità dei gruppi; oltre tale limite Google rifiuta la modifica e il
risultato lo segnala.

### Azure WAF {#azure-waf}

Regole personalizzate con una condizione `IPMatch` in una policy WAF di
**Front Door** o **Application Gateway**. Il provider possiede le regole
chiamate `{prefix}1`, `{prefix}2`, ... (`ShieldonBans1`, ... per
impostazione predefinita) con le priorità a partire da
`azure_first_priority` in su (da 90 a 99 per impostazione predefinita),
e lascia invariata ogni altra regola e impostazione della policy così
come la legge. Una regola contiene al massimo 600 intervalli, quindi i
ban vengono suddivisi su tante regole quante ne servono, fino a
`azure_max_rules` (10 per impostazione predefinita).

1. Crea (o scegli) la policy WAF associata all'endpoint Front Door o
   all'Application Gateway. Mantieni libere le priorità da
   `azure_first_priority` a `azure_first_priority + azure_max_rules - 1`:
   la sincronizzazione rifiuta di essere eseguita finché un'altra regola
   ne occupa una.
2. Registra un'app in Entra ID, crea un client secret per essa e assegna
   al suo service principal, sulla sola policy, un ruolo personalizzato
   con:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     e `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     e `/write`.
3. Imposta `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, predefinito, oppure
   `application_gateway`), e facoltativamente `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable` e `azure_ipv6` (vedi sotto).

L'indirizzo confrontato da una regola:

- Front Door dispone di `SocketAddr`, l'indirizzo che si è connesso a
  Front Door, e `RemoteAddr`, l'indirizzo originale del client, di
  solito ricavato da `X-Forwarded-For`, che il client può scrivere. Il
  provider usa `SocketAddr` per impostazione predefinita, un valore che
  un client bannato non può modificare. `azure_match_variable` deve
  coincidere con l'header da cui Shieldon legge l'IP del client: con
  `SocketAddr`, leggi `X-Azure-SocketIP` (quello che legge
  `VisitorFactory.for_edge(TrustedEdge.AZURE)`), mai `X-Azure-ClientIP`,
  altrimenti Shieldon banna un indirizzo scritto dal client e la regola
  edge ne confronta un altro. Imposta `RemoteAddr` solo quando davanti a
  Front Door si trova un proxy attendibile e Shieldon legge l'indirizzo
  inoltrato da quest'ultimo.
- Le regole di Application Gateway confrontano `RemoteAddr`, l'indirizzo
  della connessione, e il suo `IPMatch` accetta solo IPv4; i ban IPv6
  vengono esclusi come non supportati.
- La documentazione di riferimento di Front Door non indica se `IPMatch`
  accetti IPv6, quindi i ban IPv6 vengono esclusi anche lì a meno che
  non sia impostato `azure_ipv6`; provalo sulla tua policy prima di
  impostarlo, poiché una scrittura rifiutata ferma anche i ban IPv4.

Limiti: 100 regole personalizzate per policy su entrambi, condivise con
le tue regole; 600 intervalli IP per regola personalizzata (Front Door) e
540 per condizione di corrispondenza su Application Gateway (600 con CRS
3.2 o DRS). `azure_values_per_rule` è 600 su Front Door e 540 su
Application Gateway per impostazione predefinita (al massimo 600), e le
priorità di Application Gateway vanno da 1 a 100. Il provider rifiuta di
scrivere più di `azure_max_rules` x `azure_values_per_rule` voci (6.000 o
5.400 per impostazione predefinita); mantieni `max_entries` entro questo
valore.

## Il vero IP del client dietro un edge {#the-real-client-ip-behind-an-edge}

Dietro un edge, la connessione proviene dall'edge stesso: ogni ban
cadrebbe sull'indirizzo dell'edge. Costruisci i visitatori con
`VisitorFactory.for_edge()` e passa la factory al middleware. Shieldon leggerà
quindi il client dall'header dell'edge solo quando la connessione
proviene dagli intervalli pubblicati dall'edge (o dai `proxies` che
elenchi, come un tuo load balancer tra l'edge e il server), scorrendo
`X-Forwarded-For` da destra. Un edge alla volta: gli edge inviano header
diversi.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Edge | Header | Intervalli attendibili |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Gli intervalli IP di Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | I server di CloudFront rivolti all'origine (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, meno l'indirizzo del load balancer stesso | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | Il service tag `AzureFrontDoor.Backend` |

- Il load balancer di Google accoda `client, load-balancer` a
  `X-Forwarded-For`, quindi la factory salta una voce dopo ogni hop
  proveniente dagli intervalli di Google, e solo in quel caso.
- `X-Azure-SocketIP` è l'indirizzo confrontato dalle regole `SocketAddr`
  di Front Door; `X-Azure-ClientIP`, scrivibile dal client, non viene
  mai letto.
- Un AWS Application Load Balancer non dispone di intervalli pubblicati:
  aggiungi le sue sottoreti a `proxies`. Dietro CloudFront e un ALB, la
  factory si fida di entrambi.
- Gli intervalli sono inclusi in Shieldon con la relativa data di
  pubblicazione e non vengono mai scaricati durante una richiesta. Per
  usarne di più aggiornati, scarica la lista di Cloudflare o di AWS
  (`EdgeRanges.SOURCES`) da un job settimanale, analizzala con
  `EdgeRanges.parse(edge, body)` e salvala con
  `EdgeRanges.write(edge, ranges, updated, source, directory)`; il file
  dei service tag di Azure cambia indirizzo ogni settimana e va scaricato
  a mano (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)`
  preferisce quel file ai dati inclusi. Google documenta i propri
  intervalli solo in testo, quindi cambiano con una nuova release di
  Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

L'header dell'edge vale solo per il `Visitor` di Shieldon: configura
anche la gestione dei proxy del tuo framework (`ProxyFix` di Werkzeug,
`SECURE_PROXY_SSL_HEADER` di Django, `--forwarded-allow-ips` di Uvicorn)
per il resto dell'applicazione. Con un load balancer tra l'edge e la tua
applicazione, consulta
[Esecuzione su più server](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Vedi anche {#see-also}

- [fail2ban](fail2ban.md): il blocco su un singolo server raggiunto
  direttamente, senza un edge.
- [Ban, consensi e pulizia](actions.md): i ban che vengono inviati.
