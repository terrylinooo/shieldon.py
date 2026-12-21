# Alertes

[Toute la documentation](README.md)

Shieldon vous prévient lorsqu'il bannit une adresse : sur Slack, sur Discord ou
sur Telegram, via le client HTTP de la bibliothèque standard, sans aucun paquet
supplémentaire. Cette page couvre la configuration des canaux, leur test, le
choix des événements, la protection contre la saturation, l'envoi des alertes
après la réponse et vos propres canaux.

## Configurer les canaux {#setting-up-the-channels}

Conservez les URL de webhook et le jeton du bot dans votre configuration ou
dans l'environnement, et construisez les canaux à partir de ceux-ci.
`AlertChannels.from_settings()` omet un canal dont les paramètres sont vides ou
absents :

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

Branchez ensuite les alertes sur les événements du pare-feu :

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

Pour vérifier les canaux, envoyez un message de test. `channels.send()` renvoie
l'échec de chaque canal, ou `None` lorsque le message a été livré, en indiquant
ce que le service a répondu ou quel paramètre est mal formé :

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Événements {#events}

`kinds` répertorie les événements qui déclenchent une alerte. Il accepte des
membres de `AlertKind` ou leurs valeurs :

| Type | Quand |
|---|---|
| `ban_escalated` | Un bannissement temporaire est devenu définitif ([escalade](how-it-works.md#bans)). |
| `temporary_ban` | Un visiteur soumis à un défi a été banni temporairement ; fréquent sur un site très fréquenté. |
| `manual_ban` | `BanIp` a banni une adresse. |
| `honeypot_ban` | Un client a demandé une [URL leurre](honeypot.md) et a été banni. |
| `probe_ban` | Un client a continué à sonder des [chemins testés par des scanners](scanner-probes.md) et a été banni ; fréquent sur tout site public. |
| `stage_ban` | Une de [vos propres étapes](extending.md#asking-for-a-ban) a refusé un visiteur et demandé un bannissement. |

La valeur par défaut est `ban_escalated` seul. Le paramètre d'exécution
`notifications.events` contient la même liste, si vous souhaitez permettre à un
administrateur de la modifier.

## Comment les alertes sont envoyées {#how-alerts-are-sent}

- **Pendant la requête.** `SendBanAlerts` s'exécute dans la requête qui a
  provoqué le bannissement, et n'y lève jamais d'exception : un canal en échec
  n'arrête pas les autres, et l'échec est transmis à l'appelable `report`,
  `(exception, channel) -> None` (le logger `shieldon.alerts` par défaut).
  Journalisez `AlertLog.describe(exception)`, qui ne cite jamais d'URL ni de
  jeton, plutôt que l'exception elle-même. Rien n'est réessayé.
- **Protection contre la saturation.** Avec un `AlertThrottle`, une alerte de
  chaque type part par fenêtre, de 10 minutes par défaut. Les bannissements qui
  suivent sont comptés et, une fois la fenêtre écoulée, un seul résumé indique
  combien il y en a eu (« example.com: 37 more temporary bans during this
  period »). Le résumé part avec la première alerte d'une fenêtre ultérieure ;
  pour l'envoyer même lorsqu'aucun bannissement ne suit, appelez
  `alerts.flush()` depuis une tâche planifiée au moins une fois par fenêtre,
  avec un `alerts` construit de la même manière (même stockage, mêmes `window`,
  `scope` et `kinds`). Les fenêtres suivent l'horloge (10:00, 10:10, ...), et
  non le premier bannissement. Le compteur réside dans le stockage de compteurs,
  donc chaque worker et chaque serveur qui le partage partage aussi cette
  limite.
- **Attente.** Avec la limitation, un bannissement envoie au plus deux messages
  par canal, de sorte que la requête qui l'a provoqué attend au pire environ
  2 x canaux x le délai d'expiration du client. Gardez ce délai court, ou
  envoyez les alertes après la réponse (ci-dessous).
- **Secrets.** Les URL de webhook et le jeton du bot n'apparaissent jamais dans
  ce que les expéditeurs lèvent ou signalent, ni dans leur `repr()`, et la
  sérialisation pickle les refuse : les expéditeurs les conservent dans un
  `shieldon.alerts.secret.Secret`.
- **Paramètres vérifiés au démarrage.** Le constructeur d'un expéditeur lève
  `InvalidAlertSetting` (une `ValueError` dont `key` nomme le paramètre)
  lorsque son URL, son jeton ou son identifiant de discussion est mal formé.
  `AlertChannels.from_settings()` l'intercepte : le canal est omis, l'erreur
  est transmise à son appelable `report`, et les autres canaux continuent.
  `AlertComposer`, `AlertThrottle` et `SendBanAlerts` la lèvent volontairement
  pour une valeur hors limites, afin qu'une faute de frappe ne soit jamais
  remplacée en silence : construisez-les une fois, au démarrage.
- **Formulation.** `AlertComposer` rédige les messages en anglais, avec le nom
  et le fuseau horaire de votre site ; passez `messages=` pour les formuler dans
  une autre langue (`AlertComposer.MESSAGES` répertorie toutes les clés), et
  `plural=` pour une langue comptant plus de deux formes plurielles. Ils sont en
  texte brut partout.

## Envoyer les alertes après la réponse {#sending-alerts-after-the-response}

Pour que le visiteur n'attende pas du tout les canaux, retenez les événements
de bannissement avec `DeferredAlerts` et envoyez leurs alertes une fois la
réponse partie :

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` envoie, une seule fois, les alertes de tous les événements retenus
jusque-là, depuis n'importe quel thread. Le worker qui l'appelle reste occupé
jusqu'à leur envoi.

## Telegram {#telegram}

Créez un bot avec @BotFather, ajoutez-le au groupe ou au canal (ou démarrez une
discussion avec lui), et utilisez l'identifiant numérique de la discussion
(`-100...` pour les groupes et canaux) ou le `@name` d'un canal public.
`telegram_api_base` pointe vers votre propre serveur Bot API. Telegram ne
permet pas d'empêcher une notification dans un message : un `@username` dans le
nom de votre site notifiera ce membre ; Discord ne notifie personne.

## Autres canaux {#other-channels}

Un canal est n'importe quel objet doté de `send(alert)` (le contrat
`AlertSender`) ; construisez vous-même les canaux pour en ajouter un :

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

Pour tout autre besoin, chaque bannissement émet un événement que vous pouvez
écouter ; consultez [Événements](actions.md#events) et l'exemple
[fail2ban](fail2ban.md).

## Voir aussi {#see-also}

- [Bannissements, autorisations et nettoyage](actions.md#events) : les
  événements.
- [Fonctionnement sur plusieurs serveurs](several-servers.md) : le stockage de
  compteurs partagé dans lequel compte la limitation.
