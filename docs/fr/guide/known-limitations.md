# Limitations connues

[Toute la documentation](README.md)

Ce que Shieldon for Python ne fait pas, ou fait avec un compromis que vous
devez connaître avant de vous y fier.

- **Les bannissements sont par adresse, les compteurs par réseau.** Les
  bannissements temporaires et l'escalade s'appliquent par adresse IP, tandis
  que les filtres comptent les clients IPv6 par `/64` (`ipv6_prefix`). Un
  client qui change d'adresse au sein de son `/64` déclenche de nouveau les
  filtres immédiatement, puisque le compteur est partagé, mais chaque nouvelle
  adresse reçoit son propre bannissement. Indexer les bannissements sur le
  réseau bannirait aussi toutes les personnes qui le partagent, et un
  bannissement permanent sur un `/64` est trop radical pour être un
  comportement par défaut.
- **Le pare-feu échoue en mode fermé (fail-closed).** Si la base de données
  est hors service, les requêtes traversant le middleware échouent au lieu de
  passer sans vérification (consultez
  [Installation](installation.md#create-the-tables)).
- **Le cœur est synchrone.** Les stockages et les résolutions DNS sont
  bloquants. Le middleware ASGI exécute le pare-feu dans un thread worker
  (`asyncio.to_thread`), de sorte que la boucle d'événements n'attend jamais,
  mais chaque requête occupe un thread de l'exécuteur par défaut pendant son
  inspection.
- **Les résolutions DNS bloquent un worker.** Les règles de robots de
  confiance et de rDNS bloquent un thread jusqu'à ce que le résolveur
  réponde. Les robots de confiance rationnent leurs résolutions ; gardez le
  délai d'expiration du résolveur court (par exemple
  `options timeout:1 attempts:1` dans `/etc/resolv.conf`, ou un résolveur
  local avec cache), et donnez un `CachedResolver` à `RdnsRule`.
- **L'upsert MySQL utilise `VALUES(column)`**, déprécié depuis MySQL 8.0.20
  mais toujours pris en charge, afin que MariaDB et MySQL 5.7 continuent de
  fonctionner.
- **Ni panneau d'administration, ni API REST, ni serveur MCP.** Ils
  relèvent de l'intégration Laravel du paquet PHP. Le portage Python fournit
  les actions, requêtes et vérifications sur lesquelles ils reposent
  (`BanIp`, `UpdateSettings`, `ArrangePipeline`, `OrderJudge`,
  `PipelineTrial`, `Dashboard`), pour une page d'administration de votre cru.
- **Aucune limitation de débit sur le formulaire de défi.** Le middleware ne
  peut pas ajouter de limitation devant `/shieldon/challenge` comme le fait
  la route du paquet PHP ; placez-en une dans votre proxy (consultez
  [Pilotes CAPTCHA](captcha.md#the-challenge-form)).
- **Les composants** ne peuvent pas lire la chaîne de requête ni le corps (un
  `Visitor` ne contient ni l'un ni l'autre).
- **Shieldon ne modifie jamais le pare-feu du serveur lui-même.** Votre
  application web ne doit pas s'exécuter en tant que root ; nftables et
  iptables sont donc laissés intacts par conception. Pour rejeter les clients
  bannis avant l'exécution de Python, utilisez les
  [pare-feux en périphérie](edge-firewalls.md), ou [fail2ban](fail2ban.md)
  sur un serveur unique atteint directement.

## Voir aussi {#see-also}

- [PORTING.md](../../../PORTING.md) : chaque différence délibérée par rapport au
  paquet PHP.
- [CHANGELOG.md](../../../CHANGELOG.md).
