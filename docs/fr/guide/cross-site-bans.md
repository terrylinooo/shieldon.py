# Bannir les requêtes effectuées pour d'autres sites

[Toute la documentation](README.md)

Le [pot de miel](honeypot.md) et les [sondes de scanners](scanner-probes.md)
bannissent un client lorsqu'il demande une URL qu'aucun visiteur de votre site
ne sollicite. Cette page explique pourquoi une requête effectuée par un
navigateur pour un autre site est refusée mais n'entraîne pas de bannissement
par défaut, ce que l'interrupteur permettant de bannir également ces requêtes
intercepte, et quel en est le coût.

## Le risque {#the-risk}

Ces deux types d'URL sont publics, si bien que n'importe qui peut en placer une
dans une page : un `<img src="https://your-site/.env">` sur un forum force le
navigateur de chaque lecteur à la demander, depuis l'adresse du lecteur.
Bannir ces requêtes permettrait à n'importe quelle page de faire bannir vos
visiteurs.

## Ce que les navigateurs envoient {#what-browsers-send}

Les navigateurs indiquent la provenance d'une requête dans `Sec-Fetch-Site` :

| Valeur | Requête |
|---|---|
| `same-origin` | Depuis vos propres pages. |
| `none` | Une adresse saisie manuellement ou un marque-page. |
| `same-site` | Depuis une autre origine du même site (un sous-domaine frère). |
| `cross-site` | Depuis n'importe quel autre site. |

Par défaut, une requête effectuée pour un autre site ou une autre origine
(`cross-site` ou `same-site`) est refusée, mais ne bannit personne. Chaque
étape dispose d'un interrupteur pour bannir également ces requêtes, tous deux
désactivés par défaut :

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Les paramètres d'exécution `honeypot.ban_cross_site` et
`probes.ban_cross_site` contiennent les mêmes interrupteurs ; voir
[Configuration](configuration.md#run-time-settings).

## L'interrupteur {#the-switch}

- **Désactivé** (par défaut) : personne ne peut faire bannir vos visiteurs en
  intégrant l'URL. L'en-tête reste toutefois déclaratif côté client : un
  scanner qui envoie `Sec-Fetch-Site: cross-site` à chaque requête est refusé
  à chaque fois sans jamais être banni.
- **Activé** : ces scanners sont bannis, tout comme n'importe quel visiteur dont
  le navigateur a été amené par une page à demander l'URL (une image, un ping
  de lien, un préchargement, un lien suivi), sur n'importe quel site, tant que
  cette page reste en ligne.

L'interrupteur n'intercepte qu'un scanner naïf qui forge `cross-site`. Un
scanner qui envoie ce qu'envoie une adresse saisie manuellement
(`Sec-Fetch-Site: none` avec `Sec-Fetch-Dest: document`) est refusé à chaque
fois mais n'est jamais banni, quel que soit l'état de l'interrupteur : une
personne qui colle l'URL envoie les mêmes en-têtes.

## Pourquoi il existe deux interrupteurs {#why-there-are-two-switches}

Les interrupteurs sont distincts parce que les enjeux le sont aussi. Un chemin
de sonde est connu de tous, donc n'importe quelle page peut en intégrer un. Un
piège de pot de miel est caché dans vos scripts, et une page doit d'abord lire
votre bundle pour en trouver un ; activer l'interrupteur du pot de miel coûte
donc moins cher. Laissez l'interrupteur des sondes désactivé, à moins que de
tels scanners ne vous posent plus de problèmes que ce risque.

Un navigateur trop ancien pour envoyer `Sec-Fetch-*` (Safari avant 2023) est
banni dans les deux cas, comme un scanner.

## Voir aussi {#see-also}

- [Pot de miel](honeypot.md#hits-that-do-not-ban) : les autres accès que le pot
  de miel refuse sans bannissement.
- [Sondes de scanners](scanner-probes.md#hits-that-do-not-ban).
