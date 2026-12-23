import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Impossible de lire l\'état de synchronisation. Exécutez « shieldon migrate ».',
  'secret.hintConfig': 'Provient des réglages fournis dans le code (static_settings), non stocké ici. Une valeur saisie ici est stockée chiffrée et jamais réaffichée.',
  'logo.configured': 'Défini dans panel.logo_url',
  'system.intro': 'Comment cette installation est configurée et si elle est en bonne santé, sans ouvrir la configuration ni lancer de commande. Lecture seule : rien sur cette page ne modifie un paramètre.',
  'system.healthIntro': 'Les contrôles de santé, exécutés à chaque chargement de cette page, sans appel réseau.',
  'system.healthNetworkIntro': 'Les contrôles de santé avec le réseau : chaque pare-feu edge a été interrogé sur sa liste.',
  'system.envVar': 'Environnement :',
  'system.storageIntro': 'Les compteurs de courte durée sont conservés dans le stockage des compteurs (counters.driver) ; les règles, le journal du pare-feu et les paramètres dans la base de données (database.driver). Remettre les compteurs à zéro ne lève aucun bannissement.',
  'system.storage.settings.what': 'Ce qui a été modifié sur la page Paramètres par-dessus les réglages fournis dans le code (static_settings).',
  'system.storage.status.per_request': 'Ce processus seulement',
  'system.storage.hint.per_request': 'Conservé dans la mémoire de ce processus ({driver}) : perdu à son arrêt, et chaque processus worker garde le sien. Réglez database.driver sur sqlite pour un seul serveur, ou sur mysql ou pgsql pour plusieurs.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Interface serveur',
  'system.row.app_key': 'Clé secrète du panneau',
  'blocklist.keepBanNote': 'never_block est alors conservé en base de données avec toute la liste en vigueur ; une modification ultérieure de static_settings ne s\'appliquera qu\'après « Utiliser la valeur de configuration » sur la page Pare-feu périphériques.',
  'ranges.manualList': '{edge} publie sa liste à une nouvelle adresse chaque semaine : téléchargez la plus récente et ajoutez ses plages ci-dessous.',
  'components.how.config': 'Les étapes passées à build(stages=...) donnent l\'ordre par défaut et s\'exécutent activées (pipeline.enabled et pipeline.disabled dans static_settings peuvent activer ou désactiver des étapes) ; ce que vous enregistrez ici s\'y superpose étape par étape, et « Revenir à la configuration » l\'oublie. Les changements s\'appliquent dès la requête suivante ; un ordre comportant une erreur est refusé.',
  'components.fromConfig': 'L\'ordre est celui passé à build(stages=...) tant que vous n\'en enregistrez pas un ici.',
  'components.resetConfirm': 'Oublier l\'ordre et les interrupteurs enregistrés ici ? Dès la requête suivante, l\'ordre passé à build(stages=...) s\'applique de nouveau, et les interrupteurs viennent de cette liste et de static_settings.',
  'components.resetDone': 'Le pipeline suit de nouveau l\'ordre passé à build(stages=...) dès la requête suivante.',
  'probes.intro': 'Les groupes et leurs motifs sont fournis avec Shieldon ; static_settings peut les remplacer (probes.catalogue) ou en ajouter (probes.extra). Désactivez des groupes et ajoutez vos propres motifs et exceptions dans les options ci-dessus ; un groupe ajouté par une version ultérieure est activé. Une route de votre application prime sur un motif, mais une application monopage ou une route générique répond à tous les chemins : listez les chemins réellement servis comme exceptions.',
  'help.edge.providers.google.credentials': 'La clé JSON d\'un compte de service disposant uniquement de networksecurity.addressGroups.get, .update et networksecurity.operations.get. Un chemin vers le fichier de clé ne peut être défini que dans static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Transmettez les bannissements permanents vers Cloudflare, AWS WAF, Google Cloud Armor ou Azure WAF. Une valeur enregistrée ici remplace celle de static_settings dès la prochaine synchronisation ; « Utiliser la valeur de configuration » la rétablit.',
  'edgePage.proxyNone': 'Aucune : la VisitorFactory transmise au middleware détermine l\'IP client.',
  'edgePage.proxyHint': 'Défini dans le code (build(trusted_edge=...), dont le middleware reçoit Setup.visitors()), pas ici : une valeur erronée attribuerait l\'adresse du réseau périphérique à tous les visiteurs.',
  'settings.intro': 'Les modifications s\'appliquent dès la requête suivante. Une valeur modifiée ici remplace celle de static_settings ; « Utiliser la valeur de configuration » la rétablit.',
  'components.stored': 'Enregistré ici par-dessus les valeurs du code : l\'ordre, s\'il diffère de celui passé à build(stages=...), et les interrupteurs marqués « Défini ici ». Tout le reste suit la configuration.',
  'stage.rule_list.description': 'Applique les autorisations et bannissements de la page Règles et de BanIp et AllowIp dans le code, ainsi que les bannissements temporaires des visiteurs soumis à un défi. Une adresse autorisée ignore tous les composants suivants ; une adresse bannie temporairement est soumise à un défi jusqu\'à la fin du bannissement ou la réussite du CAPTCHA. Une requête en base de données par requête.',
  'stage.honeypot.description': 'Bannit un client qui demande l\'une des URL leurres que votre build front-end cache dans ses scripts (générées par TrapGenerator et écrites par TrapFile), quelle que soit la méthode. Aucune personne ne les suit : seuls les scanners et robots qui extraient les URL des scripts les demandent. La requête est refusée et l\'adresse bannie, pour un jour par défaut. Une requête de navigateur effectuée pour un autre site, comme une image sur la page de quelqu\'un d\'autre, est refusée mais pas bannie sauf si vous activez cette option ; ainsi par défaut personne ne peut faire bannir vos visiteurs en intégrant un piège. Placez-le sous la liste d\'autorisation IP, les règles enregistrées et les robots de confiance, qui laissent passer leurs visiteurs ; un client se présentant comme un robot sans pouvoir être vérifié est banni au plus 10 minutes. Ne fait rien tant que le fichier piège n\'existe pas. Vérifié en mémoire.',
  'stage.header.description': 'Refuse une requête dans deux cas : un en-tête nommé dans rules.header.deny (static_settings) contient l\'une de ses chaînes, ou un en-tête de la liste En-têtes requis est manquant ou vide. Les noms d\'en-têtes et les chaînes sont comparés sans tenir compte de la casse, et une chaîne correspond n\'importe où dans la valeur, en texte brut et non en expression régulière. Les deux listes sont vides par défaut ; l\'étape ne refuse donc rien tant que vous n\'en remplissez pas une. Vérifié en mémoire.',
  'stage.cookie.description': 'Soumet à un défi les clients qui continuent de demander des pages sans le cookie qu\'un script dépose dans le navigateur. Nécessite CookieFilter.script() dans votre gabarit, sinon chaque visiteur est défié après quelques requêtes.',
  'stage.multi_session.description': 'Soumet à un défi un client qui ouvre plus de sessions que permis, comme les robots qui ignorent leurs cookies. Nécessite une fonction session_id qui lit l\'identifiant de session, transmise au middleware de Shieldon ; les personnes derrière une même adresse partagée partagent la limite.',
  'help.edge.sync_on_change': 'Sinon, seule la commande planifiée shieldon edge-sync transmet les modifications.',
  'system.storage.custom': 'Stockage propre à l\'application, fourni à la place de celui de Shieldon :',
  'system.storage.hint.undefined': 'Le magasin ou la connexion n\'est pas défini dans la configuration (database.driver, counters.driver) ; les vérifications de santé ci-dessous en disent davantage.',
  'apiDocs.mcp.limit.never_block': 'les propres adresses du serveur (edge.never_block) ;',
  'system.configCached': 'La configuration (ShieldonConfig et ses variables SHIELDON_) est lue au démarrage du processus ; une modification ne prend donc effet qu\'après un redémarrage.',
  'system.routesCached': 'Les routes du panneau sont fixées au démarrage du processus ; activer ou désactiver le panneau ne prend donc effet qu\'après un redémarrage.',
  'mcp.status.not_routed': 'Pas encore disponible dans ce portage',
  'mcp.disabledHint': 'Ce portage n\'a pas encore de serveur MCP : il arrivera dans une prochaine version.',
  'mcp.notInstalledHint': 'Ce portage n\'a pas encore de serveur MCP : il arrivera dans une prochaine version.',
  'mcp.notRoutedHint': 'Ce portage n\'a pas encore de serveur MCP : il arrivera dans une prochaine version.',
  'mcp.install': 'Serveur MCP : pas encore disponible dans ce portage',
  'system.hint.restNotRouted': 'Ce portage ne sert pas encore l\'API REST : elle arrivera dans une prochaine version.',
  'system.state.not_routed': 'Pas encore disponible dans ce portage',
  'system.state.auth_mode.gate': 'Les utilisateurs de l\'application (pas encore disponible dans ce portage)',
  'system.row.mcp_package': 'Prise en charge de MCP installée',
  'apiDocs.status.not_routed': 'Pas encore disponible dans ce portage',
  'apiDocs.disabledHint': 'Ce portage ne sert pas encore l\'API REST. Voici ce qu\'elle servira une fois disponible.',
  'apiDocs.notRoutedHint': 'Ce portage ne sert pas encore l\'API REST : elle arrivera dans une prochaine version.',
  'apiDocs.mcp.noSchemas': 'Ce portage n\'a pas encore de serveur MCP ; les outils sont donc listés sans leurs paramètres.',
};

export default port;
