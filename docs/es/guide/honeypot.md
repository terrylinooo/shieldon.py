# Honeypot

[Toda la documentación](README.md)

Los escáneres extraen endpoints de API de los scripts de un sitio y los
prueban. El honeypot les da algunos para encontrar: URLs señuelo que
parecen endpoints de pagos, pedidos y cuentas, ocultas en su JavaScript
compilado, que ninguna persona solicita jamás. Esta página cubre qué ocurre
cuando se solicita una, las peticiones que se deniegan sin bloqueo, cómo
configurar las trampas y cómo mantenerlas funcionando.

![El honeypot: TrapGenerator escribe rutas señuelo en shieldon-honeypot.json; la compilación del frontend las escribe en el JavaScript compilado; un escáner que solicita un señuelo llega al middleware y es denegado y bloqueado, mientras que una petición entre sitios de un navegador es denegada pero no bloqueada por defecto.](../../images/honeypot.svg)

## Qué hace una trampa {#what-a-trap-does}

Una petición a una trampa, con cualquier método, es denegada y la dirección
queda bloqueada durante `ban_seconds` (un día; `None` de forma permanente,
lo que también la envía a los [firewalls perimetrales](edge-firewalls.md);
un bloqueo que caduca permanece en la aplicación). Recibe el motivo
`honeypot` y se [alerta](alerts.md) como `honeypot_ban`. La etapa solo
solicita el bloqueo: dé al `Firewall` un `RequestedBans` para almacenarlo.

## Peticiones que no bloquean {#hits-that-do-not-ban}

Algunas peticiones se deniegan sin bloqueo, para que nadie pueda volver el
honeypot en contra de sus propios visitantes:

- Una petición de navegador que no proviene del propio script del sitio:
  solo se bloquean las que tienen `Sec-Fetch-Site` `same-origin` (o
  `none`), `Sec-Fetch-Dest` `empty`, `Sec-Fetch-Mode` `cors` (o
  `same-origin`) y ningún `Sec-Purpose`. Un `<img>` en otro sitio que apunta
  a una trampa, un enlace hacia una, y un `<a ping>` o
  `<link rel=prefetch>` en HTML que publiquen sus usuarios no bloquean a
  nadie. Una petición sin ninguna de estas cabeceras (escáneres, scripts,
  clientes de línea de comandos) sí se bloquea, salvo que envíe
  `Sec-Purpose` (una precarga o un prerenderizado).

  Las cabeceras son la palabra del cliente: un escáner que envíe
  `Sec-Fetch-Site: cross-site` en cada petición evita el bloqueo. Cada una
  de sus peticiones a una trampa sigue siendo denegada, pero su dirección
  no se bloquea para el resto del sitio. Para bloquearlo de todas formas,
  pase `ban_cross_site=True`: una petición que indique
  `Sec-Fetch-Site: cross-site` o `same-site` bloqueará entonces sin
  importar lo que digan sus otras cabeceras. El precio es el ataque que
  evita el comportamiento predeterminado: cualquier página que abran sus
  visitantes puede entonces poner una trampa en un `<img>` y conseguir que
  queden bloqueados. Una trampa está oculta en sus scripts, por lo que una
  página tendría que leer su paquete para encontrar una; consulte
  [Bloquear peticiones hechas para otros sitios](cross-site-bans.md).
- Una dirección interna (loopback, privada, CGNAT). Detrás de un proxy en
  el que el `VisitorFactory` no confía, cada cliente se ve como el proxy;
  bloquearlo bloquearía a todo el mundo. Configure primero sus proxies de
  confianza; consulte
  [Instalación](installation.md#behind-a-cdn-or-a-load-balancer).

## Configuración {#setting-it-up}

1. Cree el archivo de trampas una sola vez y súbalo al repositorio con la
   aplicación:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Esto escribe rutas como `/api/v2/payments/paypal/capture/8f3a1c` o
   `/billing/invoices/2210984/pdf`, cada una con un nombre
   (`paymentsPaypalCapture`). `allowed` indica si una ruta puede usarse:
   rechace las rutas que sirve su aplicación y el generador creará otra.

2. Coloque las rutas en su JavaScript compilado, donde los escáneres
   buscan y ninguna página las invoca. El archivo es JSON plano; léalo en
   su proceso de compilación y escriba un módulo que importe su paquete,
   como un mapa de endpoints:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Impórtelo desde un script que carguen sus páginas (y haga referencia a
   él, para que el empaquetador lo conserve), como cadenas que cualquier
   escáner que lea el script tomará por endpoints. El código nunca se
   invoca: no solicita nada.

3. Coloque `HoneypotRule` en el pipeline debajo de la regla de IP y de las
   reglas almacenadas, y dé al `Firewall` un `RequestedBans`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Despliegue junto con el archivo de trampas. El middleware ve todas las
   peticiones, de modo que una trampa llega a la etapa sean cuales sean sus
   rutas; no se necesita ninguna ruta. En
   [varios servidores](several-servers.md), el archivo se distribuye con
   cada despliegue, igual que el código.

## Gestionar las trampas {#managing-the-traps}

Mantenga un único `TrapFile` por proceso: lee el archivo una vez y conserva
lo leído mientras el archivo no cambie, de modo que cada petición cuesta un
`stat()`. `traps.problem()` indica por qué no se puede usar un archivo (no
existe, no se puede leer, no es un conjunto de trampas válido);
`traps.load()` nunca lanza excepciones y, sin trampas, la etapa deja pasar
a todo el mundo.

Para rotar las trampas, escriba un archivo nuevo, recompile el frontend y
despliegue ambos juntos. La etapa lee un archivo nuevo en la siguiente
petición. Una petición coincide con una trampa sin importar las mayúsculas
y minúsculas ni el método, descartando la cadena de consulta y una `/`
final.

## Dónde se ubica en el orden {#where-it-sits-in-the-order}

Mantenga `HoneypotRule` debajo de la regla de IP, las reglas almacenadas y
los rastreadores de confianza (la
[comprobación de orden](rule-components.md#the-order-check) advierte en
caso contrario): una dirección permitida y un rastreador de confianza, que
renderiza scripts y podría seguir una URL que encuentre, se la saltan.

Un cliente que afirma tener el agente de usuario de un rastreador (uno de
los `crawlers` que usted pasa) que la etapa de rastreadores de confianza no
pudo verificar (se agotó su presupuesto de consultas o falló el DNS) se
bloquea durante 10 minutos como máximo; sin esa etapa por encima, nada
comprueba esa afirmación, así que deje `crawlers` vacío y se le bloqueará
como a cualquier otro. Un visitante que ya está bajo un bloqueo temporal
recibe la página de desafío en una trampa, como en cualquier página: el
bloqueo viene después del bloqueo temporal. Permita sus propios monitores y
escáneres de seguridad antes de apuntarlos hacia el sitio.

## Consulte también {#see-also}

- [Sondas de escáneres](scanner-probes.md): la otra etapa que bloquea por
  una URL que ningún visitante solicita.
- [Bloquear peticiones hechas para otros sitios](cross-site-bans.md).
