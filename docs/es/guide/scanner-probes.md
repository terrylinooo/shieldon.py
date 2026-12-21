# Sondas de escáneres

[Toda la documentación](README.md)

Los escáneres de vulnerabilidades prueban las mismas rutas en todos los
sitios: `/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`,
`/backup.sql`, `/vendor/phpunit/.../eval-stdin.php`, el nombre de una web
shell. La etapa `ProbeRule` deniega esas peticiones y bloquea al cliente
que insiste. Esta página cubre el bloqueo, el catálogo de rutas, cómo
elegir grupos y escribir patrones, y por qué sus propias rutas siempre
prevalecen.

## Qué hace {#what-it-does}

`ProbeRule` deniega una petición a una ruta sonda, con cualquier método,
con el motivo `scan_probe`, y bloquea al cliente una vez que ha realizado
`ban_after` peticiones de este tipo dentro de `ban_window` segundos (3 en
10 minutos por defecto) durante `ban_seconds` (un día; `None` de forma
permanente, lo que también lo envía a los
[firewalls perimetrales](edge-firewalls.md)). Cada sonda se deniega de
todos modos: el conteo solo protege a una persona que siguió un enlace
antiguo, mientras que un escáner prueba docenas.

- El conteo se guarda en el almacén de contadores que usted pasa a
  `RequestedBans`, por lo que lo comparten sus servidores cuando el
  almacén es compartido. Sin almacén de contadores, `RequestedBans`
  bloquea en la primera sonda.
- Suma la ventana actual y la anterior, de modo que un escáner que espacia
  sus sondas al borde de la ventana sigue siendo contado.
- Cuenta a un cliente IPv6 por su red (`ipv6_prefix`, /64 por defecto),
  igual que hace el filtro de frecuencia; cada dirección que alcanza el
  conteo queda bloqueada.
- El bloqueo se [alerta](alerts.md) como `probe_ban`; déjelo fuera de los
  `kinds` de las alertas en un sitio público, ya que las sondas son el
  ruido de fondo de cualquier sitio público.

El middleware ve todas las peticiones, de modo que cada sonda llega a la
etapa sean cuales sean sus rutas.

![Cómo llega una sonda de escáner al firewall: el middleware ve cada petición antes que su enrutador; la etapa de sondas de escáneres compara la ruta con el catálogo, deja pasar una ruta que sirve su aplicación (AppRoutes) y deniega las demás con un 403 registrado como scan_probe, bloqueando la dirección durante un día en la tercera sonda en 10 minutos.](../../images/probes.svg)

## El catálogo {#the-catalogue}

Las rutas vienen agrupadas, mantenidas en
`shieldon.probes.default_catalogue.DefaultCatalogue` y actualizadas con el
paquete:

| Grupo | Ejemplos |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, a cualquier profundidad |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (no `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` a cualquier profundidad; `/pma/`, `/adminer/` desde la raíz |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Rutas de Drupal, Joomla, Magento, TYPO3 y otros CMS |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` desde la raíz |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` y sus archivos comprimidos, `backup.zip`, `site.tar.gz` y otras copias de editor; `/backup/`, `/backups/` desde la raíz |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | Rutas de routers, pasarelas VPN, Exchange, Tomcat, WebLogic y Solr |
| `php_files` | Cualquier URL `.php`, `.asp`, `.aspx` o `.jsp`; desactivado por defecto |

Un patrón que es una palabra corriente (`backups`, `adminer`, `actuator`)
coincide solo desde la raíz, por lo que `/settings/backups` sigue siendo
suya. Un sitio en Python no sirve ningún archivo `.php`, así que activar
`php_files` suele ser seguro en ese caso, y captura todas las sondas PHP
que los demás grupos no nombran.

## Elegir grupos y patrones {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` devuelve los grupos incluidos sin los que están
desactivados por defecto (`DefaultCatalogue.OFF`, que es `php_files`);
pase en su lugar los nombres que desea excluir. `ProbeCatalogue` recibe
los grupos en el orden en que se prueban, y las excepciones: rutas que
nunca son sondas, como las que su servidor web sirve sin pasar por la
aplicación, o que solía servir (un sitio que migró de WordPress conserva
enlaces antiguos a `/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Construya el catálogo una sola vez, al arrancar: es entonces cuando
compila sus patrones. `probes.find(path)` indica qué patrón captura una
ruta; es el comprobador que ofrece el panel de PHP. Recibe la ruta tal como
la ve la etapa, decodificada y resuelta (`/.env`, no `/%2eenv`); para la
ruta sin procesar de una petición, pase `visitor.normalized_path` del
visitante. Los ajustes de tiempo de ejecución `probes.disabled_groups`,
`probes.enabled_groups`, `probes.patterns`, `probes.exceptions` y las
claves del bloqueo guardan esas mismas opciones, por si quiere permitir
que un administrador las cambie; consulte
[Configuración](configuration.md#run-time-settings).

## Escribir un patrón {#writing-a-pattern}

Un patrón se escribe igual que los del catálogo, sin expresiones
regulares:

| Patrón | Coincide con |
|---|---|
| `/wp-login.php` | Esa ruta, desde la raíz. |
| `/wp-admin/` | Una `/` final: esa ruta y todo lo que hay debajo. |
| `/*.sql` | `*` representa cualquier carácter dentro de un segmento. |
| `**/.env` | Un primer segmento `**` coincide a cualquier profundidad: `/.env`, `/api/.env` y `/django/core/.env` por igual. |

No se distinguen mayúsculas y minúsculas. Un patrón necesita al menos 3
caracteres aparte de `*` y `/`, y como máximo 8 asteriscos, de modo que
ninguno pueda abarcar todas las rutas; uno que no cumpla esto lanza
`InvalidProbePattern`. Un patrón no puede terminar un segmento con un
punto, ya que ninguna ruta comparada lo conserva.

Las rutas se comparan decodificadas y resueltas, una `\` se lee como `/`,
cada segmento se corta en un byte NUL y se le quitan los puntos y espacios finales, de
modo que `/%2eenv`, `//.env`, `/x/../.env`, `/.ENV` y `/.env.` son todas
`/.env`.

## Una ruta de su aplicación siempre prevalece {#a-route-of-your-app-always-wins}

Una ruta que sirve su aplicación nunca es una sonda, digan lo que digan
los patrones: una aplicación que sirve `/info.php` la conserva. Pase a
`ProbeRule` sus rutas como un `AppRoutes`, un objeto con un único método,
`answering(visitor)`, que devuelve la ruta que sirve la ruta del visitante
o `None`. `StaticAppRoutes` recibe una lista de rutas, escritas como
patrones:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

O consulte al enrutador de su framework. Un `AppRoutes` no debe lanzar
excepciones ni contar una ruta que responde a cualquier cosa (una
catch-all como `/<path:anything>`, una ruta fallback): harían que todas
las rutas fueran suyas.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

La etapa solo pregunta por una ruta que captura algún patrón, de modo que
no se consulta al enrutador en las peticiones normales. Sin `routes`, solo
las excepciones indican qué rutas son suyas.

### Aplicaciones SPA y rutas catch-all {#single-page-apps-and-catch-all-routes}

Una aplicación de una sola página (SPA), o una ruta catch-all, envía todas
las rutas a un único manejador, por lo que ninguna ruta sonda es nunca
«suya», y la etapa deniega cada una antes de que se ejecute el manejador.
Si su frontend enruta una ruta incluida en un patrón (una página
`/backups`, una pantalla `/adminer`), añádala a las excepciones o
desactive su grupo; `probes.find()` le indica qué patrón captura una ruta.

## Peticiones que no bloquean {#hits-that-do-not-ban}

El resto funciona igual que en el
[honeypot](honeypot.md#hits-that-do-not-ban):

- Una dirección interna se deniega pero nunca se bloquea.
- Un bloqueo manual se mantiene tal como está.
- Un cliente que afirma tener el agente de usuario de un rastreador de
  confianza (uno de los `crawlers` que usted pasa) sin poder verificarse
  se bloquea durante 10 minutos como máximo.
- Una petición de navegador hecha para otro sitio (un `<img>` en la página
  de alguien apuntando a `/.env`) se deniega pero no se bloquea salvo que
  pase `ban_cross_site=True`; consulte
  [Bloquear peticiones hechas para otros sitios](cross-site-bans.md) para
  ver qué captura este interruptor y qué no.

Mantenga la etapa debajo de la regla de IP, las reglas almacenadas y los
rastreadores de confianza; permita sus propios escáneres de seguridad antes
de apuntarlos hacia el sitio. Una página cacheada delante de la aplicación
(un CDN, un archivo estático servido por el servidor web) nunca llega a
Python; tampoco lo hace una sonda a la que responde el propio servidor web,
como `/.git/config` bajo una regla que deniega archivos ocultos
(dotfiles).

## Véase también {#see-also}

- [Honeypot](honeypot.md).
- [Bloquear peticiones hechas para otros sitios](cross-site-bans.md).
- [Componentes de reglas](rule-components.md#try-a-request): probar una
  ruta frente al pipeline.
