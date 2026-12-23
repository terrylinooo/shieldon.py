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
};

export default port;
