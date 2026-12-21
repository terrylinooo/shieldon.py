# Controladores de CAPTCHA

[Toda la documentación](README.md)

Un visitante desafiado ve una página con un CAPTCHA. Resolverlo levanta su
bloqueo temporal y reinicia los contadores de los filtros, de modo que la
siguiente petición pasa. Esta página compara los controladores, explica
cómo conservan sus tokens los autoalojados y detalla la prueba de trabajo
y el rompecabezas deslizante: qué demuestra cada uno, qué no detiene y
cuál es su coste.

## Elegir un controlador {#choosing-a-driver}

Pase a `Guard` el controlador que resuelve un visitante desafiado, junto
con el `ResolveChallenge` que comprueba las respuestas:

| Controlador | Qué hace el visitante | Tercero |
|---|---|---|
| `ImageCaptcha` | Escribe los caracteres de una imagen. | Ninguno. |
| `ProofOfWorkCaptcha` | Nada: el navegador trabaja un instante y envía el formulario por sí solo. | Ninguno. |
| `SliderCaptcha` | Arrastra una pieza de rompecabezas hasta el hueco de una imagen (o usa las teclas de flecha). | Ninguno. |
| `ReCaptcha`, `ReCaptchaV3` | Marca la casilla de Google, o nada (v3 evalúa en segundo plano). | Google. |
| `Turnstile` | Normalmente nada; Cloudflare decide. | Cloudflare. |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- Los controladores de imagen y de rompecabezas deslizante dibujan sus imágenes con un
  pequeño codificador PNG de la biblioteca estándar; no hay nada que
  instalar.
- Con `ReCaptchaV3`, un visitante con puntuación inferior a `min_score`
  (0.5) no tiene un rompecabezas alternativo y sigue viendo «la
  comprobación ha fallado» hasta que expira el bloqueo, así que no confíe
  únicamente en él para páginas a las que la gente deba poder acceder.
- Los scripts de los proveedores deben estar permitidos por su
  Content-Security-Policy; pase su nonce en las `FormOptions` que devuelve
  `Guard(form_options=...)` (consulte
  [Configuración](configuration.md#the-pages-visitors-see)).
- Para añadir un controlador propio, consulte
  [Extensión](extending.md#your-own-captcha).

## El formulario del desafío {#the-challenge-form}

El formulario del middleware envía un POST a `/shieldon/challenge` (bajo el
punto de montaje de la aplicación; `Guard(challenge_path=...)` lo cambia)
con la página a la que volver en el campo `return`, y redirige allí una vez
resuelto. El middleware responde a ese POST por sí mismo sin
inspeccionarlo, igual que la ruta del desafío del paquete PHP, de modo que
una respuesta nunca cuenta en contra del visitante (ni para los filtros ni
para la escalada) y nunca se registra como una visita bloqueada. No
necesita sesión ni token CSRF: solo actúa para la IP que hace la petición,
y solo después de un CAPTCHA resuelto.

Cada respuesta le cuesta al servidor una comprobación; los tokens de los
controladores autoalojados son válidos para un solo intento, y el límite
de fallos del rompecabezas deslizante (más abajo) frena a un cliente tras unas pocas
respuestas erróneas. El paquete PHP limita su ruta del desafío a 10
respuestas por minuto; el middleware no puede hacerlo, así que, para acotar
la frecuencia con la que un cliente puede responder, establezca en su proxy
un límite de tasa para las peticiones POST a la ruta del desafío (por
ejemplo, `limit_req` de nginx).

## Tokens autoalojados {#self-hosted-tokens}

Los tres controladores autoalojados no mantienen sesión: el formulario
lleva un token vinculado a la IP del visitante, válido para un único
intento y gastado en el almacén de contadores. Se firma con el `secret`
que usted le da al controlador, de al menos 16 bytes, guardado en el
servidor. En varios servidores, cada uno necesita el mismo secreto y el
mismo almacén de contadores; consulte
[Ejecución en varios servidores](several-servers.md).

## Prueba de trabajo {#proof-of-work}

La prueba de trabajo (`ProofOfWorkCaptcha`) sigue el enfoque de
[ALTCHA](https://altcha.org/): la página publica el SHA-256 de una sal
aleatoria y un número secreto, y un script en el navegador prueba números
hasta encontrarlo y luego envía el formulario; el servidor comprueba la
respuesta con un solo hash. El script va en línea en la página, también en
páginas HTTP; no hay archivo externo, cookie ni seguimiento.

- Lo que demuestra es que el cliente ejecuta JavaScript; quemar CPU no es
  el objetivo. Un resolvedor automatizado (la misma búsqueda en código
  nativo) paga unos pocos milisegundos por token, y resolverlo levanta el
  desafío y reinicia los contadores de los filtros, por lo que ese cliente
  solo queda frenado por un límite de tasa sobre las respuestas; la
  escalada tampoco lo atrapa. Para detener a los scrapers, use
  `ImageCaptcha`, `Turnstile` o `ReCaptcha`.
- `max_number` fija la dificultad, el máximo de números que prueba el
  navegador (de 1.000 a 10.000.000). En el peor caso con el valor por
  defecto, 250.000: unos 0,3 segundos en Chrome de escritorio, de 1 a 1,5
  segundos en un teléfono de gama media y unos 3 en uno antiguo de gama
  baja; la media es la mitad de eso. Duplicar `max_number` duplica todos
  los tiempos.
- Con una Content-Security-Policy, pase su nonce en `FormOptions` o el
  script quedará bloqueado. El CAPTCHA de imagen no necesita ningún script.
- Tras un intento fallido espera a que el visitante pulse el botón en
  lugar de enviar el formulario por sí mismo.

## Rompecabezas deslizante {#slider-puzzle}

El rompecabezas deslizante (`SliderCaptcha`) sigue la interacción de
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): se recorta
un hueco con forma de pieza de rompecabezas en una imagen, y el visitante arrastra
la pieza hasta él con un ratón, un dedo o un lápiz, o la mueve con las
teclas de flecha y pulsa Enter o el botón. Al soltar se bloquea el tirador
y el formulario se envía un instante después; nada parece válido antes de
que el servidor lo haya comprobado.

### Qué no detiene {#what-it-does-not-stop}

Su ventaja frente al CAPTCHA de imagen es la usabilidad en pantallas
táctiles, nada más:

- **Adivinación a ciegas.** Un script que nunca mire la imagen y envíe
  cualquier x dentro del alcance acierta en (2 x tolerance + 1) / positions
  de sus intentos: alrededor de un 5 % con los valores por defecto. El
  controlador rechaza ajustes por encima del 6 % (`MAX_BLIND_RATE`). Cada
  acierto levanta el desafío y reinicia los contadores.
- **Encontrar el hueco.** Es claramente visible en la imagen. El sombreado
  del hueco cambia en cada renderizado, lo que invalida una comparación de
  múltiplo fijo; aun así, la coincidencia de plantillas, la detección de
  bordes o un modelo de visión lo encuentran. Puede recortarse a su derecha
  un señuelo más tenue de otra forma: obliga a las personas a fijarse en la
  forma y no aporta nada frente a las máquinas.
- **Arrastres falsificados.** Las comprobaciones del arrastre (al menos
  `min_duration` ms, 300 por defecto; un rastro de puntero que no sea una
  línea recta perfecta a velocidad uniforme) las hace el navegador del
  visitante, y una respuesta con teclado no tiene rastro alguno, por lo que
  un bot puede enviar lo que sea válido. Aumentan el coste de escribir un
  script, nada más.

### El límite de fallos {#the-miss-limit}

Lo que frena a un script es el **límite de fallos**: tras `max_misses`
respuestas erróneas (3), un cliente, contado como lo cuentan los filtros
(una dirección IPv4 o una red IPv6 de `ipv6_prefix` bits), espera hasta
`miss_window` segundos (600) y su formulario indica cuántos minutos
faltan. Cada respuesta consume su intento al llegar, antes de comprobarse,
así que las respuestas enviadas a la vez también cuentan. Solo cuentan las
respuestas con un token auténtico, por lo que nadie puede bloquear otra
dirección. Para los scrapers, use `Turnstile` o `ReCaptcha`.

El coste del límite de fallos: **todos los que están detrás de una misma dirección son un solo cliente.**
Los visitantes tras el NAT de un operador, en una oficina o en el /64 de un
centro educativo la comparten; cuando uno de ellos falla tres veces, todos
los visitantes desafiados allí esperan hasta diez minutos. Aumente
`max_misses`, acorte `miss_window` (de 60 a 86.400), fije `max_misses=0`
para desactivar el límite o elija otro controlador para un sitio con
muchos visitantes tras direcciones compartidas.

### Comprobación de una respuesta {#checking-an-answer}

Solo x es secreto y nunca sale del servidor: el token lleva un HMAC de ese
valor, y el servidor comprueba la x enviada y los píxeles situados a
`tolerance` (4, de 1 a 10) de ella. Una respuesta por token, correcta o
errónea.

### Tamaño, imágenes y coste {#size-pictures-and-cost}

La imagen mide `width` por `height` (320 por 160; de 200 a 640 por 100 a
400 píxeles) y la pieza `piece_size` (50; de 30 a 80). Cada `form()`
dibuja dos imágenes PNG en Python puro, insertadas en línea como URI
`data:`: la imagen (256 colores) y la pieza.

`backgrounds` acepta imágenes PNG propias (de como máximo 12 megapíxeles;
alrededor del doble del tamaño del rompecabezas es más que suficiente), recortadas
para encajar. El primer uso de una imagen grande la decodifica; se
conserva una copia escalada al doble del rompecabezas en el proceso y, con
`cache_directory`, en disco, legible únicamente por su propietario, para
que un worker nuevo no vuelva a decodificarla. El directorio se crea si
falta y el usuario del sitio debe poder escribir en él.

### Estilos y accesibilidad {#styles-and-accessibility}

- La imagen se reduce proporcionalmente con la página. Sus estilos
  provienen de `styles()` (el controlador implementa `HasStyles`), que el
  middleware coloca en el `<head>` de la página de desafío; una página
  propia los necesita en su `<style>`. Al igual que con la prueba de
  trabajo, una CSP necesita el nonce.
- El tirador es un `role="slider"` con su valor, sus instrucciones de
  teclado se leen cuando recibe el foco y cada movimiento con el teclado
  activa el botón del formulario. Un visitante que no pueda ver la imagen
  no puede resolverlo: ofrezca en su página de desafío una forma de
  contactar con usted, o elija otro controlador.

## Véase también {#see-also}

- [Cómo funciona](how-it-works.md#bans): el bloqueo temporal que levanta un
  CAPTCHA.
- [Middleware y frameworks](middleware.md#what-the-middleware-answers): la
  página de desafío.
- [Extensión](extending.md#your-own-captcha): un controlador propio.
