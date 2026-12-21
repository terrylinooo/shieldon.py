# La cookie de JavaScript

[Toda la documentación](README.md)

`CookieFilter` desafía a los clientes que no ejecutan JavaScript. Esta
página explica cómo activarlo, el script que establece la cookie, qué
peticiones la llevan (AJAX, aplicaciones de una sola página, otros hosts,
clientes de API) y qué no detiene el filtro.

## Cómo activarlo {#turning-it-on}

1. Añada `CookieFilter` al pipeline, después del filtro de frecuencia:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. Imprima su script en el `<head>` de cada página que protege el firewall,
   antes de sus propios scripts. `cookie_filter.script(nonce)` lo devuelve,
   con su nonce de Content-Security-Policy si le pasa uno:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Es un único script en línea, que establece la cookie durante 30 días:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   En una plantilla, renderice la cadena sin escapar
   (`{{ cookie_script|safe }}` en Jinja y Django, `Markup(...)` en Flask).

El navegador envía entonces la cookie con cada petición al mismo host,
incluidas las llamadas `fetch` y XHR desde la página, por lo que pasan el
filtro. Toda petición sin ella se contabiliza por cliente: `limit` de ellas
(5) en `window` segundos (una hora) pasan, ya que una primera visita aún no
tiene cookie; la siguiente recibe un desafío y el cliente es bloqueado como
cualquier otro visitante desafiado.

## AJAX y API {#ajax-and-apis}

Lo que importa es si el cliente ejecutó el script, no si la petición es
AJAX:

| Petición | ¿Tiene la cookie? |
|---|---|
| `fetch` / XHR / htmx desde una página que imprimió el script | Sí, en el mismo host. |
| Una aplicación de una sola página cuyo HTML no renderiza su aplicación Python, en el mismo host | Solo si la aplicación establece la cookie por sí misma (más abajo). |
| Un front-end en otro host (`app.example.com` llamando a `api.example.com`) | No: la cookie se establece solo para el host de la página. |
| curl, aplicaciones móviles, webhooks, otros servidores, clientes de API | No. |

Los clientes sin la cookie reciben un desafío tras `limit` peticiones, que
un cliente de API no puede resolver. Por ello, mantenga las rutas para esos
clientes fuera del middleware del firewall: envuelva solo la parte de su
sitio que sirve páginas y monte la API junto a ella (consulte
[Puntos de montaje](middleware.md#mount-points)). Las etapas se aplican a
cada petición que ve el middleware, por lo que el filtro no puede
desactivarse solo para algunas rutas.

## Un front-end no renderizado por su aplicación {#a-front-end-not-rendered-by-your-app}

Un front-end que su aplicación Python no renderiza establece la misma
cookie antes de su primera petición, con el `name` y el `value` que usted
le dio al filtro:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Qué no detiene {#what-it-does-not-stop}

La cookie no contiene ningún secreto y no puede ser `HttpOnly`, ya que la
escribe JavaScript. Un bot que la establezca manualmente pasa: el filtro
solo descarta a los clientes que no ejecutan ningún script, y el filtro de
frecuencia sigue contando a todo el mundo.

## Véase también {#see-also}

- [Cómo funciona](how-it-works.md#filters): los demás filtros.
- [Controladores de CAPTCHA](captcha.md): lo que ve un cliente desafiado.
