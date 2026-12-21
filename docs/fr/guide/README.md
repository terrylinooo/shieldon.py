# Documentation de Shieldon pour Python

Les guides pour installer, configurer et exploiter Shieldon pour Python, un
pare-feu d'application web pour toute application web Python, fourni avec
un middleware ASGI et WSGI. Commencez par [Installation](installation.md) et
[Comment ça fonctionne](how-it-works.md) ; le reste peut se lire dans
n'importe quel ordre. La page d'accueil du projet est le
[README](../../../README.md).

Ce paquet est le portage de [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, le paquet PHP, avec les mêmes règles de détection, les mêmes valeurs
par défaut, les mêmes tables stockées et les mêmes formats de données. Les
pages Laravel du paquet PHP (le panneau d'administration, l'API REST, le
serveur MCP, les commandes Artisan) n'ont pas d'équivalent en Python : ici,
vous câblez le pare-feu dans le code et le modifiez à l'exécution avec les
[actions](actions.md) et les [paramètres d'exécution](configuration.md#run-time-settings).

## Pour commencer {#getting-started}

| Document | Contenu |
|---|---|
| [Installation](installation.md) | Prérequis, le paquet, les tables, la construction du pare-feu, l'adresse du client derrière un CDN ou un répartiteur de charge, le nettoyage planifié, la mise à jour de Shieldon. |
| [Comment ça fonctionne](how-it-works.md) | La terminologie, les couches, le pipeline d'inspection, les verdicts, les règles, les filtres et les bannissements. |
| [Configuration](configuration.md) | Les options de chaque étape, les paramètres d'exécution et les pages que voient les visiteurs. |
| [Middleware et frameworks](middleware.md) | Ce que répondent les middlewares ASGI et WSGI, et les recettes pour Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic et aiohttp. |

## Protection {#protection}

| Document | Contenu |
|---|---|
| [Composants de règles](rule-components.md) | Ordonner et activer/désactiver les étapes, la vérification de l'ordre, les composants construits à partir de données, tester une requête. |
| [Pot de miel](honeypot.md) | Des URL leurres dissimulées dans votre JavaScript qui bannissent quiconque en sollicite une. |
| [Sondes de scanners](scanner-probes.md) | Refuser les chemins que testent les scanners de vulnérabilités, et bannir ceux qui insistent. |
| [Bannir les requêtes destinées à d'autres sites](cross-site-bans.md) | Pourquoi une requête qu'un navigateur a émise pour un autre site n'est pas bannie par défaut, et l'option qui la bannit. |
| [Le cookie JavaScript](javascript-cookie.md) | Soumettre un défi aux clients qui n'exécutent pas JavaScript, tout en préservant le fonctionnement des clients AJAX et API. |
| [Pilotes CAPTCHA](captcha.md) | Image, preuve de travail, puzzle à glissière, reCAPTCHA et Turnstile : ce que chacun prouve et ce qu'il coûte. |

## Exploitation {#operations}

| Document | Contenu |
|---|---|
| [Bannissements, autorisations et nettoyage](actions.md) | Bannir et autoriser des adresses depuis votre code, et purger ce qui a expiré. |
| [Stockage](storage.md) | Les stockages SQL sur SQLite, MySQL, MariaDB ou PostgreSQL, les stockages de compteurs et les tables. |
| [Alertes](alerts.md) | Les alertes de bannissement sur Slack, Discord et Telegram, et la protection contre la saturation. |
| [Pare-feux en périphérie](edge-firewalls.md) | Pousser les bannissements permanents vers Cloudflare, AWS WAF, Google Cloud Armor ou Azure WAF, et lire l'adresse du client derrière une périphérie. |
| [Blocage sur le serveur avec fail2ban](fail2ban.md) | Rejeter les adresses bannies sur un serveur unique atteint directement. |
| [Fonctionnement sur plusieurs serveurs](several-servers.md) | Quel état réside où, et ce que chaque serveur doit partager. |
| [Limitations connues](known-limitations.md) | Les compromis à connaître. |

## Extension {#extending}

| Document | Contenu |
|---|---|
| [Extension](extending.md) | Vos propres étapes, pilotes CAPTCHA, stockages et paramètres. |

## Pour les contributeurs {#for-contributors}

[PORTING.md](../../../PORTING.md) explique comment ce portage suit le code
source PHP et répertorie chaque différence délibérée.
[CHANGELOG.md](../../../CHANGELOG.md) répertorie les modifications par version.
