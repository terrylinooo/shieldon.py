# Benachrichtigungen

[Gesamte Dokumentation](README.md)

Shieldon informiert Sie, wenn eine Adresse gesperrt wird: in Slack, auf
Discord oder über Telegram – über den HTTP-Client der Standardbibliothek,
ohne zusätzliches Paket. Diese Seite behandelt das Einrichten der Kanäle,
das Testen, die Auswahl der Ereignisse, den Flood-Schutz, das Versenden
von Benachrichtigungen nach der Antwort und eigene Kanäle.

## Kanäle einrichten {#setting-up-the-channels}

Bewahren Sie die Webhook-URLs und das Bot-Token in Ihrer Konfiguration
oder in Umgebungsvariablen auf und erzeugen Sie daraus die Kanäle.
`AlertChannels.from_settings()` lässt einen Kanal weg, dessen
Einstellungen leer sind oder fehlen:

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

Binden Sie die Benachrichtigungen dann an die Ereignisse der Firewall an:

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

Um die Kanäle zu prüfen, senden Sie eine Testnachricht. `channels.send()`
gibt für jeden Kanal dessen Fehler zurück oder `None`, wenn die Nachricht
zugestellt wurde – mit Angabe, was der Dienst geantwortet hat oder welche
Einstellung fehlerhaft formatiert ist:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Ereignisse {#events}

`kinds` listet die Ereignisse auf, die eine Benachrichtigung auslösen. Es
akzeptiert `AlertKind`-Member oder deren Werte:

| Art | Wann |
|---|---|
| `ban_escalated` | Eine temporäre Sperre wurde dauerhaft ([Eskalation](how-it-works.md#bans)). |
| `temporary_ban` | Ein herausgeforderter Besucher wurde vorübergehend gesperrt; häufig auf einer stark besuchten Website. |
| `manual_ban` | `BanIp` hat eine Adresse gesperrt. |
| `honeypot_ban` | Ein Client hat eine [Lock-URL](honeypot.md) angefordert und wurde gesperrt. |
| `probe_ban` | Ein Client hat wiederholt nach [typischen Scanner-Pfaden](scanner-probes.md) gesucht und wurde gesperrt; häufig auf jeder öffentlichen Website. |
| `stage_ban` | Eine [eigene Stage](extending.md#asking-for-a-ban) hat einen Besucher abgelehnt und eine Sperre angefordert. |

Standardmäßig ist nur `ban_escalated` aktiv. Die Laufzeiteinstellung
`notifications.events` enthält dieselbe Liste, falls Sie einem
Administrator erlauben möchten, sie zu ändern.

## Wie Benachrichtigungen gesendet werden {#how-alerts-are-sent}

- **Während der Anfrage.** `SendBanAlerts` läuft in der Anfrage, die die
  Sperre ausgelöst hat, und wirft niemals eine Exception in diese hinein:
  Ein fehlschlagender Kanal hält die anderen nicht auf, und der Fehler geht
  an das Callable `report`, `(exception, channel) -> None` (standardmäßig
  der Logger `shieldon.alerts`). Protokollieren Sie
  `AlertLog.describe(exception)`, das niemals eine URL oder ein Token
  zitiert, statt der Exception selbst. Es gibt keine Wiederholungsversuche.
- **Flood-Schutz.** Mit einem `AlertThrottle` geht pro Ereignisart und
  Zeitfenster eine Benachrichtigung hinaus, standardmäßig alle 10 Minuten.
  Weitere Sperren danach werden gezählt, und nach Ablauf des Fensters
  meldet eine Zusammenfassung, wie viele es waren („example.com: 37 more
  temporary bans during this period“). Die Zusammenfassung wird mit der
  ersten Benachrichtigung eines späteren Fensters versendet; um sie auch
  dann zu senden, wenn keine weitere Sperre folgt, rufen Sie mindestens
  einmal pro Fenster `alerts.flush()` aus einem geplanten Job auf, wobei
  `alerts` auf dieselbe Weise erzeugt sein muss (derselbe Speicher,
  dieselben `window`, `scope` und `kinds`). Fenster folgen der Uhrzeit
  (10:00, 10:10, …), nicht der ersten Sperre. Der Zähler liegt im
  Zählerspeicher, sodass jeder Worker und jeder Server, der ihn teilt,
  dasselbe Limit teilt.
- **Wartezeit.** Mit der Drosselung sendet eine Sperre höchstens zwei
  Nachrichten pro Kanal, sodass die auslösende Anfrage im schlimmsten Fall
  etwa 2 x Kanäle x Timeout des Clients wartet. Halten Sie den Timeout
  kurz oder senden Sie die Benachrichtigungen nach der Antwort (siehe
  unten).
- **Geheimnisse.** Die Webhook-URLs und das Bot-Token erscheinen weder in
  dem, was die Sender auslösen oder melden, noch in deren `repr()`, und
  Pickling wird verweigert: Die Sender halten sie in einem
  `shieldon.alerts.secret.Secret`.
- **Prüfung der Einstellungen beim Start.** Der Konstruktor eines Senders
  löst `InvalidAlertSetting` aus (ein `ValueError`, dessen `key` die
  Einstellung benennt), wenn URL, Token oder Chat-ID fehlerhaft formatiert
  sind. `AlertChannels.from_settings()` fängt das ab: Der Kanal wird
  weggelassen, der Fehler geht an sein Callable `report`, und die übrigen
  Kanäle arbeiten weiter. `AlertComposer`, `AlertThrottle` und
  `SendBanAlerts` lösen ihn bei einem Wert außerhalb des zulässigen
  Bereichs bewusst aus, damit ein Tippfehler nie stillschweigend ersetzt
  wird: Erzeugen Sie sie einmal, beim Start.
- **Wortlaut.** `AlertComposer` verfasst die Nachrichten auf Englisch, mit
  dem Namen und der Zeitzone Ihrer Website; übergeben Sie `messages=`, um
  sie in einer anderen Sprache zu formulieren (`AlertComposer.MESSAGES`
  listet jeden Schlüssel auf), und `plural=` für eine Sprache mit mehr
  als zwei Pluralformen. Alle Nachrichten sind überall reiner Text.

## Benachrichtigungen nach der Antwort senden {#sending-alerts-after-the-response}

Damit der Besucher überhaupt nicht auf die Kanäle wartet, halten Sie die
Sperrereignisse mit `DeferredAlerts` zurück und senden deren
Benachrichtigungen, sobald die Antwort ausgeliefert ist:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` sendet die Benachrichtigungen aller bis dahin zurückgehaltenen
Ereignisse, von jedem beliebigen Thread aus, genau einmal. Der Worker, der
die Methode aufruft, bleibt beschäftigt, bis sie versendet sind.

## Telegram {#telegram}

Erstellen Sie einen Bot mit @BotFather, fügen Sie ihn zur Gruppe oder zum
Kanal hinzu (oder starten Sie einen Chat mit ihm) und verwenden Sie die
numerische ID des Chats (`-100...` für Gruppen und Kanäle) oder den
`@name` eines öffentlichen Kanals. `telegram_api_base` verweist auf Ihren
eigenen Bot-API-Server. Telegram kann nicht verhindern, dass eine
Nachricht Personen anpingt, sodass ein `@username` im Namen Ihrer Website
dieses Mitglied benachrichtigt; Discord pingt niemanden.

## Andere Kanäle {#other-channels}

Ein Kanal ist jedes Objekt mit `send(alert)` (der Vertrag `AlertSender`);
erzeugen Sie die Kanäle selbst, um einen hinzuzufügen:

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

Für alles Weitere löst jede Sperre ein Ereignis aus, auf das Sie hören
können; siehe [Ereignisse](actions.md#events) und das
[fail2ban](fail2ban.md)-Beispiel.

## Siehe auch {#see-also}

- [Sperren, Freigaben und die Bereinigung](actions.md#events): die
  Ereignisse.
- [Betrieb auf mehreren Servern](several-servers.md): der gemeinsame
  Zählerspeicher, in dem die Drosselung zählt.
