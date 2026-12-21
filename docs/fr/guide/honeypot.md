# Pot de miel

[Toute la documentation](README.md)

Les scanners extraient les points de terminaison API des scripts d'un site
et les testent. Le pot de miel (*honeypot*) leur en donne quelques-uns à
trouver : des URL leurres qui ressemblent à des points de terminaison de
paiement, de commande et de compte, dissimulées dans votre JavaScript
compilé, qu'aucun être humain ne sollicite jamais. Cette page explique ce
qui se passe lorsque l'une d'elles est demandée, quelles requêtes sont
refusées sans bannissement, comment mettre en place les pièges et comment
les maintenir opérationnels.

![Le pot de miel : TrapGenerator écrit des chemins leurres dans shieldon-honeypot.json ; la compilation de votre front-end les insère dans le JavaScript compilé ; un scanner qui sollicite un leurre atteint le middleware et est refusé et banni, tandis qu'une requête navigateur intersite est refusée mais non bannie par défaut.](../../images/honeypot.svg)

## Ce que fait un piège {#what-a-trap-does}

Une requête vers un piège, quelle que soit la méthode, est refusée et
l'adresse est bannie pendant `ban_seconds` (un jour ; `None` pour un
bannissement définitif, ce qui le pousse également vers les
[pare-feux en périphérie](edge-firewalls.md) ; un bannissement qui expire
reste dans l'application). Elle reçoit le motif `honeypot` et fait l'objet
d'une [alerte](alerts.md) `honeypot_ban`. L'étape ne fait que demander le
bannissement : donnez au `Firewall` un `RequestedBans` pour l'enregistrer.

## Requêtes qui ne bannissent pas {#hits-that-do-not-ban}

Certaines requêtes sont refusées sans bannissement, afin que personne ne
puisse retourner le pot de miel contre vos propres visiteurs :

- Une requête d'un navigateur qui ne provient pas d'un script de votre
  propre site effectuant un `fetch` : seuls `Sec-Fetch-Site` `same-origin`
  (ou `none`), `Sec-Fetch-Dest` `empty`, `Sec-Fetch-Mode` `cors` (ou
  `same-origin`) et l'absence de `Sec-Purpose` entraînent un bannissement.
  Une balise `<img>` sur un autre site pointant vers un piège, un lien
  vers celui-ci, ainsi qu'un `<a ping>` ou `<link rel=prefetch>` dans du
  HTML publié par vos utilisateurs ne bannissent personne. Une requête
  dépourvue de tous ces en-têtes (scanners, scripts, clients en ligne de
  commande) est bannie, sauf si elle envoie `Sec-Purpose` (un
  préchargement ou un prérendu).

  Les en-têtes reflètent la déclaration du client : un scanner qui envoie
  `Sec-Fetch-Site: cross-site` à chaque requête échappe au bannissement.
  Chacune de ses requêtes vers un piège reste refusée, mais son adresse
  n'est pas bannie pour le reste du site. Pour le bannir malgré tout,
  passez `ban_cross_site=True` : une requête indiquant
  `Sec-Fetch-Site: cross-site` ou `same-site` bannit alors quels que soient
  ses autres en-têtes. Le prix à payer est l'attaque qu'empêche le
  comportement par défaut : n'importe quelle page ouverte par vos
  visiteurs peut alors placer un piège dans une balise `<img>` et les
  faire bannir. Un piège étant caché dans vos scripts, une page doit lire
  votre bundle pour en trouver un ; voir
  [Bannir les requêtes émises pour d'autres sites](cross-site-bans.md).
- Une adresse interne (boucle locale, privée, CGNAT). Derrière un proxy
  auquel la `VisitorFactory` ne fait pas confiance, chaque client
  ressemble au proxy ; le bannir bloquerait tout le monde. Déclarez
  d'abord vos proxys de confiance ; consultez
  [Installation](installation.md#behind-a-cdn-or-a-load-balancer).

## Mise en place {#setting-it-up}

1. Créez une fois le fichier de pièges et validez-le dans le dépôt avec
   l'application :

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Cela écrit des chemins tels que `/api/v2/payments/paypal/capture/8f3a1c`
   ou `/billing/invoices/2210984/pdf`, avec un nom pour chacun
   (`paymentsPaypalCapture`). `allowed` indique si un chemin peut être
   utilisé : refusez les chemins que sert votre application, et le
   générateur en produit un autre.

2. Placez les chemins dans votre JavaScript compilé, là où les scanners
   cherchent et où aucune page ne les appelle. Le fichier est du JSON
   brut ; lisez-le lors de votre build et écrivez un module que votre
   bundle importe, comme une table de points de terminaison :

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Importez-le depuis un script que chargent vos pages (et faites-y
   référence, afin que le bundler le conserve), sous forme de chaînes que
   tout scanner analysant le script prendrait pour des points de
   terminaison. Ce code n'est jamais appelé : il n'envoie aucune requête.

3. Placez `HoneypotRule` dans le pipeline en dessous de la règle IP et des
   règles stockées, et donnez au `Firewall` un `RequestedBans` :

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Déployez avec le fichier de pièges. Le middleware voit chaque requête,
   si bien qu'un piège atteint l'étape quelles que soient vos routes ;
   aucune route n'est nécessaire. Sur [plusieurs serveurs](several-servers.md),
   le fichier est déployé avec chaque livraison, comme le code.

## Gérer les pièges {#managing-the-traps}

Conservez un seul `TrapFile` pour le processus : il lit le fichier une
fois et garde ce qu'il a lu tant que le fichier ne change pas, de sorte
que chaque requête ne coûte qu'un appel `stat()`. `traps.problem()` indique
pourquoi un fichier est inutilisable (absent, illisible, jeu de pièges
invalide) ; `traps.load()` ne lève jamais d'exception, et sans pièges
l'étape laisse passer tout le monde.

Pour renouveler les pièges, écrivez un nouveau fichier, recompilez le
front-end et déployez les deux ensemble. L'étape lit un nouveau fichier
dès la requête suivante. Une requête correspond à un piège quelles que
soient sa casse et sa méthode, la chaîne de requête et un `/` final étant
ignorés.

## Place dans l'ordre d'exécution {#where-it-sits-in-the-order}

Gardez `HoneypotRule` en dessous de la règle IP, des règles stockées et
des robots de confiance (la [vérification de l'ordre](rule-components.md#the-order-check)
avertit sinon) : une adresse autorisée et un robot de confiance, lequel
exécute les scripts et peut suivre une URL qu'il y découvre, la
contournent.

Un client qui revendique l'agent utilisateur d'un robot (l'un des
`crawlers` que vous passez) que l'étape des robots de confiance n'a pas pu
vérifier (budget de résolutions DNS épuisé, ou échec DNS) est banni
pendant 10 minutes au maximum ; sans cette étape au-dessus, rien ne
vérifie cette revendication : laissez donc `crawlers` vide, et il est
banni comme n'importe qui. Un visiteur déjà sous le coup d'un bannissement
temporaire reçoit la page de défi sur un piège, comme sur n'importe quelle
page : le bannissement intervient après le bannissement temporaire.
Autorisez vos propres outils de surveillance et scanners de sécurité avant
de les pointer vers le site.

## Voir aussi {#see-also}

- [Sondes de scanners](scanner-probes.md) : l'autre étape qui bannit pour
  une URL qu'aucun visiteur ne demande.
- [Bannir les requêtes émises pour d'autres sites](cross-site-bans.md).
