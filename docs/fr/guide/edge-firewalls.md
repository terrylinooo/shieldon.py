# Pare-feux en périphérie

[Toute la documentation](README.md)

Shieldon décide qui est banni ; un pare-feu en périphérie (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) peut bloquer ces clients avant qu'ils
n'atteignent le serveur. Cette page explique ce qui est poussé et ce qui ne
l'est jamais, la mise en place de la synchronisation, la configuration et les
limites de chaque fournisseur, ainsi que la lecture de l'adresse réelle du
client derrière une périphérie.

- [Ce qui est poussé](#what-is-pushed)
- [Ce qui n'est jamais poussé](#what-is-never-pushed)
- [Fonctionnement de la synchronisation](#how-the-sync-works)
- [Mise en place](#setting-it-up)
- [Fournisseurs](#providers)
- [L'adresse IP réelle du client derrière une périphérie](#the-real-client-ip-behind-an-edge)

## Ce qui est poussé {#what-is-pushed}

- **Bannissements permanents et bannissements manuels** : tout bannissement
  manuel (avec ou sans expiration), les bannissements temporaires escaladés en
  bannissements permanents, et les bannissements définitifs demandés par une
  étape (ceux du [pot de miel](honeypot.md) ou des
  [sondes de scanners](scanner-probes.md), avec `ban_seconds=None`). Un
  bannissement demandé par une étape avec une expiration n'est pas poussé : il
  provoquerait un va-et-vient dans la liste périphérique et risquerait de
  pousser les bannissements manuels au-delà du plafond.
- **Les bannissements temporaires restent dans l'application.** Le pare-feu
  soumet ces visiteurs à un défi, et la résolution du CAPTCHA lève le
  bannissement, ce qu'un client bloqué à la périphérie ne pourrait jamais faire.
- **Les bannissements manuels d'abord, puis les plus récents, jusqu'à un
  plafond** (`max_entries`, 1 000 par défaut), afin que les bannissements
  automatiques ne prennent jamais la place d'un bannissement manuel. Les
  bannissements plus anciens au-delà du plafond restent dans le pare-feu, qui
  continue de les refuser. Gardez ce plafond dans les limites du fournisseur
  (voir chaque [fournisseur](#providers)).

`DesiredBlocklist.pushes(rule)` sert de test : elle indique si une règle
stockée fait partie de celles que la synchronisation pousse.

## Ce qui n'est jamais poussé {#what-is-never-pushed}

Une entrée n'est jamais poussée lorsqu'elle partage une adresse quelconque avec :

- une plage à usage spécial : espace privé, boucle locale (loopback), lien
  local, CGNAT, documentation, benchmarking, multicast et réservé ;
- `never_block` : les adresses et plages que vous listez, comme les adresses
  du serveur lui-même, ses répartiteurs de charge et le bureau ;
- `allowed` : la liste d'autorisation IP qu'utilise votre `IpRule` ;
- un robot d'indexation vérifié par `TrustedBotRule`, lorsque vous passez son
  `is_verified` comme `is_trusted_bot`.

## Fonctionnement de la synchronisation {#how-the-sync-works}

Chaque exécution lit la liste du fournisseur, la compare aux bannissements qui
devraient s'y trouver et applique la différence, suppressions d'abord, de sorte
que les bannissements levés et expirés quittent la liste, et qu'une exécution
échouée, une panne chez le fournisseur ou une modification manuelle soient
corrigées à l'exécution suivante. Shieldon supprime tout ce qu'il n'y a pas
placé lui-même, donc **donnez à Shieldon une liste dédiée**, bloquée par une
règle WAF. Aucun SDK cloud n'est nécessaire : chaque fournisseur est contacté
via le client HTTP de la bibliothèque standard, les requêtes AWS signées avec
Signature Version 4 et la clé de compte de service Google avec un signataire
RSA intégré. Rien ici ne s'exécute sur le chemin des requêtes, donc une panne
à la périphérie ne ralentit jamais votre site.

## Mise en place {#setting-it-up}

Exécutez la synchronisation depuis cron, par exemple toutes les cinq minutes,
sur un seul serveur, avec le même stockage de règles que votre application :

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` construit un fournisseur pour chaque jeu de
  paramètres complet, et écarte ceux dont les paramètres sont vides ou
  absents. Un fournisseur configuré mais mal formé est écarté et signalé (une
  `InvalidEdgeSetting` nommant la clé fautive, transmise à son callable
  `report` ou au logger `shieldon.edge`), et les autres continuent de se
  synchroniser. Les clés de chaque fournisseur sont listées sous
  [Fournisseurs](#providers).
- `run()` ne lève jamais d'exception pour un fournisseur : chaque résultat
  indique ce qui a changé (`added`, `removed`, `held`, `excluded`, `over_cap`)
  et, en cas d'échec, pourquoi (`error`), avec les identifiants masqués ;
  `summary()` tient sur une ligne.
- N'exécutez qu'une synchronisation à la fois par liste : prenez votre propre
  verrou si deux serveurs peuvent la lancer en même temps.
- Pour qu'un bannissement atteigne la périphérie avant la prochaine
  exécution, lancez aussi la synchronisation après un bannissement, depuis un
  thread ou votre file de tâches, jamais dans la requête.

### Conserver chaque exécution {#keeping-each-run}

`SyncEdge` exécute le même `EdgeSync` et conserve chaque exécution dans un
`EdgeStateRepository` (`SqlEdgeStateRepository`), pour une vérification de
santé ou une page d'administration de votre cru ; il déclenche `EdgeSynced` :

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Une simulation (dry run) ne modifie rien et n'enregistre rien. Les paramètres
d'exécution `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots` et
`edge.providers.<provider>.<field>` (les champs ci-dessous, identifiants
scellés ; voir [Configuration](configuration.md#credentials)) contiennent les
mêmes choix, si vous laissez un administrateur les modifier.

## Fournisseurs {#providers}

Les noms des fournisseurs sont `cloudflare`, `aws`, `google` et `azure`.
Chaque section indique la configuration avec le moindre privilège, les
paramètres que lit `EdgeProviders.from_settings()` et les limites dans
lesquelles maintenir `max_entries`.

### Cloudflare {#cloudflare}

Une **liste IP** au niveau du compte, utilisée par une **règle personnalisée
WAF** sur chaque zone devant bloquer les clients.

1. Créez une liste personnalisée de type IP dans le compte (Manage Account >
   Configurations > Lists), par exemple `shieldon_bans`. Ne l'utilisez pour
   rien d'autre : la synchronisation supprime tout ce qu'elle n'y a pas mis.
2. Ajoutez une règle personnalisée WAF à la zone, expression
   `ip.src in $shieldon_bans`, action Block
   ([utiliser les listes dans les expressions](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Créez un jeton d'API avec l'unique permission **Account Filter Lists Edit**
   pour ce compte.
4. Configurez `cloudflare_api_token`, `cloudflare_account_id` et
   `cloudflare_list_id` (32 caractères hexadécimaux chacun pour les
   identifiants ; l'identifiant de la liste figure dans l'URL de la liste dans
   le tableau de bord).

Limites ([listes personnalisées](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)) :

- Une liste IP accepte des adresses et plages IPv4 de /8 à /32 et des
  adresses et plages IPv6 de /12 à /128 ; les plages plus larges sont
  refusées.
- Éléments sur l'ensemble des listes personnalisées : 10 000 en Free, Pro et
  Business, 500 000 en Enterprise ; une seule liste personnalisée en Free.
  Définissez `max_entries` en dessous de la limite de votre offre diminuée de
  ce que contiennent vos autres listes.
- Au plus 1 000 000 modifications d'éléments, et au plus 30 000 requêtes API
  modifiant des éléments, par période de 12 heures. Chaque lot correspond à
  une requête ; avec le lot par défaut de 1 000 et une exécution toutes les
  cinq minutes, aucune de ces limites n'est approchée.

### AWS WAF {#aws-waf}

Deux **IP sets**, un `IPV4` et un `IPV6` (un IP set ne contient qu'une seule
version d'adresse), chacun référencé par une instruction de référence d'IP set
dans une règle Block de l'ACL web. Un seul fournisseur maintient les deux ;
ne lui donnez qu'un seul ensemble et les bannissements de l'autre version
seront écartés comme non pris en charge.

1. Créez les IP sets dans la Région de l'ACL web (pour CloudFront, portée
   `CLOUDFRONT` dans `us-east-1`), par exemple `shieldon-v4` (IPv4) et
   `shieldon-v6` (IPv6), vides. Ne les utilisez pour rien d'autre.
2. Ajoutez une règle à l'ACL web : correspondance « IP set » sur chaque
   ensemble, action Block (ou une seule règle avec une instruction OR sur les
   deux).
3. Créez une identité IAM pour la synchronisation avec uniquement cette
   politique (les deux ARN figurent sur la page de chaque IP set) :

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Avec `aws_scope` défini sur `CLOUDFRONT`, les ensembles sont globaux, leurs
   ARN s'écrivent donc
   `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Configurez `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` avec `aws_ipv4_set_id`, `aws_ipv6_set_name` avec
   `aws_ipv6_set_id`, et `aws_scope` (`REGIONAL`, par défaut, ou
   `CLOUDFRONT`). Avec des identifiants temporaires, ajoutez aussi
   `aws_session_token` ; ils expirent, donc ce qui exécute la synchronisation
   doit les renouveler.

Les Régions commerciales et GovCloud (`us-gov-*`) sont prises en charge ; les
Régions Chine (`cn-*`) et isolées (`*-iso*-*`) sont refusées en tant
qu'erreur de paramètre `aws_region`. Les adresses sortent en notation CIDR
(`192.0.2.44/32`).

Limites ([quotas AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)) :
10 000 adresses en notation CIDR par IP set (fixe ; le fournisseur refuse
d'en écrire davantage, gardez donc `max_entries` dans la limite de 10 000 par
version) ; 100 IP sets par compte et Région par défaut ; un appel par seconde
vers une action Update et cinq par seconde vers une action Get, par compte et
Région, ce que le lot de 10 000 permet de respecter largement à chaque
exécution.

### Google Cloud Armor {#google-cloud-armor}

Une règle de politique de sécurité Cloud Armor ne contient que dix plages, les
bannissements vont donc dans des **groupes d'adresses** Network Security
référencés par une règle deny. Un groupe est IPv4 ou IPv6, fixé à la
création, tout comme sa capacité, le fournisseur en gère donc deux, un par
version (l'un ou l'autre peut être omis). Les groupes d'adresses nécessitent
**Cloud Armor Enterprise** et fonctionnent uniquement avec des politiques de
sécurité backend globales.

1. Activez l'API Network Security (`networksecurity.googleapis.com`).
2. Créez les groupes, par exemple :

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Ajoutez une règle deny à la politique de sécurité backend, expression
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Créez un compte de service et une clé JSON pour celui-ci, puis
   accordez-lui, sur le projet, un rôle personnalisé disposant uniquement de
   `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` et
   `networksecurity.operations.get`. Le rôle prédéfini Compute Network Admin
   fonctionne aussi, mais accorde bien plus de droits.
5. Configurez `google_credentials` (la clé JSON elle-même, ou le chemin du
   fichier la contenant, lisible uniquement par la synchronisation),
   `google_ipv4_group` et/ou `google_ipv6_group`, et éventuellement
   `google_project_id` (le `project_id` de la clé par défaut) et
   `google_location` (`global`).

Limites ([quotas](https://docs.cloud.google.com/armor/quotas)) : un groupe
contient jusqu'à la capacité définie à sa création, au plus 150 000 plages
IPv4 ou 50 000 plages IPv6 ; un appel modifie au plus 50 000 plages IPv4 ou
20 000 plages IPv6. Maintenez `max_entries` dans la capacité des groupes ;
au-delà, Google refuse la modification et le résultat l'indique.

### Azure WAF {#azure-waf}

Des règles personnalisées avec une condition `IPMatch` dans une politique WAF
**Front Door** ou **Application Gateway**. Le fournisseur possède les règles
nommées `{prefix}1`, `{prefix}2`, ... (`ShieldonBans1`, ... par défaut) avec
les priorités à partir de `azure_first_priority` (90 à 99 par défaut), et
laisse toutes les autres règles et tous les autres paramètres de la politique
tels qu'il les lit. Une règle contient au plus 600 plages, les bannissements
sont donc répartis sur autant de règles que nécessaire, jusqu'à
`azure_max_rules` (10 par défaut).

1. Créez (ou choisissez) la politique WAF associée au point de terminaison
   Front Door ou à l'Application Gateway. Laissez libres les priorités
   `azure_first_priority` à `azure_first_priority + azure_max_rules - 1` : la
   synchronisation refuse de s'exécuter si une autre règle occupe l'une
   d'elles.
2. Enregistrez une application dans Entra ID, créez un secret client pour
   elle, et attribuez à son principal de service, sur la politique
   uniquement, un rôle personnalisé avec :
   - Front Door : `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     et `/write` ;
   - Application Gateway : `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     et `/write`.
3. Configurez `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, par défaut, ou
   `application_gateway`), et éventuellement `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable` et `azure_ipv6` (ci-dessous).

L'adresse comparée par une règle :

- Front Door dispose de `SocketAddr`, l'adresse qui s'est connectée à Front
  Door, et de `RemoteAddr`, l'adresse client d'origine, provenant
  généralement de `X-Forwarded-For`, que le client peut écrire. Le
  fournisseur utilise `SocketAddr` par défaut, qu'un client banni ne peut pas
  modifier. `azure_match_variable` doit correspondre à l'en-tête dans lequel
  Shieldon lit l'IP du client : avec `SocketAddr`, lisez `X-Azure-SocketIP`
  (ce que lit `VisitorFactory.for_edge(TrustedEdge.AZURE)`), jamais
  `X-Azure-ClientIP`, sinon Shieldon bannirait une adresse écrite par le
  client tandis que la règle périphérique en comparerait une autre. Utilisez
  `RemoteAddr` uniquement lorsqu'un proxy de confiance se trouve devant Front
  Door et que Shieldon lit l'adresse qu'il transmet.
- Les règles Application Gateway comparent `RemoteAddr`, l'adresse de la
  connexion, et leur `IPMatch` n'accepte que l'IPv4 ; les bannissements IPv6
  sont écartés comme non pris en charge.
- La documentation Front Door ne précise pas si `IPMatch` accepte l'IPv6, les
  bannissements IPv6 y sont donc également écartés à moins que `azure_ipv6`
  ne soit activé ; testez-le sur votre politique avant de l'activer, car une
  écriture refusée bloque également les bannissements IPv4.

Limites : 100 règles personnalisées par politique pour les deux, partagées
avec vos propres règles ; 600 plages IP par règle personnalisée (Front Door)
et 540 par condition de correspondance sur Application Gateway (600 avec
CRS 3.2 ou DRS). `azure_values_per_rule` vaut 600 sur Front Door et 540 sur
Application Gateway par défaut (au plus 600), et les priorités Application
Gateway vont de 1 à 100. Le fournisseur refuse d'écrire plus de
`azure_max_rules` x `azure_values_per_rule` entrées (6 000 ou 5 400 par
défaut) ; maintenez `max_entries` dans cette limite.

## L'adresse IP réelle du client derrière une périphérie {#the-real-client-ip-behind-an-edge}

Derrière une périphérie, la connexion provient de la périphérie : chaque
bannissement tomberait sur son adresse. Construisez les visiteurs avec
`VisitorFactory.for_edge()` et passez la fabrique au middleware. Shieldon lit
alors l'adresse client depuis l'en-tête de la périphérie, uniquement lorsque
la connexion provient des plages publiées de cette périphérie (ou des
`proxies` que vous listez, comme votre propre répartiteur de charge entre la
périphérie et le serveur), en parcourant `X-Forwarded-For` depuis la droite.
Une seule périphérie à la fois : les périphéries envoient des en-têtes
différents.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Périphérie | En-tête | Plages de confiance |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Plages IP de Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | Serveurs orientés origine de CloudFront (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, moins l'adresse du répartiteur de charge lui-même | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | le service tag `AzureFrontDoor.Backend` |

- Le répartiteur de charge de Google ajoute `client, load-balancer` à
  `X-Forwarded-For`, la fabrique saute donc une entrée après chaque saut
  provenant des plages Google, et uniquement dans ce cas.
- `X-Azure-SocketIP` est l'adresse que comparent les règles `SocketAddr` de
  Front Door ; `X-Azure-ClientIP`, modifiable par le client, n'est jamais lu.
- Un AWS Application Load Balancer n'a pas de plages publiées : ajoutez ses
  sous-réseaux dans `proxies`. Derrière CloudFront et un ALB, la fabrique
  fait confiance aux deux.
- Les plages sont livrées avec Shieldon, accompagnées de leur date de
  publication, et ne sont jamais récupérées pendant une requête. Pour en
  utiliser de plus récentes, récupérez la liste de Cloudflare ou d'AWS
  (`EdgeRanges.SOURCES`) depuis une tâche hebdomadaire, analysez-la avec
  `EdgeRanges.parse(edge, body)` et enregistrez-la avec
  `EdgeRanges.write(edge, ranges, updated, source, directory)` ; le fichier
  de service tags d'Azure change chaque semaine et se télécharge à la main
  (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)` préfère
  ce fichier aux données livrées. Google ne documente ses plages qu'en prose,
  elles changent donc avec une nouvelle version de Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

L'en-tête de la périphérie ne couvre que le `Visitor` propre à Shieldon :
configurez aussi la gestion des proxys de votre framework (`ProxyFix` de
Werkzeug, `SECURE_PROXY_SSL_HEADER` de Django, `--forwarded-allow-ips`
d'Uvicorn) pour le reste de l'application. Avec un répartiteur de charge
entre la périphérie et votre application, consultez
[Fonctionnement sur plusieurs serveurs](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Voir aussi {#see-also}

- [fail2ban](fail2ban.md) : blocage sur un serveur unique atteint
  directement, sans périphérie.
- [Bannissements, autorisations et nettoyage](actions.md) : les
  bannissements qui sont poussés.
