# Firewalls perimetrales

[Toda la documentación](README.md)

Shieldon decide quién queda bloqueado; un firewall perimetral
(Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) puede descartar a
esos clientes antes de que lleguen al servidor. Esta página explica qué se
envía y qué nunca se envía, cómo configurar la sincronización, la
configuración y los límites de cada proveedor, y cómo leer la dirección
real del cliente detrás de un perímetro.

- [Qué se envía](#what-is-pushed)
- [Qué nunca se envía](#what-is-never-pushed)
- [Cómo funciona la sincronización](#how-the-sync-works)
- [Configuración](#setting-it-up)
- [Proveedores](#providers)
- [La IP real del cliente detrás de un perímetro](#the-real-client-ip-behind-an-edge)

## Qué se envía {#what-is-pushed}

- **Bloqueos permanentes y bloqueos manuales**: todo bloqueo manual (con o
  sin caducidad), los bloqueos temporales escalados a permanentes y los
  bloqueos definitivos solicitados por una etapa (los del
  [honeypot](honeypot.md) o los de las
  [sondas de escáneres](scanner-probes.md), con `ban_seconds=None`). Un
  bloqueo solicitado por una etapa con caducidad no se envía: provocaría
  una rotación constante en la lista del perímetro y podría desplazar a los
  bloqueos manuales por encima del límite.
- **Los bloqueos temporales se quedan en la aplicación.** El firewall de
  Shieldon desafía a esos visitantes, y resolver el CAPTCHA levanta el
  bloqueo, algo que un cliente descartado en el perímetro nunca podría hacer.
- **Primero los bloqueos manuales y después los más recientes, hasta un
  límite** (`max_entries`, 1.000 por defecto), para que los bloqueos
  automáticos nunca sustituyan a un bloqueo manual. Los bloqueos más
  antiguos que superen el límite permanecen en el firewall de Shieldon (en
  la aplicación), que sigue rechazándolos. Mantenga el límite dentro del
  máximo del proveedor (consulte cada [proveedor](#providers)).

`DesiredBlocklist.pushes(rule)` es la prueba: indica si una regla
almacenada es una de las que envía la sincronización.

## Qué nunca se envía {#what-is-never-pushed}

Nunca se envía una entrada cuando comparte cualquier dirección con:

- un rango de propósito especial: privado, loopback, enlace local, CGNAT,
  documentación, pruebas de rendimiento, multidifusión y espacio
  reservado;
- `never_block`: direcciones y rangos que usted enumere, como las
  direcciones propias del servidor, sus balanceadores de carga y la
  oficina;
- `allowed`: la lista de IP permitidas que usa su `IpRule`;
- un rastreador verificado por `TrustedBotRule`, cuando pasa su
  `is_verified` como `is_trusted_bot`.

## Cómo funciona la sincronización {#how-the-sync-works}

Cada ejecución lee la lista del proveedor, la compara con los bloqueos que
deberían estar allí y aplica la diferencia, primero las eliminaciones, de
modo que los bloqueos levantados y caducados salen de la lista, y una
ejecución fallida, una caída del proveedor o una edición manual se
corrigen en la siguiente ejecución. Shieldon elimina todo lo que no haya
puesto él, así que **asigne a Shieldon una lista propia**, bloqueada
mediante una regla WAF. No hace falta ningún SDK en la nube: con cada
proveedor se comunica mediante el cliente HTTP de la biblioteca estándar;
las peticiones a AWS se firman con Signature Version 4 y la clave de la
cuenta de servicio de Google, con un firmante RSA integrado. Nada de esto
se ejecuta en la ruta de las peticiones, por lo que una caída en el
perímetro nunca ralentiza su sitio.

## Configuración {#setting-it-up}

Ejecute la sincronización desde cron, por ejemplo cada cinco minutos, en un
solo servidor, con el mismo almacén de reglas que su aplicación:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` construye un proveedor por cada conjunto
  de ajustes que esté completo, y omite aquellos cuyos ajustes estén vacíos
  o falten. Uno que esté definido pero mal formado se omite y se notifica
  (un `InvalidEdgeSetting` que nombra la clave responsable, a su invocable
  `report` o al logger `shieldon.edge`), y los demás se siguen
  sincronizando. Las claves de cada proveedor se enumeran en
  [Proveedores](#providers).
- `run()` nunca lanza una excepción por un proveedor: cada resultado indica
  qué cambió (`added`, `removed`, `held`, `excluded`, `over_cap`) y, en caso
  de fallo, por qué (`error`), con las credenciales ocultas; `summary()`
  ocupa una línea.
- Ejecute una sola sincronización a la vez por lista: mantenga un bloqueo
  (lock) propio si dos servidores pudieran ejecutarla al mismo tiempo.
- Para que un bloqueo llegue al perímetro antes de la siguiente ejecución,
  ejecute también la sincronización después de un bloqueo, desde un hilo o
  su cola de tareas, nunca dentro de la petición.

### Conservar cada ejecución {#keeping-each-run}

`SyncEdge` ejecuta el mismo `EdgeSync` y conserva cada ejecución en un
`EdgeStateRepository` (`SqlEdgeStateRepository`), para una comprobación de
estado o una página de administración propia; despacha `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Una ejecución de prueba no cambia nada ni registra nada. Los ajustes en
tiempo de ejecución `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots` y
`edge.providers.<provider>.<field>` (los campos que se describen más abajo,
con las credenciales selladas; consulte
[Configuración](configuration.md#credentials)) contienen las mismas
opciones, por si desea que un administrador pueda cambiarlas.

## Proveedores {#providers}

Los nombres de los proveedores son `cloudflare`, `aws`, `google` y `azure`.
Cada sección indica la configuración con los permisos mínimos, los ajustes
que lee `EdgeProviders.from_settings()` y los límites dentro de los cuales
mantener `max_entries`.

### Cloudflare {#cloudflare}

Una **IP list** a nivel de cuenta, utilizada por una **WAF custom rule** en
cada zona que deba descartar a los clientes.

1. Cree una lista personalizada de tipo IP en la cuenta (Manage Account >
   Configurations > Lists), por ejemplo `shieldon_bans`. No la use para
   nada más: la sincronización elimina todo lo que no haya puesto allí.
2. Añada una regla personalizada WAF a la zona, con la expresión
   `ip.src in $shieldon_bans` y la acción Block
   ([usar listas en expresiones](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Cree un token de API con el único permiso **Account Filter Lists Edit**
   para esa cuenta.
4. Configure `cloudflare_api_token`, `cloudflare_account_id` y
   `cloudflare_list_id` (32 caracteres hexadecimales cada uno para los
   identificadores; el id de la lista está en la URL de la lista en el
   panel de Cloudflare).

Límites ([listas personalizadas](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Una lista de IP acepta direcciones IPv4 y rangos de /8 a /32, y
  direcciones IPv6 y rangos de /12 a /128; los más amplios se rechazan.
- Elementos de lista en todas las listas personalizadas: 10.000 en Free,
  Pro y Business, 500.000 en Enterprise; una sola lista personalizada en
  Free. Fije `max_entries` por debajo del límite de su plan menos lo que
  contengan otras listas.
- Como máximo 1.000.000 de cambios de elementos, y como máximo 30.000
  peticiones de API que modifiquen elementos, en 12 horas. Cada lote es una
  petición; con el lote por defecto de 1.000 y una ejecución cada cinco
  minutos, ninguno de los dos límites queda cerca.

### AWS WAF {#aws-waf}

Dos **IP sets**, uno `IPV4` y otro `IPV6` (un IP set almacena una sola
versión de dirección), cada uno referenciado por una instrucción de
referencia a IP set en una regla Block de la web ACL. Un único proveedor
mantiene ambos; si solo le da un conjunto, los bloqueos de la otra versión
se excluyen como no compatibles.

1. Cree los IP sets en la región de la web ACL (para CloudFront, ámbito
   `CLOUDFRONT` en `us-east-1`), por ejemplo `shieldon-v4` (IPv4) y
   `shieldon-v6` (IPv6), vacíos. No los use para nada más.
2. Añada una regla a la web ACL: coincidencia «IP set» sobre cada conjunto,
   acción Block (o una sola regla con una instrucción OR sobre ambos).
3. Cree una identidad de IAM para la sincronización con únicamente esta
   política (los dos ARN están en la página de cada IP set):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Con `aws_scope` `CLOUDFRONT` los conjuntos son globales, por lo que sus
   ARN tienen la forma
   `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Configure `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` con `aws_ipv4_set_id`, `aws_ipv6_set_name` con
   `aws_ipv6_set_id`, y `aws_scope` (`REGIONAL`, el valor por defecto, o
   `CLOUDFRONT`). Con credenciales temporales, también `aws_session_token`;
   caducan, así que lo que ejecute la sincronización debe renovarlas.

Se admiten las regiones comerciales y GovCloud (`us-gov-*`); las regiones
de China (`cn-*`) y aisladas (`*-iso*-*`) se rechazan como un error de
configuración en `aws_region`. Las direcciones se envían en notación CIDR
(`192.0.2.44/32`).

Límites ([cuotas de AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10.000 direcciones en notación CIDR por IP set (fijo; el proveedor se niega
a escribir más, así que mantenga `max_entries` dentro de 10.000 por
versión); 100 IP sets por cuenta y región por defecto; una llamada por
segundo a una acción Update y cinco por segundo a una acción Get, por
cuenta y región, límites dentro de los cuales el lote de 10.000 mantiene
holgadamente cada ejecución.

### Google Cloud Armor {#google-cloud-armor}

Una regla de política de seguridad de Cloud Armor solo admite diez rangos,
por lo que los bloqueos van a **grupos de direcciones** (address groups) de
Network Security referenciados por una regla de denegación. Un grupo es
IPv4 o IPv6, fijado al crearlo, igual que su capacidad, por lo que el
proveedor mantiene dos, uno por versión (cualquiera de los dos puede
omitirse). Los grupos de direcciones requieren **Cloud Armor Enterprise** y
funcionan únicamente con políticas de seguridad de backend globales.

1. Habilite la API de Network Security (`networksecurity.googleapis.com`).
2. Cree los grupos, por ejemplo:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Añada una regla de denegación a la política de seguridad de backend, con
   la expresión
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Cree una cuenta de servicio y una clave JSON para ella, y concédale, en
   el proyecto, un rol personalizado únicamente con
   `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` y
   `networksecurity.operations.get`. El rol predefinido Compute Network
   Admin también funciona, pero concede mucho más.
5. Configure `google_credentials` (la propia clave JSON, o la ruta del
   archivo que la contiene, legible solo por la sincronización),
   `google_ipv4_group` y/o `google_ipv6_group`, y opcionalmente
   `google_project_id` (por defecto, el `project_id` de la clave) y
   `google_location` (`global`).

Límites ([cuotas](https://docs.cloud.google.com/armor/quotas)): un grupo
admite hasta la capacidad fijada al crearlo, como máximo 150.000 rangos
IPv4 o 50.000 IPv6; una llamada modifica como máximo 50.000 rangos IPv4 o
20.000 IPv6. Mantenga `max_entries` dentro de la capacidad de los grupos;
por encima de ella, Google rechaza el cambio y el resultado así lo indica.

### Azure WAF {#azure-waf}

Reglas personalizadas con una condición `IPMatch` en una política WAF de
**Front Door** o de **Application Gateway**. El proveedor es dueño de las
reglas llamadas `{prefix}1`, `{prefix}2`, ... (`ShieldonBans1`, ... por
defecto) con las prioridades desde `azure_first_priority` en adelante (de
90 a 99 por defecto), y deja cualquier otra regla y ajuste de la política
tal como los lee. Una regla admite como máximo 600 rangos, por lo que los
bloqueos se reparten en tantas reglas como necesiten, hasta
`azure_max_rules` (10 por defecto).

1. Cree (o elija) la política WAF asociada al endpoint de Front Door o al
   Application Gateway. Mantenga libres las prioridades de
   `azure_first_priority` a `azure_first_priority + azure_max_rules - 1`:
   la sincronización se niega a ejecutarse mientras otra regla ocupe una.
2. Registre una aplicación en Entra ID, cree un secreto de cliente para
   ella y conceda a su entidad de servicio, únicamente sobre la política,
   un rol personalizado con:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     y `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     y `/write`.
3. Configure `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, el valor por defecto, o
   `application_gateway`), y opcionalmente `azure_rule_prefix`,
   `azure_first_priority`, `azure_max_rules`, `azure_values_per_rule`,
   `azure_match_variable` y `azure_ipv6` (más abajo).

La dirección que compara una regla:

- Front Door tiene `SocketAddr`, la dirección que se conectó a Front Door,
  y `RemoteAddr`, la dirección original del cliente, normalmente procedente
  de `X-Forwarded-For`, que el cliente puede escribir. El proveedor usa
  `SocketAddr` por defecto, una dirección que un cliente bloqueado no puede
  cambiar. `azure_match_variable` debe coincidir con la cabecera de la que
  Shieldon lee la IP del cliente: con `SocketAddr`, lea `X-Azure-SocketIP`
  (lo que lee `VisitorFactory.for_edge(TrustedEdge.AZURE)`), nunca
  `X-Azure-ClientIP`; de lo contrario, Shieldon bloqueará una dirección
  escrita por el cliente y la regla perimetral comparará otra. Establezca
  `RemoteAddr` solo cuando haya un proxy de confianza delante de Front Door
  y Shieldon lea la dirección que este reenvía.
- Las reglas de Application Gateway comparan `RemoteAddr`, la dirección de
  la conexión, y su `IPMatch` solo admite IPv4; los bloqueos IPv6 se
  excluyen como no compatibles.
- La documentación de referencia de Front Door no indica si `IPMatch`
  admite IPv6, por lo que allí también se excluyen los bloqueos IPv6 salvo
  que se active `azure_ipv6`; pruébelo en su política antes de activarlo,
  ya que una escritura rechazada también detiene los bloqueos IPv4.

Límites: 100 reglas personalizadas por política en ambos, compartidas con
sus propias reglas; 600 rangos IP por regla personalizada (Front Door) y
540 por condición de coincidencia en Application Gateway (600 con CRS 3.2 o
DRS). `azure_values_per_rule` es 600 en Front Door y 540 en Application
Gateway por defecto (como máximo 600), y las prioridades de Application
Gateway van de 1 a 100. El proveedor se niega a escribir más de
`azure_max_rules` x `azure_values_per_rule` entradas (6.000 o 5.400 por
defecto); mantenga `max_entries` dentro de ese límite.

## La IP real del cliente detrás de un perímetro {#the-real-client-ip-behind-an-edge}

Detrás de un perímetro, la conexión procede del perímetro: cada bloqueo
recaería sobre la dirección del propio perímetro. Construya los visitantes
con `VisitorFactory.for_edge()` y páselo al middleware. Así, Shieldon lee
el cliente desde la cabecera del perímetro, únicamente cuando la conexión
procede de los rangos publicados del perímetro (o de los `proxies` que
usted enumere, como su propio balanceador de carga entre el perímetro y el
servidor), recorriendo `X-Forwarded-For` desde la derecha. Un solo
perímetro a la vez: los perímetros envían cabeceras distintas.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Perímetro | Cabecera | Rangos de confianza |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Los rangos IP de Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | Los servidores de CloudFront orientados al origen (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, menos la dirección propia del balanceador de carga | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | La etiqueta de servicio `AzureFrontDoor.Backend` |

- El balanceador de carga de Google añade `client, load-balancer` a
  `X-Forwarded-For`, de modo que la factoría salta una entrada tras cada
  salto procedente de los rangos de Google, y solo entonces.
- `X-Azure-SocketIP` es la dirección que comparan las reglas `SocketAddr`
  de Front Door; `X-Azure-ClientIP`, que el cliente puede escribir, nunca
  se lee.
- Un Application Load Balancer de AWS no tiene rangos publicados: añada sus
  subredes a `proxies`. Detrás de CloudFront y un ALB, la factoría confía
  en ambos.
- Los rangos se distribuyen con Shieldon, junto con su fecha de
  publicación, y nunca se descargan durante una petición. Para usar unos
  más recientes, descargue la lista de Cloudflare o de AWS
  (`EdgeRanges.SOURCES`) desde una tarea semanal, analícela con
  `EdgeRanges.parse(edge, body)` y guárdela con
  `EdgeRanges.write(edge, ranges, updated, source, directory)`; el archivo
  de etiquetas de servicio de Azure cambia de ubicación cada semana y se
  descarga a mano (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)`
  da preferencia a ese archivo sobre los datos incluidos. Google documenta
  sus rangos solo en texto, por lo que cambian con una nueva versión de
  Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

La cabecera del perímetro solo afecta al `Visitor` propio de Shieldon:
configure también la gestión de proxies de su framework (`ProxyFix` de
Werkzeug, `SECURE_PROXY_SSL_HEADER` de Django, `--forwarded-allow-ips` de
Uvicorn) para el resto de la aplicación. Con un balanceador de carga entre
el perímetro y su aplicación, consulte
[Ejecución en varios servidores](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Véase también {#see-also}

- [fail2ban](fail2ban.md): bloqueo en un único servidor al que se accede
  directamente, sin perímetro.
- [Bloqueos, autorizaciones y limpieza](actions.md): los bloqueos que se
  envían.
