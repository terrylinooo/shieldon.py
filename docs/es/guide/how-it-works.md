# Cómo funciona

[Toda la documentación](README.md)

Esta página explica qué hace Shieldon con una petición: los términos que
utiliza, las capas en las que defiende, el pipeline de inspección por el que
pasa cada petición, los veredictos a los que puede llegar, las reglas y
filtros que los emiten y los bloqueos resultantes. Las páginas enlazadas
desde aquí cubren cada parte en detalle.

## Términos {#terms}

| Término | Significado |
|---|---|
| Etapa | Un paso del pipeline de inspección: una regla o un filtro. |
| Regla | Una etapa que decide a partir de la apariencia de la petición (su dirección, agente de usuario, cabeceras, ruta). |
| Filtro | Una etapa que decide a partir de cómo se comporta el cliente a lo largo del tiempo (sus contadores). |
| Componente | Una etapa construida a partir de datos en lugar de código (condiciones y una acción); consulte [Componentes de reglas](rule-components.md). |
| Veredicto | Lo que decide una etapa: permitir (allow), denegar (deny), desafiar (challenge) o poner en cola (queue). |
| Bloqueada | Una petición que recibió cualquier veredicto distinto de permitir. |
| Rastreador de confianza | Un rastreador de buscadores (Google, Bing y otros) verificado mediante DNS. |
| Bloqueo temporal | Un bloqueo que comienza cuando una etapa (normalmente un filtro) desafía a un visitante; termina al cabo de un tiempo o cuando el visitante resuelve el CAPTCHA. |
| Bloqueo permanente | Un bloqueo que nunca termina por sí solo y que un CAPTCHA no puede levantar: un bloqueo escalado, un bloqueo manual sin caducidad o un bloqueo solicitado por una etapa sin caducidad. Estos, junto con los bloqueos manuales con caducidad, pueden enviarse a los [firewalls perimetrales](edge-firewalls.md). |
| Bloqueo manual | Un bloqueo que su código crea con `BanIp`, con o sin caducidad. Un CAPTCHA no puede levantarlo. |
| Bloqueo solicitado por una etapa | Un bloqueo que una etapa pide al denegar, como el del honeypot: durante un día por defecto, o sin caducidad. |

## Capas {#layers}

![Capas de Shieldon: las peticiones pasan por la lista de bloqueo perimetral (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) que descarta a los clientes bloqueados, luego por una capa opcional de servidor con fail2ban, y después por el middleware ASGI o WSGI y el pipeline de inspección de su aplicación Python, que devuelve allow, deny 403, challenge CAPTCHA o queue 503; los bloqueos que caducan permanecen en la aplicación, mientras que los bloqueos permanentes (por escalado, desactivado por defecto) y los bloqueos manuales se envían al servicio perimetral y pueden escribirse en un registro para fail2ban.](../../images/layers.svg)

Shieldon defiende por capas. De fuera hacia dentro, una petición se
encuentra con:

- **Perimetral (Edge).** Cloudflare, AWS WAF, Google Cloud Armor o Azure
  WAF, delante del servidor. Los bloqueos permanentes pueden enviarse allí,
  de modo que un cliente bloqueado se descarta antes de costarle nada al
  servidor. Detrás de un servicio perimetral, Shieldon lee la dirección real
  del cliente desde la cabecera de dicho servicio. Consulte
  [Firewalls perimetrales](edge-firewalls.md).
- **Servidor** (opcional). fail2ban, entre el servicio perimetral y la
  aplicación. Shieldon nunca modifica el firewall propio del servidor, pero
  unas pocas líneas de su código pueden escribir cada bloqueo permanente en
  un registro que fail2ban lee, para que el firewall del servidor descarte
  al cliente antes de que se ejecute Python. Esto conviene a un único
  servidor al que los visitantes acceden directamente; detrás de un servicio
  perimetral, el servidor solo ve la dirección del servicio perimetral.
  Consulte [fail2ban](fail2ban.md).
- **Aplicación.** El middleware se ejecuta delante de su código. Sus reglas
  deciden según el aspecto de la petición y sus filtros según el
  comportamiento del cliente; un cliente sospechoso recibe un CAPTCHA y un
  bloqueo temporal, y uno que insiste puede ser bloqueado de forma
  definitiva.

## El pipeline de inspección {#the-inspection-pipeline}

![Cómo avanza una petición por el pipeline de inspección: las etapas se ejecutan en orden, primero la regla de IP y las reglas almacenadas, luego los rastreadores de confianza, el honeypot, las sondas de escáneres y el resto de reglas, y después los filtros; la primera etapa que devuelve un veredicto decide; allow deja pasar la petición a la aplicación, deny responde 403, challenge muestra un CAPTCHA e inicia un bloqueo temporal, queue responde 503; una petición que ninguna etapa decide queda permitida.](../../images/pipeline.svg)

Cada petición se convierte en un `Visitor` (IP, agente de usuario,
cabeceras, sesión, método, ruta), construido por `VisitorFactory` a partir
del environ de WSGI o del scope de ASGI. El `Firewall` lo pasa por el
`InspectionPipeline`: las etapas que usted enumera, en orden. La primera
etapa que devuelve un veredicto decide; un visitante que supera todas las
etapas queda permitido.

El orden en el que tienen sentido las etapas propias de Shieldon
(`BuiltinStages.CLASSES`), y el orden predeterminado del paquete PHP:

| Etapa | Activada en los valores predeterminados del paquete PHP | A partir de qué decide |
|---|---|---|
| `IpRule` | Sí | Las listas de IP permitidas y denegadas. |
| `RuleListRule` | Sí | Las autorizaciones y bloqueos almacenados en la base de datos. |
| `TrustedBotRule` | Sí | Rastreadores de confianza: motores de búsqueda, verificados por DNS. |
| `HoneypotRule` | Sí (no hace nada hasta que existe el archivo trampa) | Una petición a una [URL señuelo](honeypot.md). |
| `ProbeRule` | Sí | Una ruta que prueban los [escáneres de vulnerabilidades](scanner-probes.md). |
| `UserAgentRule` | Sí | El agente de usuario. |
| `HeaderRule` | Sí (sus listas empiezan vacías) | Las cabeceras de la petición. |
| `RdnsRule` | No | El nombre DNS inverso del cliente. |
| `FrequencyFilter` | Sí | Cuántas peticiones ha enviado el cliente. |
| `CookieFilter` | No | Si el cliente ejecutó el script de la [cookie de JavaScript](javascript-cookie.md). |
| `RefererFilter` | No | Peticiones sin `Referer`. |
| `MultiSessionFilter` | No | Sesiones por cliente. |
| `SessionLimitFilter` | No | Visitantes en línea simultáneos. |

En Python, el pipeline contiene exactamente las etapas que usted enumera.
Mantenga las reglas antes que los filtros: una IP permitida o un rastreador
de confianza se salta todas las etapas posteriores a su regla. `OrderJudge`
comprueba un orden e indica los errores que encuentra; consulte
[Componentes de reglas](rule-components.md#the-order-check). Una petición
que ninguna etapa decide obtiene `Verdict.undecided_allow()`, que es un
permitir: compruebe un veredicto con `verdict.is_allowed()`, nunca
comparándolo con `Verdict.allow()`.

## Veredictos {#verdicts}

| Veredicto | Qué recibe el visitante del middleware |
|---|---|
| allow | Su aplicación. |
| deny | Una página 403. |
| challenge | Una página 403 con un [CAPTCHA](captcha.md). Resolverlo levanta el bloqueo temporal del visitante, reinicia sus contadores y lo devuelve a la página que solicitó. |
| queue | Una página 503 que indica que el sitio está ocupado (el límite de usuarios en línea). |

`Retry-After` también se envía con las páginas 403 cuando el bloqueo tiene
fin, a propósito: un bloqueo temporal termina, y es la cabecera que los
clientes ya interpretan como «vuelva más tarde». Para un visitante que acaba
de disparar un filtro, corresponde a la duración del bloqueo temporal, no a
la ventana del filtro.

Los códigos internos de motivo (como `minutely_limit`) nunca se muestran
salvo que pase `DefaultPages(show_reason=True)`: es útil para soporte, pero
le revela a un scraper qué límite alcanzó. Consulte
[Configuración](configuration.md#the-pages-visitors-see).

## Reglas {#rules}

Las **reglas** deciden a partir de la apariencia de la petición:

- `IpRule`: direcciones IPv4 e IPv6 y rangos CIDR. Prevalece la lista de
  permitidos; `deny_all=True` deniega a todo el que no esté permitido.
- `RuleListRule`: las autorizaciones y bloqueos almacenados en la base de
  datos (autorizaciones y bloqueos manuales, bloqueos temporales y los
  bloqueos solicitados por etapas). Pásele un `Escalation` para convertir
  los bloqueos temporales en permanentes (véase más abajo).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook y Twitter, además
  de cualquier rastreador que añada, verificados mediante DNS inverso y
  directo. Se permite a los rastreadores de confianza; se deniega a los
  impostores que usan su agente de usuario. Cada resultado se recuerda por
  dirección, y las direcciones nuevas se verifican dentro de un presupuesto
  de consultas por cliente y en total, de modo que una avalancha de
  rastreadores falsos no pueda retener a todos los workers en consultas DNS.
- `HoneypotRule`: bloquea a un cliente que solicita una URL señuelo;
  consulte [Honeypot](honeypot.md).
- `ProbeRule`: deniega las rutas que prueban los escáneres de
  vulnerabilidades, como `/.env` o `/wp-login.php`, y bloquea al cliente que
  insiste; consulte [Sondas de escáneres](scanner-probes.md).
- `UserAgentRule`: fragmentos de agentes de usuario a denegar y,
  opcionalmente, un agente de usuario vacío.
- `HeaderRule`: valores de cabeceras a denegar y cabeceras que todo
  navegador envía y que una petición debe incluir.
- `RdnsRule`: deniega nombres de host bajo los dominios que indique y,
  opcionalmente, clientes sin nombre de host o cuyo nombre de host no
  resuelve de vuelta. Realiza una consulta DNS en cada petición (cacheada
  por dirección cuando le pasa un `CachedResolver`) sin presupuesto de
  consultas, así que úsela solo detrás de algo que limite ese tráfico, como
  un CDN o un límite de tasa en el proxy.

[Configuración](configuration.md#the-stages) enumera las opciones de cada
regla.

## Filtros {#filters}

Los **filtros** cuentan lo que hace cada cliente y desafían a quien supera
un límite:

- `FrequencyFilter`: peticiones por segundo, minuto, hora y día (`None`, el
  valor predeterminado, desactiva un límite).
- `CookieFilter`: una cookie establecida mediante JavaScript; consulte
  [La cookie de JavaScript](javascript-cookie.md).
- `RefererFilter`: peticiones sin `Referer`.
- `MultiSessionFilter`: sesiones distintas por cliente. Pase al middleware
  una función `session_id`; consulte [Middleware y frameworks](middleware.md#sessions).
- `SessionLimitFilter`: visitantes en línea a la vez. En lugar de un
  desafío, el visitante que supera el límite se pone en cola (un 503). Los
  visitantes se cuentan por sesión, por lo que un bot que descarta su cookie
  de sesión ocupa una plaza nueva en cada petición: mantenga el filtro de
  frecuencia delante.

Un cliente es una dirección IPv4 o una red IPv6 (un `/64` por defecto,
`ipv6_prefix`). Los contadores se guardan en el almacén de contadores, que
todos los workers deben compartir: `SqlCounterStore`, o `CacheCounterStore`
sobre una caché propia. Consulte [Almacenamiento](storage.md#counter-stores).

## Bloqueos {#bans}

- **Bloqueos temporales.** Pase al `Firewall` un `TemporaryBans` y un
  visitante al que una etapa (normalmente un filtro) desafía queda
  bloqueado durante sus `seconds` (una hora) y ve el CAPTCHA en cada
  petición hasta que lo resuelve o termina el bloqueo. Sin él, el desafío
  dura solo lo que dure la ventana que se disparó.
- **Escalado** (desactivado salvo que pase a `RuleListRule` un
  `Escalation`). Un visitante bloqueado que sigue enviando peticiones en
  rápida sucesión queda bloqueado de forma permanente: `attempts` (10)
  peticiones, cada una como máximo `within` (5) segundos después de la
  anterior; una pausa mayor que `reset_after` (1.800) segundos reinicia la
  cuenta. Cuesta una escritura en la base de datos por cada petición de un
  visitante bloqueado. Úselo con precaución: un bloqueo permanente nunca
  caduca, y las personas reales también pueden dispararlo (alguien que
  recarga la página del desafío, una aplicación de una sola página que lanza
  varias peticiones por vista, muchos usuarios detrás de una misma IP
  compartida, rastreadores de redes sociales que obtienen un enlace varias
  veces). Las respuestas al CAPTCHA no cuentan: el middleware recibe el
  formulario del desafío sin inspeccionarlo.
- **Bloqueos manuales**: se crean con `BanIp` y se levantan con `UnbanIp`;
  consulte [Bloqueos, autorizaciones y la limpieza](actions.md). Un CAPTCHA
  no puede levantarlos.
- **Bloqueos solicitados por una etapa.** El [honeypot](honeypot.md) y las
  [sondas de escáneres](scanner-probes.md) bloquean al cliente por sí
  mismos, durante un día por defecto, mediante el `RequestedBans` que usted
  pasa al `Firewall`; una [etapa propia](extending.md#asking-for-a-ban)
  también puede hacerlo.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Los bloqueos los lee `RuleListRule`. Si no está en el pipeline, los
bloqueos temporales se siguen guardando pero nada actúa sobre ellos, así que
deje fuera también `TemporaryBans`. Los bloqueos permanentes pueden enviarse
a los [firewalls perimetrales](edge-firewalls.md) y a [fail2ban](fail2ban.md).

## Consulte también {#see-also}

- [Componentes de reglas](rule-components.md): ordenar las etapas,
  activarlas o desactivarlas y construir las suyas a partir de datos.
- [Configuración](configuration.md): cada opción de las reglas, filtros y
  bloqueos.
- [Limitaciones conocidas](known-limitations.md).
