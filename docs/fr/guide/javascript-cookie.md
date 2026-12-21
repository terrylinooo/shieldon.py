# Le cookie JavaScript

[Toute la documentation](README.md)

`CookieFilter` soumet à un défi les clients qui n'exécutent pas JavaScript.
Cette page couvre son activation, le script qui définit le cookie, les requêtes
qui le transportent (AJAX, applications monopages, autres hôtes, clients API) et
ce que le filtre ne bloque pas.

## Activation {#turning-it-on}

1. Ajoutez `CookieFilter` au pipeline, après le filtre de fréquence :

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

2. Affichez son script dans le `<head>` de chaque page protégée par le
   pare-feu, avant vos propres scripts. `cookie_filter.script(nonce)` le
   renvoie, avec votre nonce Content-Security-Policy si vous en passez un :

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Il s'agit d'un unique script en ligne, qui définit le cookie pour 30 jours :

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   Dans un gabarit, rendez la chaîne sans échappement (`{{ cookie_script|safe }}`
   dans Jinja et Django, `Markup(...)` dans Flask).

Le navigateur envoie ensuite le cookie avec chaque requête vers le même hôte, y
compris les appels `fetch` et XHR depuis la page, qui passent donc sans
problème. Une requête sans le cookie est comptabilisée par client : `limit`
requêtes de ce type (5) dans un délai de `window` secondes (une heure) passent,
car une première visite n'a pas encore de cookie ; la suivante reçoit un défi,
et le client est banni comme tout autre visiteur soumis à un défi.

## AJAX et API {#ajax-and-apis}

Ce qui importe est de savoir si le client a exécuté le script, et non si la
requête est de type AJAX :

| Requête | Possède le cookie ? |
|---|---|
| `fetch` / XHR / htmx depuis une page ayant affiché le script | Oui, sur le même hôte. |
| Une application monopage dont le HTML n'est pas rendu par votre application Python, sur le même hôte | Uniquement si l'application définit elle-même le cookie (ci-dessous). |
| Un front-end sur un autre hôte (`app.example.com` appelant `api.example.com`) | Non : le cookie est défini uniquement pour l'hôte de la page. |
| curl, applications mobiles, webhooks, autres serveurs, clients API | Non. |

Les clients sans le cookie reçoivent un défi après `limit` requêtes, défi
qu'un client API ne peut pas résoudre. Gardez donc les routes destinées à ces
clients en dehors du middleware du pare-feu : n'enveloppez que la partie de
votre site qui sert des pages, et montez l'API à côté (voir
[Points de montage](middleware.md#mount-points)). Les étapes s'appliquent à
chaque requête que voit le middleware ; le filtre ne peut donc pas être
désactivé pour certaines routes seulement.

## Un front-end non rendu par votre application {#a-front-end-not-rendered-by-your-app}

Un front-end que votre application Python ne rend pas définit le même cookie
avant sa première requête, avec le `name` et la `value` que vous avez donnés au
filtre :

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Ce qu'il ne bloque pas {#what-it-does-not-stop}

Le cookie ne contient aucun secret et ne peut pas être `HttpOnly`, puisque
JavaScript l'écrit. Un bot qui le définit manuellement passe : le filtre ne fait
qu'écarter les clients qui n'exécutent aucun script du tout, et le filtre de
fréquence continue de compter tout le monde.

## Voir aussi {#see-also}

- [Fonctionnement](how-it-works.md#filters) : les autres filtres.
- [Pilotes CAPTCHA](captcha.md) : ce que voit un client soumis à un défi.
