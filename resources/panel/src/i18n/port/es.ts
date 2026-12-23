import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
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
  'ranges.manualList': '{edge} publica su lista en una dirección nueva cada semana: descargue la más reciente y añada sus rangos más abajo.',
  'components.how.config': 'Las etapas que se pasan a build(stages=...) definen el orden predeterminado y se ejecutan activadas (pipeline.enabled y pipeline.disabled en static_settings pueden activar o desactivar etapas); lo que guarde aquí lo sustituye etapa por etapa, y «Volver a la configuración» lo descarta. Los cambios se aplican desde la siguiente solicitud; un orden con errores se rechaza.',
  'components.fromConfig': 'El orden es el que se pasa a build(stages=...) hasta que guarde uno aquí.',
  'components.resetConfirm': '¿Descartar el orden y los interruptores guardados aquí? Desde la siguiente solicitud vuelve a regir el orden pasado a build(stages=...), y los interruptores salen de esa lista y de static_settings.',
  'components.resetDone': 'La cadena de inspección vuelve a seguir el orden pasado a build(stages=...) desde la siguiente solicitud.',
  'probes.intro': 'Los grupos y sus patrones vienen incluidos con Shieldon; static_settings puede sustituirlos (probes.catalogue) o ampliarlos (probes.extra). En las opciones de arriba puede desactivar grupos y añadir sus propios patrones y excepciones; un grupo que añada una versión posterior estará activado. Una ruta de su aplicación prevalece sobre un patrón, pero una aplicación de una sola página o una ruta comodín responde a cualquier ruta: indique como excepciones las rutas que realmente sirve.',
  'help.edge.providers.google.credentials': 'La clave JSON de una cuenta de servicio que solo tenga networksecurity.addressGroups.get, .update y networksecurity.operations.get. La ruta a un archivo de clave solo se puede definir en static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Envíe los bloqueos permanentes a Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF. Un valor guardado aquí sustituye al de static_settings a partir de la siguiente sincronización; «Usar el valor de la configuración» lo restablece.',
  'edgePage.proxyNone': 'Ninguna: la VisitorFactory que se pasa al middleware determina la IP del cliente.',
  'edgePage.proxyHint': 'Se define en el código (build(trusted_edge=...), cuyo Setup.visitors() recibe el middleware), no aquí: un valor incorrecto asignaría a todos los visitantes la dirección de la red perimetral.',
  'settings.intro': 'Los cambios se aplican desde la siguiente solicitud. Un valor cambiado aquí sustituye al de static_settings; «Usar el valor de la configuración» lo restablece.',
  'components.stored': 'Guardado aquí por encima de los valores del código: el orden, si se ha movido respecto al pasado a build(stages=...), y los interruptores marcados como «Definido aquí». Todo lo demás sigue la configuración.',
  'stage.rule_list.description': 'Aplica los permisos y bloqueos de la página Reglas y de BanIp y AllowIp en el código, además de los bloqueos temporales de los visitantes a los que se pidió un CAPTCHA. Una dirección permitida se salta todos los componentes posteriores; a una bloqueada temporalmente se le pide un CAPTCHA hasta que el bloqueo termina o lo supera. Una consulta a la base de datos por solicitud.',
  'stage.honeypot.description': 'Bloquea a un cliente que solicita una de las URL señuelo que la compilación de su front-end oculta en sus scripts (generadas con TrapGenerator y escritas con TrapFile), sea cual sea el método. Ninguna persona las sigue: solo las piden los escáneres y los bots que extraen URL de los scripts. La solicitud se deniega y la dirección queda bloqueada, un día de forma predeterminada. La solicitud de un navegador hecha para otro sitio, como una imagen en la página de otra persona, se deniega pero no se bloquea salvo que active esa opción, así que, de forma predeterminada, nadie puede hacer que bloqueen a sus visitantes incrustando una trampa. Manténgalo debajo de la lista de permitidos de IP, las reglas guardadas y los rastreadores de confianza, que dejan que sus visitantes se lo salten; un cliente que dice ser un rastreador pero no se pudo verificar se bloquea como máximo 10 minutos. No hace nada hasta que existe el archivo de la trampa. Se comprueba en memoria.',
  'stage.header.description': 'Deniega una solicitud en dos casos: una cabecera indicada en rules.header.deny (static_settings) contiene una de sus cadenas, o falta o está vacía una cabecera de la lista Cabeceras obligatorias. Los nombres de cabecera y las cadenas se comparan sin distinguir mayúsculas de minúsculas, y una cadena coincide en cualquier parte del valor, como texto literal, no como expresión regular. Ambas listas están vacías de forma predeterminada, así que no deniega nada hasta que rellene una. Se comprueba en memoria.',
  'stage.cookie.description': 'Pide un CAPTCHA a los clientes que siguen solicitando páginas sin la cookie que un script establece en el navegador. Requiere CookieFilter.script() en su plantilla; si no, a todos los visitantes se les pedirá un CAPTCHA tras unas pocas solicitudes.',
  'stage.multi_session.description': 'Pide un CAPTCHA a un cliente que abre más sesiones de las permitidas, como hacen los bots que descartan sus cookies. Requiere pasar al middleware de Shieldon una función session_id que lea el identificador de sesión; las personas que comparten una misma dirección comparten el límite.',
  'help.edge.sync_on_change': 'Si no, solo la tarea programada shieldon edge-sync envía los cambios.',
  'system.storage.custom': 'Almacén propio de la aplicación, pasado en lugar del de Shieldon:',
  'system.storage.hint.undefined': 'El almacén o la conexión no están definidos en la configuración (database.driver, counters.driver); las comprobaciones de estado de abajo dan más detalles.',
  'apiDocs.mcp.limit.never_block': 'las direcciones propias del servidor (edge.never_block);',
  'system.configCached': 'La configuración (ShieldonConfig y sus variables SHIELDON_) se lee al iniciar el proceso, así que un cambio solo surte efecto tras reiniciarlo.',
  'system.routesCached': 'Las rutas del panel se fijan al iniciar el proceso, así que activar o desactivar el panel solo surte efecto tras reiniciarlo.',
  'mcp.status.not_routed': 'Aún no disponible en la versión para Python',
  'mcp.disabledHint': 'La versión para Python aún no tiene servidor MCP: llegará en una versión posterior.',
  'mcp.notInstalledHint': 'La versión para Python aún no tiene servidor MCP: llegará en una versión posterior.',
  'mcp.notRoutedHint': 'La versión para Python aún no tiene servidor MCP: llegará en una versión posterior.',
  'mcp.install': 'Servidor MCP: aún no disponible en la versión para Python',
  'system.hint.restNotRouted': 'La versión para Python aún no sirve la API REST: llegará en una versión posterior.',
  'system.state.not_routed': 'Aún no disponible en la versión para Python',
  'system.state.auth_mode.gate': 'Los usuarios de la aplicación (aún no disponible en la versión para Python)',
  'system.row.mcp_package': 'Compatibilidad con MCP instalada',
  'apiDocs.status.not_routed': 'Aún no disponible en la versión para Python',
  'apiDocs.disabledHint': 'La versión para Python aún no sirve la API REST. Esto es lo que servirá cuando lo haga.',
  'apiDocs.notRoutedHint': 'La versión para Python aún no sirve la API REST: llegará en una versión posterior.',
  'apiDocs.mcp.noSchemas': 'La versión para Python aún no tiene servidor MCP, así que las herramientas se listan sin sus parámetros.',
};

export default port;
