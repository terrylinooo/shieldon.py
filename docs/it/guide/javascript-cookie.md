# Il cookie JavaScript

[Tutta la documentazione](README.md)

`CookieFilter` sottopone a una sfida i client che non eseguono JavaScript.
Questa pagina spiega come attivarlo, lo script che imposta il cookie, quali
richieste lo trasportano (AJAX, applicazioni a pagina singola, altri host,
client API) e cosa il filtro non ferma.

## Attivazione {#turning-it-on}

1. Aggiungi `CookieFilter` alla pipeline, dopo il filtro di frequenza:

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

2. Stampa il suo script nel `<head>` di ogni pagina protetta dal firewall,
   prima dei tuoi script. `cookie_filter.script(nonce)` lo restituisce,
   con il nonce della tua Content-Security-Policy se ne passi uno:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Si tratta di un unico script inline, che imposta il cookie per 30 giorni:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   In un template, renderizza la stringa senza escape
   (`{{ cookie_script|safe }}` in Jinja e Django, `Markup(...)` in Flask).

Il browser invia quindi il cookie a ogni richiesta verso lo stesso host,
comprese le chiamate `fetch` e XHR dalla pagina, che quindi superano il
controllo. Una richiesta priva del cookie viene conteggiata per client:
`limit` richieste (5) entro `window` secondi (un'ora) passano, poiché alla
prima visita il cookie non è ancora presente; la successiva viene
sottoposta a una sfida e il client viene bannato come qualsiasi altro
visitatore sottoposto a una sfida.

## AJAX e API {#ajax-and-apis}

Ciò che conta è se il client ha eseguito lo script, non se la richiesta è
AJAX:

| Richiesta | Ha il cookie? |
|---|---|
| `fetch` / XHR / htmx da una pagina che ha stampato lo script | Sì, sullo stesso host. |
| Un'applicazione a pagina singola il cui HTML non è renderizzato dalla tua app Python, sullo stesso host | Solo se l'app imposta il cookie autonomamente (vedi sotto). |
| Un front-end su un altro host (`app.example.com` che chiama `api.example.com`) | No: il cookie è impostato solo per l'host della pagina. |
| curl, app mobili, webhook, altri server, client API | No. |

I client privi del cookie vengono sottoposti a una sfida dopo `limit`
richieste, e un client API non può risolvere la sfida. Tieni quindi le
rotte per questi client fuori dal middleware del firewall: avvolgi solo la
parte del sito che serve pagine e monta l'API accanto a essa (consulta
[Punti di montaggio](middleware.md#mount-points)). Le fasi si applicano a
ogni richiesta che il middleware vede, quindi il filtro non può essere
disattivato solo per alcune rotte.

## Un front-end non renderizzato dalla tua app {#a-front-end-not-rendered-by-your-app}

Un front-end che la tua app Python non renderizza imposta lo stesso cookie
prima della sua prima richiesta, con il `name` e il `value` che hai
passato al filtro:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Cosa non ferma {#what-it-does-not-stop}

Il cookie non contiene alcun segreto e non può essere `HttpOnly`, poiché è
JavaScript a scriverlo. Un bot che lo imposta manualmente passa: il filtro
elimina solo i client che non eseguono alcuno script, e il filtro di
frequenza continua comunque a conteggiare tutti.

## Vedi anche {#see-also}

- [Come funziona](how-it-works.md#filters): gli altri filtri.
- [Driver CAPTCHA](captcha.md): cosa vede un client sottoposto a una sfida.
