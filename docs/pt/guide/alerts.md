# Alertas

[Toda a documentação](README.md)

O Shieldon avisa quando bane um endereço: no Slack, no Discord ou no Telegram,
pelo cliente HTTP da biblioteca padrão, sem nenhum pacote extra. Esta página
aborda a configuração dos canais, como testá-los, a escolha dos eventos, a
proteção contra enxurrada de alertas, o envio de alertas depois da resposta e
canais próprios.

## Configuração dos canais {#setting-up-the-channels}

Mantenha as URLs de webhook e o token do bot na sua configuração ou no
ambiente e construa os canais a partir delas. `AlertChannels.from_settings()`
deixa de fora um canal cujas configurações estejam vazias ou ausentes:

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

Em seguida, conecte os alertas aos eventos do firewall:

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

Para verificar os canais, envie uma mensagem de teste. `channels.send()`
retorna a falha de cada canal, ou `None` quando a mensagem foi entregue,
informando o que o serviço respondeu ou qual configuração está malformada:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Eventos {#events}

`kinds` lista os eventos que enviam um alerta. Aceita membros de `AlertKind`
ou os valores deles:

| Tipo | Quando |
|---|---|
| `ban_escalated` | Um banimento temporário se tornou permanente ([escalonamento](how-it-works.md#bans)). |
| `temporary_ban` | Um visitante desafiado foi banido por um tempo; frequente em um site movimentado. |
| `manual_ban` | `BanIp` baniu um endereço. |
| `honeypot_ban` | Um cliente requisitou uma [URL chamariz](honeypot.md) e foi banido. |
| `probe_ban` | Um cliente insistiu em sondar [caminhos que scanners tentam](scanner-probes.md) e foi banido; frequente em qualquer site público. |
| `stage_ban` | Um [estágio próprio](extending.md#asking-for-a-ban) negou um visitante e solicitou um banimento. |

O padrão é apenas `ban_escalated`. A configuração em tempo de execução
`notifications.events` contém a mesma lista, caso você queira permitir que um
administrador a altere.

## Como os alertas são enviados {#how-alerts-are-sent}

- **Durante a requisição.** O `SendBanAlerts` é executado na requisição que
  causou o banimento e nunca lança exceções nela: um canal que falha não
  impede os demais, e a falha vai para o callable `report`,
  `(exception, channel) -> None` (o logger `shieldon.alerts` por padrão).
  Registre `AlertLog.describe(exception)`, que nunca cita uma URL nem um
  token, em vez da própria exceção. Nada é reenviado.
- **Proteção contra enxurrada.** Com um `AlertThrottle`, sai um alerta de cada
  tipo por janela, 10 minutos por padrão. Os banimentos seguintes são
  contados e, quando a janela termina, um resumo informa quantos foram
  ("example.com: 37 more temporary bans during this period"). O resumo sai
  junto com o primeiro alerta de uma janela posterior; para enviá-lo mesmo
  quando nenhum banimento vier depois, chame `alerts.flush()` a partir de um
  job agendado pelo menos uma vez por janela, com `alerts` construído da
  mesma forma (o mesmo armazenamento, `window`, `scope` e `kinds`). As
  janelas seguem o relógio (10:00, 10:10, ...), não o primeiro banimento. A
  contagem fica no armazenamento de contadores, então todo worker e servidor
  que o compartilha compartilha o limite.
- **Espera.** Com o limitador, um banimento envia no máximo duas mensagens por
  canal, então a requisição que o causou espera, no pior caso, cerca de 2 x
  canais x o timeout do cliente. Mantenha o timeout curto ou envie os alertas
  depois da resposta (abaixo).
- **Segredos.** As URLs de webhook e o token do bot nunca aparecem no que os
  senders lançam ou reportam, nem no `repr()` deles, e a serialização com
  pickle os recusa: os senders os guardam em um
  `shieldon.alerts.secret.Secret`.
- **Configurações verificadas na inicialização.** O construtor de um sender
  lança `InvalidAlertSetting` (um `ValueError` cujo `key` identifica a
  configuração) quando a URL, o token ou o chat id dele estão malformados.
  `AlertChannels.from_settings()` captura essa exceção: o canal fica de fora,
  o erro vai para o callable `report` dele, e os outros canais continuam
  funcionando. `AlertComposer`, `AlertThrottle` e `SendBanAlerts` a lançam
  para um valor fora dos limites, de propósito, para que um erro de digitação
  nunca seja substituído silenciosamente: construa-os uma única vez, na
  inicialização.
- **Redação.** O `AlertComposer` escreve as mensagens em inglês, com o nome e
  o fuso horário do seu site; passe `messages=` para redigi-las em outro
  idioma (`AlertComposer.MESSAGES` lista todas as chaves) e `plural=` para um
  idioma com mais de duas formas de plural. Elas são texto simples em todos os
  canais.

## Envio de alertas depois da resposta {#sending-alerts-after-the-response}

Para que o visitante não espere pelos canais de forma alguma, retenha os
eventos de banimento com `DeferredAlerts` e envie os alertas deles depois que
a resposta tiver saído:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` envia, uma única vez e a partir de qualquer thread, os alertas de
todos os eventos retidos até o momento. O worker que o chama fica ocupado até
que eles sejam enviados.

## Telegram {#telegram}

Crie um bot com o @BotFather, adicione-o ao grupo ou canal (ou inicie uma
conversa com ele) e use o id numérico do chat (`-100...` para grupos e
canais) ou o `@name` de um canal público. `telegram_api_base` aponta para o
seu próprio servidor da Bot API. O Telegram não consegue impedir que uma
mensagem notifique alguém, então um `@username` no nome do seu site notifica
esse membro; o Discord não notifica ninguém.

## Outros canais {#other-channels}

Um canal é qualquer objeto com `send(alert)` (o contrato `AlertSender`); para
adicionar um, construa os canais você mesmo:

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

Para qualquer outra coisa, todo banimento dispara um evento que você pode
escutar; veja [Eventos](actions.md#events) e o exemplo do
[fail2ban](fail2ban.md).

## Veja também {#see-also}

- [Banimentos, permissões e a limpeza](actions.md#events): os eventos.
- [Execução em vários servidores](several-servers.md): o armazenamento de
  contadores compartilhado em que o limitador faz suas contagens.
