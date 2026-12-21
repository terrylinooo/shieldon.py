# Bannissements, autorisations et nettoyage

[Toute la documentation](README.md)

Ce que fait un administrateur (bannir une adresse, lever un bannissement, en
autoriser une, purger ce qui a expiré) est une *action* : une petite classe
que vous construisez une fois avec ses stockages et que vous appelez avec les
valeurs de la requête. Les actions émettent un événement pour chaque
modification, si bien que les [alertes](alerts.md), les journaux et la
[synchronisation en périphérie](edge-firewalls.md) suivent. Cette page couvre les
bannissements et les autorisations, la lecture des règles stockées et des
journaux, ainsi que le nettoyage. Le paquet PHP propose la même chose via son
panneau d'administration, ses commandes Artisan et son API REST ; ici, vous les
appelez depuis vos propres vues d'administration, vos scripts ou un shell.

## Bannissements et autorisations {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- Un bannissement remplace toute règle que l'adresse avait, autorisation
  comprise, et inversement. `UnbanIp` ne touche pas à une autorisation, ni
  `RevokeAllow` à un bannissement.
- Chacune lève `ValueError` pour une adresse invalide, ou pour une durée en
  dehors de l'intervalle allant d'une seconde à cent ans (omettez-la pour un
  bannissement définitif).
- Un bannissement manuel est refusé, sans défi : un CAPTCHA ne peut pas le
  lever. Il est poussé vers les [pare-feux en périphérie](edge-firewalls.md), avec ou
  sans expiration.
- Après `UnbanIp`, les filtres peuvent encore soumettre l'adresse à un défi
  pour ce qu'ils ont compté ; `ResetCounters` réinitialise ces compteurs.
- `KeepOffEdge(update)(["198.51.100.7"])` ajoute des adresses à
  `edge.never_block`, de sorte que la prochaine synchronisation en périphérie les
  retire de chaque fournisseur tandis que le pare-feu continue de les bannir.
- `ArrangePipeline` enregistre un nouvel ordre des étapes ; voir
  [Composants de règles](rule-components.md#changing-the-order-at-run-time).

## Les règles stockées {#the-stored-rules}

Le dépôt de règles liste ce qu'il contient, pour une page d'administration de
votre cru :

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Journaliser les requêtes bloquées {#logging-blocked-requests}

Shieldon n'écrit aucun journal de lui-même : le `Firewall` émet
`VisitorBlocked` pour chaque requête bloquée, et c'est vous qui décidez où il
va. Pour conserver les journaux que conserve le paquet PHP, dans la même table,
ajoutez une `LogEntry` à un `SqlLogRepository` :

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

L'écouteur s'exécute pendant la requête. Lors d'une attaque, cela représente
une écriture par requête bloquée ; pour la sortir du chemin de la requête,
confiez plutôt l'événement à une file d'attente ou à un thread de votre cru.

## Le nettoyage {#the-clean-up}

Planifiez-le sur un seul serveur, jamais sur le chemin de la requête :

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` conserve toutes les entrées de journal ; sinon, la valeur va
de 1 à 36 500. L'action émet `ExpiredPruned`. Avec plusieurs serveurs,
exécutez-la sur un seul, ou entourez-la d'un verrou de votre cru ; consultez
[Fonctionnement sur plusieurs serveurs](several-servers.md).

## Événements {#events}

Chaque action émet son événement via le distributeur d'événements que vous lui donnez :

| Événement | Quand |
|---|---|
| `VisitorBlocked` | Le pare-feu a bloqué une requête (tout verdict sauf l'autorisation). |
| `IpBanned` | Une adresse a été bannie : par `BanIp` (`manual` vaut true), par un bannissement temporaire ou par un bannissement demandé par une étape. |
| `BanEscalated` | Un bannissement temporaire est devenu définitif ([escalade](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Un visiteur a résolu le CAPTCHA (`ban_lifted` indique si un bannissement a été levé). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` a enregistré ou oublié des paramètres. |
| `EdgeSynced` | `SyncEdge` s'est exécuté. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` accepte des tables
associant des classes d'événements à des écouteurs, et exécute ceux-ci dans
l'ordre. N'importe quel objet doté de `dispatch(event)` peut le remplacer,
comme un adaptateur vers les signaux de votre framework.

## Voir aussi {#see-also}

- [Alertes](alerts.md) : les écouteurs qui envoient les alertes de
  bannissement.
- [fail2ban](fail2ban.md) : un écouteur qui écrit les bannissements définitifs
  dans un journal.
- [Stockage](storage.md).
