# Alertas

[Toda la documentación](README.md)

Shieldon le avisa cuando bloquea una dirección: en Slack, en Discord o en
Telegram, mediante el cliente HTTP de la biblioteca estándar, sin ningún
paquete adicional. Esta página cubre la configuración de los canales, su
comprobación, la elección de eventos, la protección frente a avalanchas, el
envío de alertas después de la respuesta y los canales propios.

## Configurar los canales {#setting-up-the-channels}

Guarde las URL de webhook y el token del bot en su configuración o en el
entorno, y construya los canales a partir de ellos.
`AlertChannels.from_settings()` deja fuera un canal cuyos ajustes estén
vacíos o falten:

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

Después, conecte las alertas a los eventos del firewall:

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

Para comprobar los canales, envíe un mensaje de prueba. `channels.send()`
devuelve el fallo de cada canal, o `None` si se entregó, indicando qué
respondió el servicio o qué ajuste está mal formado:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Eventos {#events}

`kinds` enumera los eventos que envían una alerta. Acepta miembros de
`AlertKind` o sus valores:

| Tipo | Cuándo |
|---|---|
| `ban_escalated` | Un bloqueo temporal pasó a ser permanente ([escalada](how-it-works.md#bans)). |
| `temporary_ban` | Un visitante desafiado fue bloqueado temporalmente; frecuente en un sitio con mucho tráfico. |
| `manual_ban` | `BanIp` bloqueó una dirección. |
| `honeypot_ban` | Un cliente solicitó una [URL señuelo](honeypot.md) y fue bloqueado. |
| `probe_ban` | Un cliente insistió en sondear [rutas que prueban los escáneres](scanner-probes.md) y fue bloqueado; frecuente en cualquier sitio público. |
| `stage_ban` | Una [etapa propia](extending.md#asking-for-a-ban) denegó a un visitante y pidió un bloqueo. |

Por defecto solo está `ban_escalated`. El ajuste en tiempo de ejecución
`notifications.events` contiene la misma lista, por si desea que un
administrador pueda cambiarla.

## Cómo se envían las alertas {#how-alerts-are-sent}

- **Durante la petición.** `SendBanAlerts` se ejecuta en la petición que
  causó el bloqueo y nunca le propaga una excepción: un canal que falla no
  detiene a los demás, y el fallo se pasa al callable `report`,
  `(exception, channel) -> None` (por defecto, el logger
  `shieldon.alerts`). Registre `AlertLog.describe(exception)`, que nunca
  cita una URL ni un token, en lugar de la propia excepción. No se
  reintenta nada.
- **Protección frente a avalanchas.** Con un `AlertThrottle`, sale una
  alerta de cada tipo por ventana, de 10 minutos por defecto. Los bloqueos
  posteriores se cuentan y, una vez terminada la ventana, un resumen indica
  cuántos hubo («example.com: 37 more temporary bans during this period»).
  El resumen sale con la primera alerta de una ventana posterior; para
  enviarlo aunque no siga ningún bloqueo, llame a `alerts.flush()` desde
  una tarea programada al menos una vez por ventana, con `alerts`
  construido de la misma forma (el mismo almacén, `window`, `scope` y
  `kinds`). Las ventanas siguen el reloj (10:00, 10:10, ...), no el primer
  bloqueo. El recuento vive en el almacén de contadores, así que todo
  worker y servidor que lo comparta comparte el límite.
- **Espera.** Con la limitación, un bloqueo envía como máximo dos mensajes
  por canal, por lo que la petición que lo causó espera, en el peor caso,
  unas 2 x canales x el timeout del cliente. Mantenga el timeout corto, o
  envíe las alertas después de la respuesta (más abajo).
- **Secretos.** Las URL de webhook y el token del bot nunca aparecen en lo
  que los emisores lanzan o notifican, ni en su `repr()`, y se rechaza
  serializarlos con pickle: los emisores los guardan en un
  `shieldon.alerts.secret.Secret`.
- **Ajustes comprobados al arrancar.** El constructor de un emisor lanza
  `InvalidAlertSetting` (un `ValueError` cuyo `key` nombra el ajuste)
  cuando su URL, su token o su chat id están mal formados.
  `AlertChannels.from_settings()` lo captura: el canal queda fuera, el
  error se pasa a su callable `report` y los demás canales siguen
  funcionando. `AlertComposer`, `AlertThrottle` y `SendBanAlerts` lo lanzan
  ante un valor fuera de rango, a propósito, para que una errata nunca se
  sustituya en silencio: constrúyalos una vez, al arrancar.
- **Redacción.** `AlertComposer` redacta los mensajes en inglés, con el
  nombre y la zona horaria de su sitio; pase `messages=` para redactarlos
  en otro idioma (`AlertComposer.MESSAGES` enumera todas las claves) y
  `plural=` para un idioma con más de dos formas de plural. Son texto plano
  en todas partes.

## Enviar alertas después de la respuesta {#sending-alerts-after-the-response}

Para que el visitante no espere en absoluto a los canales, retenga los
eventos de bloqueo con `DeferredAlerts` y envíe sus alertas una vez que la
respuesta haya salido:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` envía, una sola vez, las alertas de todos los eventos retenidos
hasta ese momento, desde cualquier hilo. El worker que lo llama permanece
ocupado hasta que se envían.

## Telegram {#telegram}

Cree un bot con @BotFather, añádalo al grupo o canal (o inicie un chat con
él) y use el identificador numérico del chat (`-100...` para grupos y
canales) o el `@nombre` de un canal público. `telegram_api_base` apunta a
su propio servidor de Bot API. Telegram no puede evitar que un mensaje
notifique menciones, así que un `@usuario` en el nombre de su sitio avisará
a ese miembro; Discord no notifica a nadie.

## Otros canales {#other-channels}

Un canal es cualquier objeto con `send(alert)` (el contrato
`AlertSender`); construya usted mismo los canales para añadir uno:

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

Para cualquier otra cosa, cada bloqueo emite un evento que puede escuchar;
consulte [Eventos](actions.md#events) y el ejemplo de
[fail2ban](fail2ban.md).

## Véase también {#see-also}

- [Bloqueos, autorizaciones y la limpieza](actions.md#events): los eventos.
- [Ejecución en varios servidores](several-servers.md): el almacén de
  contadores compartido en el que cuenta la limitación.
