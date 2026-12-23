import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge} publie sa liste à une nouvelle adresse chaque semaine : actualisez-la avec EdgeRanges.write(), ou modifiez-la ci-dessous.',
  'components.how.config': 'static_settings définit l\'ordre et les interrupteurs ; ce que vous enregistrez ici s\'y superpose étape par étape, et « Revenir à la configuration » l\'oublie. Les changements s\'appliquent dès la requête suivante ; un ordre comportant une erreur est refusé.',
  'components.fromConfig': 'L\'ordre est celui de static_settings tant que vous n\'en enregistrez pas un ici.',
  'components.resetConfirm': 'Oublier l\'ordre et les interrupteurs enregistrés ici ? static_settings décidera de nouveau dès la requête suivante.',
  'components.resetDone': 'Le pipeline suit de nouveau static_settings dès la requête suivante.',
  'probes.intro': 'Les groupes et leurs motifs sont fournis avec Shieldon ; static_settings peut les remplacer (probes.catalogue) ou en ajouter (probes.extra). Désactivez des groupes et ajoutez vos propres motifs et exceptions dans les options ci-dessus ; un groupe ajouté par une version ultérieure est activé. Une route de votre application prime sur un motif, mais une application monopage ou une route générique répond à tous les chemins : listez les chemins réellement servis comme exceptions.',
  'help.edge.providers.google.credentials': 'La clé JSON d\'un compte de service disposant uniquement de networksecurity.addressGroups.get, .update et networksecurity.operations.get. Un chemin vers le fichier de clé ne peut être défini que dans static_settings.',
};

export default port;
