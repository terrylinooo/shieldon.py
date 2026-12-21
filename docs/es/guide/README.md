# Documentación de Shieldon for Python

Las guías para instalar, configurar y ejecutar Shieldon for Python, un
firewall de aplicaciones web para cualquier aplicación web en Python, con
middleware ASGI y WSGI. Empiece por [Instalación](installation.md) y
[Cómo funciona](how-it-works.md); el resto puede leerse en cualquier orden. La
portada del proyecto es el [README](../../../README.md).

Este paquete es el port de [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, el paquete PHP, con las mismas reglas de detección, valores
predeterminados, tablas almacenadas y formatos de datos. Las páginas de Laravel
del paquete PHP (el panel de administración, la API REST, el servidor MCP, los
comandos Artisan) no tienen equivalente en Python: aquí el firewall se conecta
en el código y se modifica en tiempo de ejecución con
[acciones](actions.md) y [ajustes en tiempo de ejecución](configuration.md#run-time-settings).

## Primeros pasos {#getting-started}

| Documento | Qué cubre |
|---|---|
| [Instalación](installation.md) | Requisitos, el paquete, las tablas, la construcción del firewall, la dirección del cliente detrás de un CDN o un balanceador de carga, la limpieza programada, la actualización de Shieldon. |
| [Cómo funciona](how-it-works.md) | Los términos, las capas, el pipeline de inspección, los veredictos, las reglas, los filtros y los bloqueos. |
| [Configuración](configuration.md) | Las opciones de cada etapa, los ajustes en tiempo de ejecución y las páginas que ven los visitantes. |
| [Middleware y frameworks](middleware.md) | Qué responde el middleware ASGI y WSGI, y las recetas para Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic y aiohttp. |

## Protección {#protection}

| Documento | Qué cubre |
|---|---|
| [Componentes de reglas](rule-components.md) | Ordenar y activar o desactivar las etapas, la comprobación del orden, componentes construidos a partir de datos, probar una petición. |
| [Honeypot](honeypot.md) | URL señuelo ocultas en su JavaScript que bloquean a quien solicite una. |
| [Sondas de escáneres](scanner-probes.md) | Denegar las rutas que prueban los escáneres de vulnerabilidades y bloquear a quienes insisten. |
| [Bloquear peticiones hechas para otros sitios](cross-site-bans.md) | Por qué una petición que un navegador hizo para otro sitio no se bloquea por defecto, y el interruptor que la bloquea. |
| [La cookie de JavaScript](javascript-cookie.md) | Desafiar a los clientes que no ejecutan JavaScript y mantener en funcionamiento los clientes AJAX y de API. |
| [Controladores CAPTCHA](captcha.md) | Imagen, prueba de trabajo, rompecabezas deslizante, reCAPTCHA y Turnstile: qué demuestra y qué cuesta cada uno. |

## Operaciones {#operations}

| Documento | Qué cubre |
|---|---|
| [Bloqueos, autorizaciones y la limpieza](actions.md) | Bloquear y autorizar direcciones desde su código, y depurar lo que ha caducado. |
| [Almacenamiento](storage.md) | Los almacenes SQL en SQLite, MySQL, MariaDB o PostgreSQL, los almacenes de contadores y las tablas. |
| [Alertas](alerts.md) | Alertas de bloqueo en Slack, Discord y Telegram, y la protección contra inundaciones. |
| [Firewalls perimetrales](edge-firewalls.md) | Enviar los bloqueos permanentes a Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF, y leer la dirección del cliente detrás de un servicio perimetral. |
| [Bloqueo en el servidor con fail2ban](fail2ban.md) | Descartar las direcciones bloqueadas en un único servidor al que se accede directamente. |
| [Ejecución en varios servidores](several-servers.md) | Qué estado reside dónde y qué deben compartir todos los servidores. |
| [Limitaciones conocidas](known-limitations.md) | Compromisos que conviene conocer. |

## Extensión {#extending}

| Documento | Qué cubre |
|---|---|
| [Extensión](extending.md) | Etapas, controladores CAPTCHA, almacenes y ajustes propios. |

## Para colaboradores {#for-contributors}

[PORTING.md](../../../PORTING.md) explica cómo este port sigue el código fuente
PHP y enumera cada diferencia deliberada.
[CHANGELOG.md](../../../CHANGELOG.md) enumera los cambios por versión.
