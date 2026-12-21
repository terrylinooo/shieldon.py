# Pilotes CAPTCHA

[Toute la documentation](README.md)

Un visiteur soumis à un défi voit une page contenant un CAPTCHA. Le résoudre
lève son bannissement temporaire et réinitialise les compteurs des filtres, de
sorte que la requête suivante passe. Cette page compare les pilotes, explique
comment les pilotes auto-hébergés gèrent leurs jetons, et détaille la preuve de
travail et le puzzle à glissière : ce que chacun prouve, ce qu'il ne bloque pas
et ce qu'il coûte.

## Choisir un pilote {#choosing-a-driver}

Donnez à `Guard` le pilote qu'un visiteur soumis à un défi doit résoudre, avec
le `ResolveChallenge` qui vérifie les réponses :

| Pilote | Ce que fait le visiteur | Tiers |
|---|---|---|
| `ImageCaptcha` | Saisit les caractères d'une image. | Aucun. |
| `ProofOfWorkCaptcha` | Rien : le navigateur travaille un instant et soumet le formulaire lui-même. | Aucun. |
| `SliderCaptcha` | Fait glisser une pièce de puzzle dans l'encoche d'une image (ou utilise les touches fléchées). | Aucun. |
| `ReCaptcha`, `ReCaptchaV3` | Coche la case de Google, ou rien (la v3 évalue un score en arrière-plan). | Google. |
| `Turnstile` | Généralement rien ; Cloudflare décide. | Cloudflare. |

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

- Les pilotes image et à glissière dessinent leurs images avec un petit
  encodeur PNG de la bibliothèque standard ; il n'y a rien à installer.
- Avec `ReCaptchaV3`, un visiteur dont le score est inférieur à `min_score`
  (0.5) n'a aucun puzzle de secours et continue de voir « la vérification a
  échoué » jusqu'à l'expiration du bannissement ; ne vous fiez donc pas à lui
  seul pour des pages que les utilisateurs doivent impérativement pouvoir
  atteindre.
- Les scripts des fournisseurs doivent être autorisés par votre
  Content-Security-Policy ; passez votre nonce dans les `FormOptions` que
  renvoie `Guard(form_options=...)` (voir
  [Configuration](configuration.md#the-pages-visitors-see)).
- Pour ajouter votre propre pilote, consultez
  [Extension](extending.md#your-own-captcha).

## Le formulaire de défi {#the-challenge-form}

Le formulaire du middleware est envoyé vers `/shieldon/challenge` (sous le
point de montage de l'application ; `Guard(challenge_path=...)` le modifie)
avec la page vers laquelle revenir dans le champ `return`, et y redirige le
visiteur une fois le défi résolu. Le middleware répond lui-même à ce POST sans
l'inspecter, comme le fait la route de défi du paquet PHP, si bien qu'une
réponse n'est jamais comptée contre le visiteur (ni par les filtres ni par
l'escalade) et n'est jamais journalisée comme une visite bloquée. Il n'a besoin
ni de session ni de jeton CSRF : il n'agit que pour l'adresse IP à l'origine de
la requête, et uniquement après un CAPTCHA résolu.

Chaque réponse coûte au serveur une vérification ; les jetons des pilotes
auto-hébergés ne sont valables que pour un essai, et la limite d'erreurs du
puzzle à glissière (ci-dessous) freine un client après quelques mauvaises
réponses. Le paquet PHP limite sa route de défi à 10 réponses par minute ; le
middleware ne le peut pas. Pour borner la fréquence à laquelle un client peut
répondre, placez donc dans votre proxy une limitation de débit pour les
requêtes POST vers le chemin du défi (`limit_req` de nginx, par exemple).

## Jetons auto-hébergés {#self-hosted-tokens}

Les trois pilotes auto-hébergés ne conservent aucune session : le formulaire
transporte un jeton lié à l'adresse IP du visiteur, valable pour un seul essai
et consommé dans le stockage de compteurs. Il est signé avec le `secret` que
vous donnez au pilote, d'au moins 16 octets, conservé sur le serveur. Sur
plusieurs serveurs, chacun doit disposer du même secret et du même stockage de
compteurs ; consultez
[Fonctionnement sur plusieurs serveurs](several-servers.md).

## Preuve de travail {#proof-of-work}

La preuve de travail (`ProofOfWorkCaptcha`) s'inspire
d'[ALTCHA](https://altcha.org/) : la page publie le SHA-256 d'un sel aléatoire
et d'un nombre secret, et un script dans le navigateur teste des nombres
jusqu'à le trouver, puis soumet le formulaire ; le serveur vérifie la réponse
avec un seul hachage. Le script est intégré directement dans la page, y compris
sur les pages HTTP ; il n'y a ni fichier externe, ni cookie, ni suivi.

- Ce qu'elle prouve, c'est que le client exécute JavaScript ; consommer du CPU
  n'est pas l'objectif. Un solveur automatisé (la même recherche en code natif)
  ne paie que quelques millisecondes par jeton, et la résolution lève le défi et
  réinitialise les compteurs des filtres ; un tel client n'est donc freiné que
  par une limitation de débit des réponses, et l'escalade ne l'intercepte pas
  non plus. Pour bloquer les scrapers, utilisez `ImageCaptcha`, `Turnstile` ou
  `ReCaptcha`.
- `max_number` règle la difficulté, soit le nombre maximal de valeurs que le
  navigateur essaie (de 1 000 à 10 000 000). Au pire cas avec la valeur par
  défaut de 250 000 : environ 0,3 seconde dans Chrome sur ordinateur, 1 à
  1,5 seconde sur un téléphone de milieu de gamme et environ 3 secondes sur un
  vieux téléphone d'entrée de gamme ; la moyenne correspond à la moitié.
  Doubler `max_number` double toutes ces durées.
- Avec une Content-Security-Policy, passez son nonce dans `FormOptions`, sinon
  le script est bloqué. Le CAPTCHA image n'a besoin d'aucun script.
- Après un essai infructueux, la page attend que le visiteur clique sur le
  bouton au lieu d'envoyer le formulaire automatiquement.

## Puzzle à glissière {#slider-puzzle}

Le puzzle à glissière (`SliderCaptcha`) reprend l'interaction de
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha) : une encoche
en forme de pièce de puzzle est découpée dans une image, et le visiteur y fait
glisser la pièce à la souris, au doigt ou au stylet, ou la déplace avec les
touches fléchées avant d'appuyer sur Entrée ou sur le bouton. Le relâchement
verrouille la poignée et soumet le formulaire un instant plus tard ; rien ne
ressemble à une validation tant que le serveur n'a pas vérifié la réponse.

### Ce qu'il ne bloque pas {#what-it-does-not-stop}

Son avantage par rapport au CAPTCHA image est l'ergonomie sur écran tactile,
rien de plus :

- **Devinettes à l'aveugle.** Un script qui ne regarde jamais l'image et envoie
  n'importe quelle position x atteignable réussit dans
  (2 x tolerance + 1) / positions de ses essais : environ 5 % par défaut. Le
  pilote refuse les réglages dépassant 6 % (`MAX_BLIND_RATE`). Chaque réussite
  lève le défi et réinitialise les compteurs.
- **Détection de l'encoche.** Elle est nettement visible dans l'image.
  L'ombrage de l'encoche change à chaque rendu, ce qui déjoue une comparaison
  par multiple fixe ; la correspondance de modèle, la détection de contours ou
  un modèle de vision parviennent tout de même à la trouver. Un leurre plus pâle
  d'une autre forme peut être découpé sur sa droite : cela incite les humains à
  regarder la forme, mais n'apporte rien contre les machines.
- **Glissements simulés.** Les vérifications du glissement (au moins
  `min_duration` ms, 300 par défaut ; une trajectoire de pointeur qui n'est pas
  une ligne droite parfaite à vitesse constante) sont produites par le
  navigateur du visiteur, et une réponse au clavier n'a aucune trajectoire du
  tout ; un bot peut donc envoyer n'importe quelles données valides. Elles
  augmentent le coût d'écriture d'un script, sans plus.

### La limite d'erreurs {#the-miss-limit}

Ce qui freine un script, c'est la **limite d'erreurs** : après `max_misses`
mauvaises réponses (3), un client, compté comme le font les filtres (une
adresse IPv4, ou un réseau IPv6 de `ipv6_prefix` bits), attend jusqu'à
`miss_window` secondes (600) et son formulaire indique le nombre de minutes.
Chaque réponse consomme son essai dès son arrivée, avant même d'être vérifiée,
de sorte que des réponses envoyées simultanément comptent aussi. Seules les
réponses munies d'un jeton authentique sont comptées, si bien que personne ne
peut bloquer une autre adresse. Contre les scrapers, utilisez `Turnstile` ou
`ReCaptcha`.

Le coût de cette limite d'erreurs : **toutes les personnes derrière une même
adresse forment un seul client.** Les visiteurs derrière un NAT d'opérateur,
dans un bureau ou sur le /64 d'une école la partagent ; lorsque l'un d'eux
échoue trois fois, chaque visiteur soumis à un défi à cet endroit attend
jusqu'à dix minutes. Augmentez `max_misses`, raccourcissez `miss_window` (de 60
à 86 400), définissez `max_misses=0` pour désactiver la limite, ou choisissez
un autre pilote pour un site ayant beaucoup de visiteurs derrière des adresses
partagées.

### Vérification d'une réponse {#checking-an-answer}

Seul x est secret, et il ne quitte jamais le serveur : le jeton transporte un
HMAC de cette valeur, et le serveur vérifie le x envoyé ainsi que les pixels
situés à moins de `tolerance` (4, de 1 à 10) de celui-ci. Une seule réponse par
jeton, bonne ou mauvaise.

### Taille, images et coût {#size-pictures-and-cost}

L'image mesure `width` par `height` (320 par 160 ; de 200 à 640 par 100 à 400
pixels) et la pièce `piece_size` (50 ; de 30 à 80). Chaque `form()` dessine deux
images PNG en Python pur, intégrées en URI `data:` : l'image (256 couleurs) et
la pièce.

`backgrounds` accepte vos propres images PNG (au plus 12 mégapixels ; environ
deux fois la taille du puzzle suffit largement), recadrées pour s'ajuster. La
première utilisation d'une grande image la décode ; une copie mise à l'échelle
au double du puzzle est conservée dans le processus et, avec
`cache_directory`, sur le disque, lisible par son seul propriétaire, de sorte
qu'un nouveau worker n'a pas à la décoder de nouveau. Le répertoire est créé
s'il est absent et l'utilisateur du site doit pouvoir y écrire.

### Styles et accessibilité {#styles-and-accessibility}

- L'image s'adapte à la largeur de la page. Ses styles proviennent de
  `styles()` (le pilote implémente `HasStyles`), que le middleware place dans le
  `<head>` de la page de défi ; une page personnalisée en a besoin dans son
  `<style>`. Comme pour la preuve de travail, une CSP nécessite le nonce.
- La poignée porte `role="slider"` avec sa valeur, ses instructions au clavier
  sont annoncées lorsqu'elle reçoit le focus, et chaque déplacement au clavier
  active le bouton du formulaire. Un visiteur qui ne peut pas voir l'image ne
  peut pas le résoudre : proposez un moyen de vous contacter sur votre page de
  défi, ou choisissez un autre pilote.

## Voir aussi {#see-also}

- [Fonctionnement](how-it-works.md#bans) : le bannissement temporaire qu'un
  CAPTCHA lève.
- [Middleware et frameworks](middleware.md#what-the-middleware-answers) :
  la page de défi.
- [Extension](extending.md#your-own-captcha) : votre propre pilote.
