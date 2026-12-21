# Avvisi

[Tutta la documentazione](README.md)

Shieldon ti avvisa quando banna un indirizzo: su Slack, su Discord o su
Telegram, tramite il client HTTP della libreria standard, senza pacchetti
aggiuntivi. Questa pagina copre la configurazione dei canali, il loro
test, la scelta degli eventi, la protezione dal flood, l'invio degli
avvisi dopo la risposta e i canali personalizzati.

## Configurazione dei canali {#setting-up-the-channels}

Conserva gli URL dei webhook e il token del bot nella tua configurazione o
nelle variabili d'ambiente, e costruisci i canali a partire da essi.
`AlertChannels.from_settings()` tralascia un canale le cui impostazioni
sono vuote o mancanti:

```python
import os

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.http_client.urllib_client import UrllibClient

# A short timeout: the request that caused the ban waits for the channels.
poster = UrllibWebhookPoster(UrllibClient(timeout=3))

channels = AlertChannels.from_settings(
    poster,
    {
        "slack_webhook_url": os.environ.get("SHIELDON_SLACK_WEBHOOK_URL"),
        "discord_webhook_url": os.environ.get("SHIELDON_DISCORD_WEBHOOK_URL"),
        "telegram_bot_token": os.environ.get("SHIELDON_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("SHIELDON_TELEGRAM_CHAT_ID"),
    },
)
print(channels.names())  # the channels built
```

Collega quindi gli avvisi agli eventi del firewall:

```python
from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.visitor_blocked import VisitorBlocked

alerts = SendBanAlerts.throttled(
    channels,
    # One alert per kind every 10 minutes, then "N more bans during this period".
    AlertThrottle(counters, clock, window=600),
    AlertComposer(site="example.com", timezone="Asia/Taipei"),
    kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
)


def log_blocked(event: VisitorBlocked) -> None:
    print("Shieldon blocked", event.visitor.ip)


events = EventDispatcher(alerts.listeners(), {VisitorBlocked: [log_blocked]})

firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
ban = BanIp(rules, clock, events)  # manual bans alert too
```

Per controllare i canali, invia un messaggio di prova. `channels.send()`
restituisce l'errore di ciascun canale, oppure `None` quando il messaggio
è stato consegnato, indicando cosa ha risposto il servizio o quale
impostazione non è valida:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Eventi {#events}

`kinds` elenca gli eventi che inviano un avviso. Accetta membri di
`AlertKind` oppure i loro valori:

| Tipo | Quando |
|---|---|
| `ban_escalated` | Un ban temporaneo è diventato permanente ([escalation](how-it-works.md#bans)). |
| `temporary_ban` | Un visitatore sottoposto a una sfida è stato bannato temporaneamente; frequente su un sito trafficato. |
| `manual_ban` | `BanIp` ha bannato un indirizzo. |
| `honeypot_ban` | Un client ha richiesto un [URL esca](honeypot.md) ed è stato bannato. |
| `probe_ban` | Un client ha continuato a sondare [percorsi cercati dagli scanner](scanner-probes.md) ed è stato bannato; frequente su qualsiasi sito pubblico. |
| `stage_ban` | Una [tua fase personalizzata](extending.md#asking-for-a-ban) ha negato un visitatore e chiesto un ban. |

Il valore predefinito è solo `ban_escalated`. L'impostazione di runtime
`notifications.events` contiene lo stesso elenco, nel caso tu voglia
permettere a un amministratore di modificarlo.

## Come vengono inviati gli avvisi {#how-alerts-are-sent}

- **Durante la richiesta.** `SendBanAlerts` viene eseguito nella
  richiesta che ha causato il ban e non solleva mai eccezioni al suo
  interno: un canale che fallisce non ferma gli altri, e l'errore va al
  callable `report`, `(exception, channel) -> None` (per impostazione
  predefinita il logger `shieldon.alerts`). Registra
  `AlertLog.describe(exception)`, che non riporta mai un URL o un token,
  anziché l'eccezione stessa. Nulla viene ritentato.
- **Protezione dal flood.** Con un `AlertThrottle`, parte un avviso di
  ciascun tipo per finestra, 10 minuti per impostazione predefinita. I ban
  successivi vengono conteggiati e, una volta chiusa la finestra, un unico
  riepilogo indica quanti ce ne sono stati ("example.com: 37 more
  temporary bans during this period"). Il riepilogo parte con il primo
  avviso di una finestra successiva; per inviarlo anche quando non segue
  alcun ban, chiama `alerts.flush()` da un job pianificato almeno una
  volta per finestra, con `alerts` costruito allo stesso modo (stesso
  store, `window`, `scope` e `kinds`). Le finestre seguono l'orologio
  (10:00, 10:10, ...), non il primo ban. Il conteggio risiede nello store
  dei contatori, così ogni worker e ogni server che lo condivide condivide
  anche il limite.
- **Attesa.** Con il throttle, un ban invia al massimo due messaggi per
  canale, quindi la richiesta che lo ha causato attende nel caso peggiore
  circa 2 x canali x il timeout del client. Mantieni il timeout breve,
  oppure invia gli avvisi dopo la risposta (vedi sotto).
- **Segreti.** Gli URL dei webhook e il token del bot non compaiono mai in
  ciò che i mittenti sollevano o segnalano, né nel loro `repr()`, e il
  pickling li rifiuta: i mittenti li conservano in un
  `shieldon.alerts.secret.Secret`.
- **Impostazioni controllate all'avvio.** Il costruttore di un mittente
  solleva `InvalidAlertSetting` (un `ValueError` il cui `key` indica
  l'impostazione) quando il suo URL, token o chat id non è valido.
  `AlertChannels.from_settings()` la intercetta: il canale viene
  tralasciato, l'errore va al suo callable `report` e gli altri canali
  proseguono. `AlertComposer`, `AlertThrottle` e `SendBanAlerts` la
  sollevano per un valore fuori dai limiti, di proposito, così un errore
  di battitura non viene mai sostituito silenziosamente: costruiscili una
  volta sola, all'avvio.
- **Testo.** `AlertComposer` scrive i messaggi in inglese, con il nome e
  il fuso orario del tuo sito; passa `messages=` per formularli in
  un'altra lingua (`AlertComposer.MESSAGES` elenca tutte le chiavi), e
  `plural=` per una lingua con più di due forme plurali. Sono ovunque in
  testo semplice.

## Inviare gli avvisi dopo la risposta {#sending-alerts-after-the-response}

Per evitare del tutto che il visitatore attenda i canali, trattieni gli
eventi di ban con `DeferredAlerts` e invia i relativi avvisi una volta
inviata la risposta:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` invia una sola volta gli avvisi di tutti gli eventi trattenuti
fino a quel momento, da qualsiasi thread. Il worker che lo chiama resta
occupato finché non sono stati inviati.

## Telegram {#telegram}

Crea un bot con @BotFather, aggiungilo al gruppo o al canale (oppure
avvia una chat con esso) e usa l'ID numerico della chat (`-100...` per
gruppi e canali) o il `@name` di un canale pubblico. `telegram_api_base`
punta al tuo eventuale server Bot API. Telegram non permette di inviare
un messaggio senza notificare gli utenti menzionati, quindi un `@username` nel nome del tuo
sito notifica quel membro; Discord non notifica nessuno.

## Altri canali {#other-channels}

Un canale è qualsiasi oggetto con `send(alert)` (il contratto
`AlertSender`); per aggiungerne uno, costruisci tu stesso i canali:

```python
from shieldon.alerts.alert import Alert
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender


class LogSender:
    """Writes each alert to the application's log."""

    def send(self, alert: Alert) -> None:
        print(alert.subject, alert.intro, dict(alert.details))


channels = AlertChannels(
    {
        "log": LogSender(),
        "slack": SlackWebhookSender(poster, "https://hooks.slack.com/services/T000/B000/XXXX"),
    }
)
```

Per tutto il resto, ogni ban emette un evento che puoi ascoltare;
consulta [Eventi](actions.md#events) e l'esempio [fail2ban](fail2ban.md).

## Vedi anche {#see-also}

- [Ban, consensi e pulizia](actions.md#events): gli eventi.
- [Esecuzione su più server](several-servers.md): lo store dei contatori
  condiviso in cui conta il throttle.
