# Sondes de scanners

[Toute la documentation](README.md)

Les scanners de vulnérabilités testent les mêmes chemins sur tous les
sites : `/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`,
`/backup.sql`, `/vendor/phpunit/.../eval-stdin.php`, ou encore le nom d'un
web shell. L'étape `ProbeRule` refuse ces requêtes et bannit un client qui
insiste. Cette page couvre le bannissement, le catalogue de chemins, la
manière de choisir les groupes et d'écrire des motifs, et la raison pour
laquelle vos propres routes l'emportent toujours.

## Ce qu'elle fait {#what-it-does}

`ProbeRule` refuse une requête vers un chemin de sonde, quelle que soit la
méthode, avec le motif `scan_probe`, et bannit le client dès qu'il a
effectué `ban_after` requêtes de ce type dans un intervalle de
`ban_window` secondes (3 en 10 minutes par défaut) pendant `ban_seconds`
(un jour ; `None` pour un bannissement définitif, ce qui le pousse
également vers les [pare-feux en périphérie](edge-firewalls.md)). Chaque
sonde est refusée dans tous les cas : le seuil épargne seulement une
personne qui aurait suivi un lien périmé, là où un scanner en essaie des
dizaines.

- Le compteur est conservé dans le stockage de compteurs que vous passez à
  `RequestedBans` ; il est donc partagé entre vos serveurs lorsque ce
  stockage l'est. Sans stockage de compteurs, `RequestedBans` bannit dès
  la première sonde.
- Il additionne la fenêtre en cours et la précédente, afin qu'un scanner
  qui espace ses sondes à la limite de la fenêtre soit tout de même
  comptabilisé.
- Il compte un client IPv6 par son réseau (`ipv6_prefix`, /64 par défaut),
  comme le fait le filtre de fréquence ; chaque adresse interceptée par le
  compteur est bannie.
- Le bannissement fait l'objet d'une [alerte](alerts.md) `probe_ban` ;
  excluez-la des `kinds` des alertes sur un site public, car les sondes
  font partie du bruit de fond de tout site public.

Le middleware voit chaque requête : chaque sonde atteint donc l'étape,
quelles que soient vos routes.

![Comment une sonde de scanner atteint le pare-feu : le middleware voit chaque requête avant votre routeur ; l'étape des sondes de scanners compare le chemin au catalogue, laisse passer un chemin que sert votre application (AppRoutes) et refuse les autres avec une 403 journalisée sous scan_probe, en bannissant l'adresse pour un jour à la troisième sonde en 10 minutes.](../../images/probes.svg)

## Le catalogue {#the-catalogue}

Les chemins sont organisés par groupes, maintenus dans
`shieldon.probes.default_catalogue.DefaultCatalogue` et mis à jour avec le
paquet :

| Groupe | Exemples |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, à n'importe quelle profondeur |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (pas `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` à n'importe quelle profondeur ; `/pma/`, `/adminer/` depuis la racine |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Chemins Drupal, Joomla, Magento, TYPO3 et autres CMS |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/` ; `/actuator/` depuis la racine |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` et ses archives, `backup.zip`, `site.tar.gz` et autres copies d'éditeurs ; `/backup/`, `/backups/` depuis la racine |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | Chemins de routeurs, passerelles VPN, Exchange, Tomcat, WebLogic et Solr |
| `php_files` | Toute URL en `.php`, `.asp`, `.aspx` ou `.jsp` ; désactivé par défaut |

Un motif constitué d'un mot ordinaire (`backups`, `adminer`, `actuator`)
ne correspond que depuis la racine, de sorte que `/settings/backups` reste
le vôtre. Un site Python ne sert aucun fichier `.php` : activer
`php_files` y est donc généralement sans risque, et intercepte toutes les
sondes PHP que les autres groupes ne nomment pas.

## Choisir les groupes et les motifs {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` renvoie les groupes fournis, sans ceux
désactivés par défaut (`DefaultCatalogue.OFF`, c'est-à-dire `php_files`) ;
passez plutôt les noms à exclure. `ProbeCatalogue` accepte les groupes
dans l'ordre où ils sont essayés, ainsi que les exceptions : des chemins
qui ne sont jamais des sondes, comme ceux que votre serveur web sert sans
l'application, ou servait autrefois (un site qui a quitté WordPress
conserve d'anciens liens vers `/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Construisez le catalogue une seule fois, au démarrage : c'est à ce
moment-là qu'il compile ses motifs. `probes.find(path)` indique quel motif
intercepte un chemin, à la manière du testeur qu'offre le panneau PHP. Il
prend le chemin tel que l'étape le voit, décodé et résolu (`/.env`, et non
`/%2eenv`) ; pour un chemin de requête brut, passez le
`visitor.normalized_path` du visiteur. Les paramètres d'exécution
`probes.disabled_groups`, `probes.enabled_groups`, `probes.patterns`,
`probes.exceptions` et les clés du bannissement contiennent les mêmes
choix, si vous voulez laisser un administrateur les modifier ; consultez
[Configuration](configuration.md#run-time-settings).

## Écrire un motif {#writing-a-pattern}

Un motif s'écrit de la même manière que ceux du catalogue, sans
expression régulière :

| Motif | Correspond à |
|---|---|
| `/wp-login.php` | Ce chemin exact, depuis la racine. |
| `/wp-admin/` | Un `/` final : ce chemin et tout ce qui se trouve dessous. |
| `/*.sql` | `*` représente n'importe quels caractères à l'intérieur d'un seul segment. |
| `**/.env` | Un premier segment `**` correspond à n'importe quelle profondeur : `/.env`, `/api/.env` et `/django/core/.env` tout autant. |

La casse n'est pas prise en compte. Un motif nécessite au moins 3
caractères en dehors de `*` et `/`, et au maximum 8 astérisques, afin
qu'aucun motif ne puisse capturer tous les chemins ; un motif non conforme
lève `InvalidProbePattern`. Un motif ne peut pas terminer un segment par
un point, qu'aucun chemin comparé ne conserve.

Les chemins sont comparés après décodage et résolution, avec `\` lu comme
`/`, chaque segment tronqué à un octet NUL et sans points ni espaces
finaux, de sorte que `/%2eenv`, `//.env`, `/x/../.env`, `/.ENV` et
`/.env.` correspondent tous à `/.env`.

## Une route de votre application l'emporte toujours {#a-route-of-your-app-always-wins}

Un chemin que sert votre application n'est jamais une sonde, quoi que
disent les motifs : une application qui sert `/info.php` le conserve.
Donnez vos routes à `ProbeRule` sous forme d'`AppRoutes`, un objet doté
d'une seule méthode, `answering(visitor)`, qui renvoie la route servant le
chemin du visiteur, ou `None`. `StaticAppRoutes` accepte une liste de
chemins, écrits comme des motifs :

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Ou interrogez le routeur de votre framework. Un `AppRoutes` ne doit pas
lever d'exception, et ne doit pas compter une route qui répond à
n'importe quoi (une route fourre-tout comme `/<path:anything>`, une route
de repli) : celles-ci rendraient chaque chemin vôtre.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

L'étape n'interroge le routeur que pour un chemin intercepté par un motif,
si bien qu'il n'est pas consulté pour les requêtes ordinaires. Sans
`routes`, seules les exceptions indiquent quels chemins sont les vôtres.

### Applications monopages et routes fourre-tout {#single-page-apps-and-catch-all-routes}

Une application monopage, ou une route fourre-tout, envoie chaque chemin
vers un seul gestionnaire, de sorte qu'aucun chemin de sonde n'est jamais
« vôtre », et l'étape refuse chacun d'eux avant que le gestionnaire ne
s'exécute. Si votre front-end route un chemin figurant dans un motif (une
page `/backups`, un écran `/adminer`), ajoutez-le aux exceptions, ou
désactivez son groupe ; `probes.find()` vous indique quel motif intercepte
un chemin.

## Requêtes qui ne bannissent pas {#hits-that-do-not-ban}

Le reste fonctionne comme pour le [pot de miel](honeypot.md#hits-that-do-not-ban) :

- Une adresse interne est refusée mais jamais bannie.
- Un bannissement manuel reste tel quel.
- Un client qui revendique l'agent utilisateur d'un robot de confiance
  (l'un des `crawlers` que vous passez) sans être vérifié est banni
  pendant 10 minutes au maximum.
- Une requête de navigateur émise pour un autre site (une balise `<img>`
  sur la page de quelqu'un pointant vers `/.env`) est refusée mais non
  bannie, à moins de passer `ban_cross_site=True` ; consultez
  [Bannir les requêtes destinées à d'autres sites](cross-site-bans.md)
  pour savoir ce que cette option intercepte et ce qu'elle n'intercepte
  pas.

Conservez l'étape en dessous de la règle IP, des règles stockées et des
robots de confiance ; autorisez vos propres scanners de sécurité avant de
les pointer vers le site. Une page mise en cache devant l'application (un
CDN, un fichier statique servi par le serveur web) n'atteint jamais
Python ; il en va de même pour une sonde à laquelle le serveur web répond
lui-même, comme `/.git/config` sous une règle qui refuse les fichiers
commençant par un point.

## Voir aussi {#see-also}

- [Pot de miel](honeypot.md).
- [Bannir les requêtes destinées à d'autres sites](cross-site-bans.md).
- [Composants de règles](rule-components.md#try-a-request) : tester un
  chemin sur le pipeline.
