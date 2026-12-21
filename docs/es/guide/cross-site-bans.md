# Bloquear peticiones hechas para otros sitios

[Toda la documentación](README.md)

El [honeypot](honeypot.md) y las [sondas de escáneres](scanner-probes.md)
bloquean a un cliente por solicitar una URL que ningún visitante de su sitio
pide. Esta página explica por qué una petición que un navegador hizo para
otro sitio se deniega pero no se bloquea por defecto, qué detecta el
interruptor que también bloquea esas peticiones y cuál es su coste.

## El riesgo {#the-risk}

Ambas URL son públicas, así que cualquiera puede incluir una en una página:
un `<img src="https://your-site/.env">` en un foro hace que el navegador de
cada lector la solicite, desde la dirección del lector. Bloquear esas
peticiones permitiría que cualquier página hiciera bloquear a sus
visitantes.

## Qué envían los navegadores {#what-browsers-send}

Los navegadores indican de dónde procede una petición en `Sec-Fetch-Site`:

| Valor | Petición |
|---|---|
| `same-origin` | Desde sus propias páginas. |
| `none` | Una dirección escrita o un marcador. |
| `same-site` | Desde otro origen del mismo sitio (un subdominio hermano). |
| `cross-site` | Desde cualquier otro sitio. |

Por defecto, una petición hecha para otro sitio u origen (`cross-site` o
`same-site`) se deniega, pero no bloquea a nadie. Cada etapa tiene un
interruptor para bloquear también esas peticiones, ambos desactivados por
defecto:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Los ajustes en tiempo de ejecución `honeypot.ban_cross_site` y
`probes.ban_cross_site` contienen los mismos interruptores; consulte
[Configuración](configuration.md#run-time-settings).

## El interruptor {#the-switch}

- **Desactivado** (por defecto): nadie puede hacer que sus visitantes sean
  bloqueados incrustando la URL. Sin embargo, la cabecera es lo que declara
  el cliente, por lo que un escáner que envíe `Sec-Fetch-Site: cross-site`
  en cada petición es denegado cada vez y nunca bloqueado.
- **Activado**: esos escáneres son bloqueados, y también lo es cualquier
  visitante cuyo navegador haya sido inducido por una página a solicitar la
  URL (una imagen, un ping de enlace, una precarga, un enlace seguido), en
  cualquier sitio, mientras esa página siga publicada.

El interruptor solo atrapa a un escáner ingenuo que falsifique
`cross-site`. Uno que envíe lo mismo que una dirección escrita
(`Sec-Fetch-Site: none` con `Sec-Fetch-Dest: document`) es denegado cada
vez, pero nunca bloqueado, sin importar cómo esté configurado el
interruptor: una persona que pega la URL envía las mismas cabeceras.

## Por qué hay dos interruptores {#why-there-are-two-switches}

Los interruptores están separados porque lo que está en juego también lo
está. Una ruta de sonda es conocida por todo el mundo, así que cualquier
página puede incrustar una. Una trampa del honeypot está oculta en sus
scripts, y una página primero tiene que leer su bundle para encontrar una;
activar el interruptor del honeypot cuesta menos. Deje desactivado el de
las sondas a menos que esos escáneres le molesten más que ese riesgo.

Un navegador demasiado antiguo para enviar `Sec-Fetch-*` (Safari anterior
a 2023) es bloqueado en cualquier caso, como un escáner.

## Véase también {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): los otros accesos que el
  honeypot deniega sin bloquear.
- [Sondas de escáneres](scanner-probes.md#hits-that-do-not-ban).
