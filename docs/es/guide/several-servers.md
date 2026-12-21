# Ejecución en varios servidores

[Toda la documentación](README.md)

Shieldon funciona igual en un solo servidor que en varios servidores de
aplicaciones, máquinas virtuales o contenedores detrás de un balanceador de
carga, y en cada uno de ellos con tantos procesos worker e hilos como
ejecute su servidor, siempre que compartan el estado indicado abajo. Esta
página enumera qué estado vive en cada lugar, qué debe compartirse, qué
falla cuando no se comparte y cómo ejecutar las tareas programadas y los
proxies de confianza entre servidores.

## En resumen {#in-short}

Detrás de un balanceador de carga, cada servidor (y cada proceso worker de
un servidor) debe compartir una única base de datos para las reglas, los
registros y los ajustes, un único almacén de contadores y el mismo secreto
de CAPTCHA. De otro modo, cada uno cuenta por separado y un cliente que
reparta sus peticiones entre ellos pasa por debajo de los límites. Ejecute
las tareas programadas (la limpieza, la sincronización perimetral) en un
solo servidor.

## Qué estado vive en cada lugar {#what-state-lives-where}

| Estado | Dónde | Compartido mediante |
|---|---|---|
| Reglas (bloqueos, permitidos, bloqueos temporales y sus intentos de escalada) | la base de datos, `shieldon_rules` (`SqlRuleRepository`) | la base de datos |
| Registros, si los escribe | la base de datos, `shieldon_logs` (`SqlLogRepository`) | la base de datos |
| Ajustes en tiempo de ejecución, el orden de el pipeline y los interruptores | la base de datos, `shieldon_settings` (`SqlSettingsRepository`) | la base de datos; cada proceso los lee cuando construye sus etapas |
| Estado de sincronización perimetral (última ejecución, entradas retenidas) | la base de datos, `shieldon_edge_syncs`, `shieldon_edge_entries` | la base de datos |
| Contadores de filtros (frecuencia, cookie, referer, multisesión), sondas contadas antes de un bloqueo, grupos de límite de sesión, tokens de CAPTCHA usados, límite de fallos del rompecabezas deslizante, presupuestos de consultas y resultados recordados de los rastreadores de confianza, limitación de alertas | el almacén de contadores (`SqlCounterStore` o `CacheCounterStore`) | el almacén de contadores |
| Respuestas DNS para la regla rDNS | la caché que entregue a `CachedResolver` | no es necesario compartirlo: una caché por servidor simplemente vuelve a consultar |
| Identificador de sesión (los filtros de multisesión y límite de sesión cuentan por él) | la cookie de sesión del visitante, leída por su función `session_id` | la clave de firma de sesiones de su framework, la misma en cada servidor |
| Tokens de CAPTCHA | el formulario del visitante, firmado con el `secret` del controlador | el mismo secreto en cada servidor |
| Copias escaladas de los fondos del rompecabezas deslizante | `cache_directory`, en el disco propio de cada servidor | no es necesario compartirlo: cada servidor decodifica una imagen una sola vez |
| Archivo de trampa del honeypot | el archivo que entregue a `TrapFile`, incluido en el código de la aplicación | el despliegue: cada servidor recibe el mismo archivo |
| Rangos perimetrales, si se actualizan | el directorio que entregue a `EdgeRanges.load()` | actualícelos en cada servidor, o mantenga el directorio en un almacenamiento compartido |

Los CAPTCHA de imagen, prueba de trabajo y rompecabezas deslizante no guardan nada en
la sesión: sus tokens se firman para la IP del visitante y se marcan como
usados en el almacén de contadores, de modo que un token emitido por un
servidor solo es aceptado por otro cuando todos los servidores tienen el
mismo `secret` y el mismo almacén de contadores. reCAPTCHA y Turnstile se
verifican con el proveedor.

Dibujar un CAPTCHA consume CPU en cada página de desafío: el CAPTCHA de
imagen y el rompecabezas deslizante dibujan sus PNG en Python puro, unos pocos
milisegundos cada uno; la prueba de trabajo no cuesta nada en el servidor,
su coste recae en el navegador.

## Qué debe compartirse {#what-must-be-shared}

- **Una sola base de datos** para todos los servidores. Ejecute
  `SqlSchema(db).create()` una vez por despliegue.
- **Un solo almacén de contadores**: `SqlCounterStore` en la misma base de
  datos (atómico), o `CacheCounterStore` en una caché a la que lleguen
  todos los servidores, como Redis (lectura y posterior escritura, por lo
  que peticiones concurrentes pueden perder un recuento). Un almacén en
  proceso (`InMemoryCounterStore`) cuenta solo en un proceso worker: con
  cuatro workers, un cliente obtiene cuatro veces los límites.
- **El mismo secreto de CAPTCHA** en cada servidor, y la misma clave de
  firma de sesiones para los filtros de sesión. Los filtros de sesión
  cuentan por el identificador de sesión de la cookie del visitante, nunca
  por lo que contiene la sesión, por lo que necesitan el almacén de
  contadores compartido y una misma clave de firma, no un backend de
  sesiones compartido ni sesiones persistentes (sticky sessions).

## Qué falla cuando no se comparte {#what-breaks-when-it-is-not}

- **Un almacén de contadores por proceso o por servidor.** Cada uno cuenta
  por separado. Un atacante que reparte las peticiones entre N workers
  envía N veces el límite antes de que salte un filtro; un token de CAPTCHA
  ya usado en uno vuelve a aceptarse en otro, y cada uno gasta su propio
  presupuesto de consultas de rastreadores de confianza.
- **Ajustes leídos una sola vez al arrancar.** Un cambio guardado con
  `UpdateSettings` llega de inmediato al proceso que lo hizo (mediante
  `SettingsUpdated`), y a los demás cuando vuelven a construir sus etapas;
  consulte [Aplicar cambios sin reiniciar](configuration.md#applying-changes-without-a-restart).
- **Dos sincronizaciones perimetrales a la vez.** La sincronización
  converge igualmente, pero algunos proveedores rechazan cambios
  concurrentes (Cloudflare permite una operación masiva cada vez; AWS WAF y
  Azure comprueban un token de bloqueo). Ejecútela en un solo servidor, o
  mantenga un bloqueo (lock) propio a su alrededor.
- **Un secreto de CAPTCHA distinto en cada servidor.** Un token firmado en
  un servidor es rechazado en otro, y el visitante ve «la comprobación ha
  fallado».

## Programación de tareas {#scheduling}

Ejecute las tareas programadas desde cron, un temporizador de systemd o el
planificador de su cola de tareas, en un solo servidor:

| Tarea | Frecuencia |
|---|---|
| `PruneExpired(...)(log_days=30)` y `counters.prune()` | Diaria. Consulte [La limpieza](actions.md#the-clean-up). |
| La sincronización perimetral (`EdgeSync.run()` o `SyncEdge`) | Cada pocos minutos. Consulte [Firewalls perimetrales](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, con limitación | Al menos una vez por ventana de limitación. Consulte [Alertas](alerts.md#how-alerts-are-sent). |
| Actualizar los rangos perimetrales (`EdgeRanges.write()`) | Semanal, en cada servidor o en un almacenamiento compartido. |

## Proxies de confianza detrás de un balanceador de carga y un perímetro {#trusted-proxies-behind-a-load-balancer-and-an-edge}

La dirección del cliente debe sobrevivir a cada salto:

- **Solo un balanceador de carga.** Enumere sus direcciones o su subred en
  `VisitorFactory(trusted_proxies=[...])`.
- **Un perímetro (Cloudflare, CloudFront, Google, Azure Front Door)
  delante de un balanceador de carga.** Use
  `VisitorFactory.for_edge(edge, proxies=[...])` con la subred del
  balanceador de carga en `proxies`: Shieldon confía entonces en los rangos
  del perímetro y en su balanceador de carga, y recorre `X-Forwarded-For`
  desde la derecha pasando por ambos. Consulte
  [Firewalls perimetrales](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Configure también la gestión de proxies de su framework para el resto de
  la aplicación, y haga que los servidores solo sean accesibles a través
  del balanceador de carga; de lo contrario, un cliente podrá conectarse
  directamente e indicar en las cabeceras cualquier dirección que quiera.
- Enumere las direcciones de los servidores, del balanceador de carga y de
  la pasarela NAT en la lista de IP permitidas y en el `never_block` de la
  sincronización perimetral, para que nunca se bloqueen ni se envíen al
  perímetro.

## Véase también {#see-also}

- [Instalación](installation.md).
- [Almacenamiento](storage.md).
