# Documentazione di Shieldon for Python

Le guide per installare, configurare ed eseguire Shieldon for Python, un web application firewall per qualsiasi applicazione web Python, con middleware ASGI e WSGI. Inizia da [Installazione](installation.md) e [Come funziona](how-it-works.md); il resto può essere letto in qualsiasi ordine. La pagina principale del progetto è il [README](../../../README.md).

Questo pacchetto è il port di [Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core, il pacchetto PHP, con le stesse regole di rilevamento, gli stessi valori predefiniti, le stesse tabelle salvate e gli stessi formati di dati. Le pagine Laravel del pacchetto PHP (il pannello di amministrazione, l'API REST, il server MCP, i comandi Artisan) non hanno un equivalente in Python: qui il firewall si collega nel codice e lo si modifica a runtime con le [azioni](actions.md) e le [impostazioni a runtime](configuration.md#run-time-settings).

## Per iniziare {#getting-started}

| Documento | Cosa tratta |
|---|---|
| [Installazione](installation.md) | Requisiti, il pacchetto, le tabelle, la costruzione del firewall, l'indirizzo del client dietro un CDN o un load balancer, la pulizia pianificata, l'aggiornamento di Shieldon. |
| [Come funziona](how-it-works.md) | I termini, i livelli, la pipeline di ispezione, i verdetti, le regole, i filtri e i ban. |
| [Configurazione](configuration.md) | Le opzioni di ogni fase, le impostazioni a runtime e le pagine che vedono i visitatori. |
| [Middleware e framework](middleware.md) | Cosa risponde il middleware ASGI e WSGI, e le ricette per Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic e aiohttp. |

## Protezione {#protection}

| Documento | Cosa tratta |
|---|---|
| [Componenti delle regole](rule-components.md) | Ordinare e attivare o disattivare le fasi, il controllo dell'ordine, i componenti costruiti a partire dai dati, provare una richiesta. |
| [Honeypot](honeypot.md) | URL esca nascosti nel tuo JavaScript che bannano chiunque ne richieda uno. |
| [Sonde degli scanner](scanner-probes.md) | Rifiutare i percorsi provati dagli scanner di vulnerabilità e bannare chi continua a provarli. |
| [Bannare le richieste fatte per altri siti](cross-site-bans.md) | Perché una richiesta che un browser ha fatto per un altro sito non viene bannata per impostazione predefinita, e l'opzione che la banna. |
| [Il cookie JavaScript](javascript-cookie.md) | Sottoporre una sfida ai client che non eseguono JavaScript, mantenendo funzionanti i client AJAX e API. |
| [Driver CAPTCHA](captcha.md) | Immagine, proof of work, puzzle a scorrimento, reCAPTCHA e Turnstile: cosa dimostra e quanto costa ciascuno. |

## Operatività {#operations}

| Documento | Cosa tratta |
|---|---|
| [Ban, autorizzazioni e pulizia](actions.md) | Bannare e autorizzare indirizzi dal tuo codice ed eliminare ciò che è scaduto. |
| [Archiviazione](storage.md) | Gli store SQL su SQLite, MySQL, MariaDB o PostgreSQL, gli store dei contatori e le tabelle. |
| [Avvisi](alerts.md) | Avvisi di ban su Slack, Discord e Telegram, e la protezione dalle raffiche di messaggi. |
| [Firewall edge](edge-firewalls.md) | Inviare i ban permanenti a Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF, e leggere l'indirizzo del client dietro un edge. |
| [Bloccare sul server con fail2ban](fail2ban.md) | Scartare gli indirizzi bannati su un singolo server raggiunto direttamente. |
| [Esecuzione su più server](several-servers.md) | Quale stato risiede dove e cosa deve condividere ogni server. |
| [Limitazioni note](known-limitations.md) | Compromessi da conoscere. |

## Estensione {#extending}

| Documento | Cosa tratta |
|---|---|
| [Estensione](extending.md) | Fasi, driver CAPTCHA, store e impostazioni personalizzati. |

## Per chi contribuisce {#for-contributors}

[PORTING.md](../../../PORTING.md) spiega come questo port segue il sorgente PHP ed elenca ogni differenza voluta. [CHANGELOG.md](../../../CHANGELOG.md) elenca le modifiche di ogni release.
