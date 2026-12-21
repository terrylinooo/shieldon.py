# Fonctionnement sur plusieurs serveurs

[Toute la documentation](README.md)

Shieldon fonctionne de la même manière sur un seul serveur et sur plusieurs
serveurs applicatifs, VM ou conteneurs derrière un répartiteur de charge, et
dans chacun d'eux sur autant de processus workers et de threads que votre
serveur en exécute, à condition qu'ils partagent l'état ci-dessous. Cette
page répertorie quel état réside où, ce qui doit être partagé, ce qui casse
lorsque ce n'est pas le cas, et comment exécuter les tâches planifiées et les
proxys de confiance entre plusieurs serveurs.

## En bref {#in-short}

Derrière un répartiteur de charge, chaque serveur (et chaque processus worker
sur un même serveur) doit partager une même base de données pour les règles,
les journaux et les paramètres, un même stockage de compteurs et le même
secret CAPTCHA. Sinon, chacun compte de son côté et un client répartissant ses
requêtes entre eux passe sous les limites. Exécutez les tâches planifiées (le
nettoyage, la synchronisation en périphérie) sur un seul serveur.

## Où réside chaque état {#what-state-lives-where}

| État | Emplacement | Partagé par |
|---|---|---|
| Règles (bannissements, autorisations, bannissements temporaires et leurs tentatives d'escalade) | la base de données, `shieldon_rules` (`SqlRuleRepository`) | la base de données |
| Journaux, si vous en écrivez | la base de données, `shieldon_logs` (`SqlLogRepository`) | la base de données |
| Paramètres d'exécution, ordre du pipeline et interrupteurs | la base de données, `shieldon_settings` (`SqlSettingsRepository`) | la base de données ; chaque processus les lit lorsqu'il construit ses étapes |
| État de la synchronisation en périphérie (dernière exécution, entrées détenues) | la base de données, `shieldon_edge_syncs`, `shieldon_edge_entries` | la base de données |
| Compteurs des filtres (fréquence, cookie, referer, multisession), sondes comptées avant bannissement, bassins de limite de session, jetons CAPTCHA utilisés, limite d'erreurs du puzzle à glissière, budgets de requêtes et résultats mémorisés des robots de confiance, limitation des alertes | le stockage de compteurs (`SqlCounterStore` ou `CacheCounterStore`) | le stockage de compteurs |
| Réponses DNS pour la règle rDNS | le cache que vous donnez à `CachedResolver` | rien de requis : un cache par serveur effectue simplement une nouvelle résolution |
| Identifiant de session (les filtres multisession et de limite de session comptent d'après lui) | le cookie de session du visiteur, lu par votre fonction `session_id` | la clé de signature des sessions de votre framework, la même sur chaque serveur |
| Jetons CAPTCHA | le formulaire du visiteur, signé avec le `secret` du pilote | le même secret sur chaque serveur |
| Copies mises à l'échelle des arrière-plans du puzzle à glissière | `cache_directory`, sur le disque propre de chaque serveur | rien de requis : chaque serveur décode une image une fois |
| Fichier piège du pot de miel | le fichier que vous donnez à `TrapFile`, versionné avec l'application | le déploiement : chaque serveur reçoit le même fichier |
| Plages périphériques, si elles sont actualisées | le répertoire que vous donnez à `EdgeRanges.load()` | actualisez-les sur chaque serveur, ou placez le répertoire sur un stockage qu'ils partagent |

Les CAPTCHA image, preuve de travail et puzzle à glissière ne conservent rien
en session : leurs jetons sont signés pour l'IP du visiteur et marqués comme
utilisés dans le stockage de compteurs, si bien qu'un jeton émis par un
serveur n'est accepté par un autre que lorsque chaque serveur dispose du même
`secret` et du même stockage de compteurs. reCAPTCHA et Turnstile sont
vérifiés auprès du fournisseur.

Dessiner un CAPTCHA consomme du CPU sur chaque page de défi : le CAPTCHA
image et le puzzle à glissière dessinent leurs PNG en Python pur, en quelques
millisecondes chacun ; la preuve de travail ne coûte rien au serveur, son coût
est côté navigateur.

## Ce qui doit être partagé {#what-must-be-shared}

- **Une seule base de données** pour tous les serveurs. Exécutez
  `SqlSchema(db).create()` une fois par déploiement.
- **Un seul stockage de compteurs** : `SqlCounterStore` sur la même base de
  données (atomique), ou `CacheCounterStore` sur un cache que chaque serveur
  peut joindre, comme Redis (lecture-puis-écriture, donc des requêtes
  concurrentes peuvent perdre un incrément). Un stockage interne au processus
  (`InMemoryCounterStore`) ne compte que dans un seul processus worker : avec
  quatre workers, un client dispose de quatre fois les limites.
- **Le même secret CAPTCHA** sur chaque serveur, et la même clé de signature
  des sessions pour les filtres de session. Les filtres de session comptent
  d'après l'identifiant de session dans le cookie du visiteur, jamais d'après
  ce que contient la session ; ils ont donc besoin du stockage de compteurs
  partagé et d'une unique clé de signature, pas d'un backend de session
  partagé ni de sessions persistantes (sticky sessions).

## Ce qui casse lorsque ce n'est pas partagé {#what-breaks-when-it-is-not}

- **Un stockage de compteurs par processus ou par serveur.** Chacun compte de
  son côté. Un attaquant qui répartit ses requêtes sur N workers envoie N fois
  la limite avant qu'un filtre ne se déclenche ; un jeton CAPTCHA déjà utilisé
  sur l'un est accepté à nouveau sur un autre, et chacun dépense son propre
  budget de requêtes pour les robots de confiance.
- **Paramètres lus une seule fois au démarrage.** Une modification
  enregistrée avec `UpdateSettings` atteint immédiatement le processus qui l'a
  faite (via `SettingsUpdated`), et les autres lorsqu'ils reconstruisent leurs
  étapes ; consultez
  [Appliquer les modifications sans redémarrage](configuration.md#applying-changes-without-a-restart).
- **Deux synchronisations périphériques simultanées.** La synchronisation
  finit par converger de toute façon, mais certains fournisseurs refusent les
  modifications concurrentes (Cloudflare n'autorise qu'une opération en masse
  à la fois ; AWS WAF et Azure vérifient un jeton de verrou). Exécutez-la sur
  un seul serveur, ou posez votre propre verrou autour d'elle.
- **Un secret CAPTCHA différent sur chaque serveur.** Un jeton signé sur un
  serveur est refusé sur un autre, et le visiteur voit « la vérification a
  échoué ».

## Planification {#scheduling}

Exécutez les tâches planifiées depuis cron, un timer systemd ou le
planificateur de votre file de tâches, sur un seul serveur :

| Tâche | Fréquence |
|---|---|
| `PruneExpired(...)(log_days=30)` et `counters.prune()` | Quotidienne. Consultez [Le nettoyage](actions.md#the-clean-up). |
| La synchronisation en périphérie (`EdgeSync.run()` ou `SyncEdge`) | Toutes les quelques minutes. Consultez [Pare-feux en périphérie](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, avec une limitation | Au moins une fois par fenêtre de limitation. Consultez [Alertes](alerts.md#how-alerts-are-sent). |
| Actualisation des plages périphériques (`EdgeRanges.write()`) | Hebdomadaire, sur chaque serveur ou dans un stockage partagé. |

## Proxys de confiance derrière un répartiteur de charge et une périphérie {#trusted-proxies-behind-a-load-balancer-and-an-edge}

L'adresse du client doit survivre à chaque saut :

- **Un répartiteur de charge uniquement.** Listez ses adresses ou son
  sous-réseau dans `VisitorFactory(trusted_proxies=[...])`.
- **Une périphérie (Cloudflare, CloudFront, Google, Azure Front Door) devant
  un répartiteur de charge.** Utilisez
  `VisitorFactory.for_edge(edge, proxies=[...])` avec le sous-réseau du
  répartiteur de charge dans `proxies` : Shieldon fait alors confiance aux
  plages de la périphérie et à votre répartiteur de charge, et parcourt
  `X-Forwarded-For` depuis la droite en dépassant les deux. Consultez
  [Pare-feux en périphérie](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Configurez également la gestion des proxys de votre framework pour le
  reste de l'application, et faites en sorte que les serveurs ne soient
  joignables qu'à travers le répartiteur de charge, sinon un client peut se
  connecter directement et indiquer n'importe quelle adresse dans les
  en-têtes.
- Listez les adresses des serveurs, du répartiteur de charge et de la
  passerelle NAT dans la liste d'autorisation IP et dans le `never_block` de
  la synchronisation en périphérie, afin qu'elles ne soient jamais bannies ni
  poussées vers la périphérie.

## Voir aussi {#see-also}

- [Installation](installation.md).
- [Stockage](storage.md).
