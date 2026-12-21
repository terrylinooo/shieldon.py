# Das JavaScript-Cookie

[Gesamte Dokumentation](README.md)

`CookieFilter` fordert Clients mit einer Challenge auf, die kein JavaScript
ausführen. Diese Seite beschreibt das Aktivieren des Filters, das Skript,
das das Cookie setzt, welche Anfragen es mitsenden (AJAX, Single-Page-Apps,
andere Hosts, API-Clients) und was der Filter nicht aufhält.

## Aktivieren {#turning-it-on}

1. Fügen Sie `CookieFilter` der Pipeline hinzu, nach dem Frequenzfilter:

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

2. Geben Sie sein Skript im `<head>` jeder Seite aus, die die Firewall
   schützt, vor Ihren eigenen Skripten. `cookie_filter.script(nonce)`
   liefert es zurück, mit Ihrer Content-Security-Policy-Nonce, wenn Sie
   eine übergeben:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Es handelt sich um ein einzelnes Inline-Skript, das das Cookie für
   30 Tage setzt:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   Geben Sie den String in einem Template unmaskiert aus
   (`{{ cookie_script|safe }}` in Jinja und Django, `Markup(...)` in Flask).

Der Browser sendet das Cookie dann bei jeder Anfrage an denselben Host mit,
einschließlich `fetch`- und XHR-Aufrufen von der Seite, sodass diese
durchgehen. Anfragen ohne dieses Cookie werden pro Client gezählt: `limit`
solcher Anfragen (5) innerhalb von `window` Sekunden (eine Stunde) gehen
durch, da ein erster Besuch noch kein Cookie hat; die nächste Anfrage
erhält eine Challenge, und der Client wird wie jeder andere herausgeforderte
Besucher gesperrt.

## AJAX und APIs {#ajax-and-apis}

Entscheidend ist, ob der Client das Skript ausgeführt hat, nicht ob es sich
um eine AJAX-Anfrage handelt:

| Anfrage | Hat das Cookie? |
|---|---|
| `fetch` / XHR / htmx von einer Seite, die das Skript ausgegeben hat | Ja, auf demselben Host. |
| Eine Single-Page-App, deren HTML nicht von Ihrer Python-App gerendert wird, auf demselben Host | Nur, wenn die App das Cookie selbst setzt (siehe unten). |
| Ein Frontend auf einem anderen Host (`app.example.com` ruft `api.example.com` auf) | Nein: Das Cookie wird nur für den Host der Seite gesetzt. |
| curl, mobile Apps, Webhooks, andere Server, API-Clients | Nein. |

Clients ohne Cookie erhalten nach `limit` Anfragen eine Challenge, die ein
API-Client nicht lösen kann. Halten Sie Routen für solche Clients daher aus
der Middleware der Firewall heraus: Umschließen Sie nur den Teil Ihrer
Website, der Seiten ausliefert, und binden Sie die API daneben ein (siehe
[Mount-Points](middleware.md#mount-points)). Die Stufen gelten für jede
Anfrage, die die Middleware sieht, sodass der Filter nicht nur für
einzelne Routen abgeschaltet werden kann.

## Ein Frontend, das nicht von Ihrer App gerendert wird {#a-front-end-not-rendered-by-your-app}

Ein Frontend, das Ihre Python-App nicht rendert, setzt vor seiner ersten
Anfrage dasselbe Cookie, mit dem `name` und dem `value`, die Sie dem Filter
übergeben haben:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Was der Filter nicht aufhält {#what-it-does-not-stop}

Das Cookie enthält kein Geheimnis und kann nicht `HttpOnly` sein, da
JavaScript es schreibt. Ein Bot, der es manuell setzt, kommt durch: Der
Filter sortiert nur Clients aus, die überhaupt kein Skript ausführen, und
der Frequenzfilter zählt weiterhin jeden.

## Siehe auch {#see-also}

- [Funktionsweise](how-it-works.md#filters): die weiteren Filter.
- [CAPTCHA-Treiber](captcha.md): was ein herausgeforderter Client sieht.
