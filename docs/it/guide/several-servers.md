# Esecuzione su più server

[Tutta la documentazione](README.md)

Shieldon funziona allo stesso modo su un solo server e su più server
applicativi, VM o container dietro un load balancer e, in ciascuno di
essi, su tutti i processi worker e i thread che il tuo server esegue, a
patto che condividano lo stato descritto sotto. Questa pagina elenca dove
risiede ogni stato, cosa deve essere condiviso, cosa si rompe quando non
lo è, e come gestire i job pianificati e i proxy attendibili su più
server.

## In breve {#in-short}

Dietro un load balancer, ogni server (e ogni processo worker su un
server) deve condividere un unico database per regole, log e
impostazioni, un unico store dei contatori e lo stesso secret CAPTCHA.
Altrimenti ciascuno conta per conto proprio e un client che distribuisce
le richieste tra di essi resta sotto i limiti. Esegui i job pianificati
(la pulizia, la sincronizzazione edge) su un solo server.

## Dove risiede ogni stato {#what-state-lives-where}

| Stato | Dove | Condiviso tramite |
|---|---|---|
| Regole (ban, consensi, ban temporanei e relativi tentativi di escalation) | il database, `shieldon_rules` (`SqlRuleRepository`) | il database |
| Log, se li scrivi | il database, `shieldon_logs` (`SqlLogRepository`) | il database |
| Impostazioni a runtime, ordine della pipeline e interruttori | il database, `shieldon_settings` (`SqlSettingsRepository`) | il database; ogni processo le legge quando costruisce le proprie fasi |
| Stato della sincronizzazione edge (ultima esecuzione, voci mantenute) | il database, `shieldon_edge_syncs`, `shieldon_edge_entries` | il database |
| Contatori dei filtri (frequenza, cookie, referer, sessioni multiple), le sonde contate prima di un ban, i pool del limite di sessioni, i token CAPTCHA usati, il limite di errori dello slider, i budget di lookup e gli esiti memorizzati dei crawler attendibili, il throttle degli avvisi | lo store dei contatori (`SqlCounterStore` o `CacheCounterStore`) | lo store dei contatori |
| Risposte DNS per la regola rDNS | la cache che passi a `CachedResolver` | nulla: una cache per server si limita a ripetere il lookup |
| ID di sessione (i filtri delle sessioni multiple e del limite di sessioni contano in base a esso) | il cookie di sessione del visitatore, letto dalla tua funzione `session_id` | la chiave di firma delle sessioni del tuo framework, identica su ogni server |
| Token CAPTCHA | il modulo del visitatore, firmato con il `secret` del driver | lo stesso secret su ogni server |
| Copie ridimensionate degli sfondi dello slider | `cache_directory`, sul disco di ciascun server | nulla: ogni server decodifica un'immagine una volta sola |
| File trappola dell'honeypot | il file che passi a `TrapFile`, incluso nel repository dell'applicazione | il deploy: ogni server riceve lo stesso file |
| Intervalli edge, se aggiornati | la directory che passi a `EdgeRanges.load()` | aggiornali su ogni server, oppure tieni la directory su uno storage condiviso |

I CAPTCHA a immagine, proof-of-work e slider non conservano nulla in
sessione: i loro token sono firmati per l'IP del visitatore e
contrassegnati come usati nello store dei contatori, quindi un token
emesso da un server viene accettato da un altro solo quando ogni server
ha lo stesso `secret` e lo stesso store dei contatori. reCAPTCHA e
Turnstile vengono verificati presso il provider.

Disegnare un CAPTCHA consuma CPU a ogni pagina di sfida: il CAPTCHA a
immagine e lo slider disegnano i loro PNG in Python puro, pochi
millisecondi ciascuno; il proof of work non costa nulla al server, il suo
costo ricade sul browser.

## Cosa deve essere condiviso {#what-must-be-shared}

- **Un unico database** per tutti i server. Esegui `SqlSchema(db).create()`
  una volta per ogni deploy.
- **Un unico store dei contatori**: `SqlCounterStore` sullo stesso
  database (atomico), oppure `CacheCounterStore` su una cache raggiungibile
  da ogni server, come Redis (lettura seguita da scrittura, quindi
  richieste concorrenti possono perdere un conteggio). Uno store
  in-process (`InMemoryCounterStore`) conta in un solo processo worker:
  con quattro worker, un client ottiene limiti quattro volte più alti.
- **Lo stesso secret CAPTCHA** su ogni server, e la stessa chiave di
  firma delle sessioni per i filtri di sessione. I filtri di sessione
  contano in base all'ID di sessione presente nel cookie del visitatore,
  mai in base al contenuto della sessione, quindi richiedono lo store dei
  contatori condiviso e un'unica chiave di firma, non un backend di
  sessione condiviso né sessioni sticky.

## Cosa si rompe quando non lo è {#what-breaks-when-it-is-not}

- **Uno store dei contatori per processo o per server.** Ciascuno conta
  per conto proprio. Un attaccante che distribuisce le richieste su N
  worker invia N volte il limite prima che un filtro scatti; un token
  CAPTCHA già usato su uno viene accettato di nuovo su un altro, e
  ciascuno consuma il proprio budget di lookup dei crawler attendibili.
- **Impostazioni lette una sola volta all'avvio.** Una modifica salvata
  con `UpdateSettings` raggiunge subito il processo che l'ha effettuata
  (tramite `SettingsUpdated`), e gli altri quando ricostruiscono le proprie
  fasi; consulta
  [Applicare le modifiche senza riavvio](configuration.md#applying-changes-without-a-restart).
- **Due sincronizzazioni edge contemporanee.** La sincronizzazione
  converge comunque, ma alcuni provider rifiutano modifiche concorrenti
  (Cloudflare consente una sola operazione bulk alla volta; AWS WAF e
  Azure verificano un lock token). Eseguila su un solo server, oppure
  proteggila con un tuo lock.
- **Un secret CAPTCHA diverso su ogni server.** Un token firmato su un
  server viene rifiutato su un altro, e il visitatore vede "the check
  failed".

## Pianificazione {#scheduling}

Esegui i job pianificati da cron, da un timer systemd o dallo scheduler
della tua coda di task, su un solo server:

| Job | Frequenza |
|---|---|
| `PruneExpired(...)(log_days=30)` e `counters.prune()` | Ogni giorno. Consulta [La pulizia](actions.md#the-clean-up). |
| La sincronizzazione edge (`EdgeSync.run()` o `SyncEdge`) | Ogni pochi minuti. Consulta [Firewall edge](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, con un throttle | Almeno una volta per finestra di throttle. Consulta [Avvisi](alerts.md#how-alerts-are-sent). |
| Aggiornamento degli intervalli edge (`EdgeRanges.write()`) | Ogni settimana, su ogni server oppure in uno storage condiviso. |

## Proxy attendibili dietro un load balancer e un edge {#trusted-proxies-behind-a-load-balancer-and-an-edge}

L'indirizzo del client deve sopravvivere a ogni hop:

- **Solo un load balancer.** Elenca i suoi indirizzi o la sua sottorete
  in `VisitorFactory(trusted_proxies=[...])`.
- **Un edge (Cloudflare, CloudFront, Google, Azure Front Door) davanti a
  un load balancer.** Usa `VisitorFactory.for_edge(edge, proxies=[...])`
  con la sottorete del load balancer in `proxies`: Shieldon si fida
  allora degli intervalli dell'edge e del tuo load balancer, e scorre
  `X-Forwarded-For` da destra oltrepassando entrambi. Consulta
  [Firewall edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Configura anche la gestione dei proxy del tuo framework per il resto
  dell'applicazione, e rendi i server raggiungibili solo attraverso il
  load balancer, altrimenti un client può connettersi direttamente e
  indicare negli header qualsiasi indirizzo voglia.
- Elenca gli indirizzi dei server, del load balancer e del NAT gateway
  nella allow list degli IP e nel `never_block` della sincronizzazione
  edge, così non vengono mai bannati né inviati all'edge.

## Vedi anche {#see-also}

- [Installazione](installation.md).
- [Archiviazione](storage.md).
