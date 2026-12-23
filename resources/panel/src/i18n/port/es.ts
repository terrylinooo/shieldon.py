import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'No se puede leer el estado de la sincronización. Ejecute "shieldon migrate".',
  'secret.hintConfig': 'Procede de la configuración indicada en el código (static_settings) y no se guarda aquí. Un valor introducido aquí se guarda cifrado y no se vuelve a mostrar.',
  'logo.configured': 'Definido en panel.logo_url',
  'system.intro': 'Cómo está configurada esta instalación y si funciona bien, sin abrir la configuración ni ejecutar ningún comando. Solo lectura: nada en esta página cambia un ajuste.',
  'system.healthIntro': 'Las comprobaciones de estado, que se ejecutan cada vez que se carga esta página, sin llamadas de red.',
  'system.healthNetworkIntro': 'Las comprobaciones de estado con red: se pidió su lista a cada firewall de borde.',
  'system.envVar': 'Entorno:',
  'system.storageIntro': 'Los contadores de corta duración se guardan en el almacén de contadores (counters.driver); las reglas, el registro del firewall y la configuración, en la base de datos (database.driver). Poner los contadores a cero no levanta ningún bloqueo.',
  'system.storage.settings.what': 'Lo que se cambió en la página Configuración, por encima de la configuración indicada en el código (static_settings).',
  'system.storage.status.per_request': 'Solo este proceso',
  'system.storage.hint.per_request': 'Se guarda en la memoria de este proceso ({driver}): se pierde al terminar, y cada proceso worker guarda el suyo. Configure database.driver como sqlite en un solo servidor, o como mysql o pgsql en varios.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Interfaz del servidor',
  'system.row.app_key': 'Clave secreta del panel',
  'blocklist.keepBanNote': 'never_block pasa entonces a guardarse en la base de datos con la lista completa vigente, de modo que un cambio posterior en static_settings solo se aplica tras pulsar «Usar el valor de la configuración» en la página Firewalls perimetrales.',
  'ranges.manualList': '{edge} publica su lista en una dirección nueva cada semana: actualícela con EdgeRanges.write() o edítela más abajo.',
  'components.how.config': 'static_settings define el orden y qué está activado; lo que guarde aquí lo sustituye etapa por etapa, y «Volver a la configuración» lo descarta. Los cambios se aplican desde la siguiente solicitud; un orden con errores se rechaza.',
  'components.fromConfig': 'El orden es el de static_settings hasta que guarde uno aquí.',
  'components.resetConfirm': '¿Descartar el orden y los interruptores guardados aquí? static_settings volverá a definirlos desde la siguiente solicitud.',
  'components.resetDone': 'La cadena de inspección vuelve a seguir static_settings desde la siguiente solicitud.',
  'probes.intro': 'Los grupos y sus patrones vienen incluidos con Shieldon; static_settings puede sustituirlos (probes.catalogue) o ampliarlos (probes.extra). En las opciones de arriba puede desactivar grupos y añadir sus propios patrones y excepciones; un grupo que añada una versión posterior estará activado. Una ruta de su aplicación prevalece sobre un patrón, pero una aplicación de una sola página o una ruta comodín responde a cualquier ruta: indique como excepciones las rutas que realmente sirve.',
  'help.edge.providers.google.credentials': 'La clave JSON de una cuenta de servicio que solo tenga networksecurity.addressGroups.get, .update y networksecurity.operations.get. La ruta a un archivo de clave solo se puede definir en static_settings.',
};

export default port;
