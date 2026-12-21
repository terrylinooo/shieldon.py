# CAPTCHA-Treiber

[Gesamte Dokumentation](README.md)

Ein herausgeforderter Besucher sieht eine Seite mit einem CAPTCHA. Das
Lösen hebt seine temporäre Sperre auf und setzt die Filterzähler zurück,
sodass die nächste Anfrage durchgeht. Diese Seite vergleicht die Treiber,
erklärt, wie die selbst gehosteten Treiber ihre Token verwalten, und
behandelt Proof of Work sowie das Slider-Puzzle im Detail: was jeder
beweist, was er nicht aufhält und welchen Aufwand er verursacht.

## Einen Treiber wählen {#choosing-a-driver}

Übergeben Sie `Guard` den Treiber, den ein herausgeforderter Besucher
lösen muss, zusammen mit der `ResolveChallenge`, die die Antworten prüft:

| Treiber | Was der Besucher tut | Drittanbieter |
|---|---|---|
| `ImageCaptcha` | Tippt die Zeichen eines Bildes ab. | Keiner. |
| `ProofOfWorkCaptcha` | Nichts: Der Browser rechnet kurz und sendet das Formular selbst ab. | Keiner. |
| `SliderCaptcha` | Zieht ein Puzzleteil in die Lücke eines Bildes (oder nutzt die Pfeiltasten). | Keiner. |
| `ReCaptcha`, `ReCaptchaV3` | Hakt Googles Kontrollkästchen ab oder tut nichts (v3 bewertet im Hintergrund). | Google. |
| `Turnstile` | Meistens nichts; Cloudflare entscheidet. | Cloudflare. |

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

- Die Treiber für Bild und Slider zeichnen ihre Bilder mit einem kleinen
  PNG-Encoder aus der Standardbibliothek; es muss nichts installiert
  werden.
- Bei `ReCaptchaV3` gibt es für einen Besucher mit einem Score unter
  `min_score` (0.5) kein Ausweich-Puzzle; er sieht so lange die Meldung,
  dass die Prüfung fehlgeschlagen ist, bis die Sperre abläuft. Verlassen
  Sie sich daher bei Seiten, die Menschen unbedingt erreichen müssen,
  nicht allein auf diesen Treiber.
- Die Skripte der Anbieter müssen durch Ihre Content-Security-Policy
  erlaubt sein; übergeben Sie Ihre Nonce in den `FormOptions`, die
  `Guard(form_options=...)` zurückgibt (siehe
  [Konfiguration](configuration.md#the-pages-visitors-see)).
- Wie Sie einen eigenen Treiber hinzufügen, erfahren Sie unter
  [Erweitern](extending.md#your-own-captcha).

## Das Challenge-Formular {#the-challenge-form}

Das Formular der Middleware sendet per POST an `/shieldon/challenge`
(unterhalb des Einhängepunkts der App; `Guard(challenge_path=...)` ändert
den Pfad), mit der Seite, zu der zurückgekehrt werden soll, im Feld
`return`, und leitet nach dem Lösen dorthin weiter. Die Middleware
beantwortet diesen POST selbst, ohne ihn zu prüfen – so wie die
Challenge-Route des PHP-Pakets –, sodass eine Antwort niemals zulasten
des Besuchers gezählt (weder von den Filtern noch von der Eskalation) und
niemals als blockierter Besuch protokolliert wird. Sie benötigt weder
Session noch CSRF-Token: Sie wirkt nur für die anfragende IP-Adresse und
nur nach einem gelösten CAPTCHA.

Jede Antwort kostet den Server eine Prüfung; die Token der selbst
gehosteten Treiber gelten für genau einen Versuch, und das Fehlerlimit des
Sliders (siehe unten) bremst einen Client nach einigen falschen Antworten
aus. Das PHP-Paket drosselt seine Challenge-Route auf 10 Antworten pro
Minute; die Middleware kann das nicht. Um zu begrenzen, wie oft ein Client
überhaupt antworten darf, setzen Sie daher in Ihrem Proxy ein Rate-Limit
für POST-Anfragen an den Challenge-Pfad (zum Beispiel mit `limit_req` von
nginx).

## Selbst gehostete Token {#self-hosted-tokens}

Die drei selbst gehosteten Treiber führen keine Session: Das Formular
trägt ein Token, das an die IP-Adresse des Besuchers gebunden, für genau
einen Versuch gültig ist und im Zählerspeicher entwertet wird. Es wird mit
dem `secret` signiert, das Sie dem Treiber übergeben – mindestens 16 Bytes,
auf dem Server aufbewahrt. Beim Betrieb auf mehreren Servern benötigt
jeder denselben Schlüssel und denselben Zählerspeicher; siehe
[Betrieb auf mehreren Servern](several-servers.md).

## Proof of Work {#proof-of-work}

Proof of Work (`ProofOfWorkCaptcha`) folgt dem Prinzip von
[ALTCHA](https://altcha.org/): Die Seite veröffentlicht den SHA-256-Hash
eines zufälligen Salts und einer geheimen Zahl; ein Skript im Browser
probiert Zahlen durch, bis es sie findet, und sendet dann das Formular ab.
Der Server prüft die Antwort mit einem einzigen Hash. Das Skript wird
direkt in die Seite eingebettet, auch auf HTTP-Seiten; es gibt keine
externe Datei, kein Cookie und kein Tracking.

- Bewiesen wird lediglich, dass der Client JavaScript ausführt; CPU-Last
  zu erzeugen ist nicht das Ziel. Ein automatisierter Solver (dieselbe
  Suche in nativem Code) zahlt pro Token nur wenige Millisekunden, und das
  Lösen hebt das Challenge auf und setzt die Filterzähler zurück. Ein
  solcher Client wird also nur durch ein Rate-Limit für die Antworten
  gebremst; auch die Eskalation greift bei ihm nicht. Um Scraper
  aufzuhalten, verwenden Sie `ImageCaptcha`, `Turnstile` oder `ReCaptcha`.
- `max_number` legt die Schwierigkeit fest, also die maximale Anzahl an
  Zahlen, die der Browser ausprobiert (1.000 bis 10.000.000). Worst Case
  beim Standardwert 250.000: etwa 0,3 Sekunden in Desktop-Chrome, 1 bis
  1,5 Sekunden auf einem Mittelklasse-Smartphone und etwa 3 Sekunden auf
  einem alten Einsteigergerät; der Durchschnitt liegt bei der Hälfte. Eine
  Verdopplung von `max_number` verdoppelt jeweils diese Zeiten.
- Bei einer Content-Security-Policy übergeben Sie deren Nonce in
  `FormOptions`, sonst wird das Skript blockiert. Das Bild-CAPTCHA kommt
  ohne Skript aus.
- Nach einem fehlgeschlagenen Versuch wartet das Formular darauf, dass der
  Besucher den Button drückt, statt sich selbst abzusenden.

## Slider-Puzzle {#slider-puzzle}

Das Slider-Puzzle (`SliderCaptcha`) folgt der Interaktion von
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): Aus einem
Bild wird eine puzzleteilförmige Lücke ausgeschnitten, und der Besucher
zieht das Teil mit Maus, Finger oder Stift hinein oder bewegt es mit den
Pfeiltasten und drückt Eingabe oder den Button. Beim Loslassen wird der
Schieberegler gesperrt und kurz darauf das Formular abgeschickt; nichts
wirkt wie ein Erfolg, bevor der Server die Antwort geprüft hat.

### Was es nicht aufhält {#what-it-does-not-stop}

Sein Vorteil gegenüber dem Bild-CAPTCHA ist die Bedienbarkeit auf
Touchscreens, nicht mehr:

- **Blindes Raten.** Ein Skript, das das Bild gar nicht betrachtet und
  einen beliebigen x-Wert innerhalb des Bereichs absendet, besteht in
  (2 x tolerance + 1) / Positionen seiner Versuche: etwa 5 % bei den
  Standardwerten. Der Treiber lehnt Einstellungen über 6 % ab
  (`MAX_BLIND_RATE`). Jeder Erfolg hebt das Challenge auf und setzt die
  Zähler zurück.
- **Finden der Lücke.** Sie ist im Bild deutlich sichtbar. Die
  Schattierung der Lücke ändert sich bei jedem Rendern, was einen
  Vergleich mit festem Faktor unterbindet; Template-Matching,
  Kantenerkennung oder ein Vision-Modell finden sie dennoch. Rechts von
  ihr kann ein schwächeres Schein-Objekt einer anderen Form eingeschnitten
  werden: Das bringt Menschen dazu, auf die Form zu achten, hilft gegen
  Maschinen aber nichts.
- **Gefälschte Ziehbewegungen.** Die Prüfungen der Ziehbewegung
  (mindestens `min_duration` ms, standardmäßig 300; eine Zeigerspur, die
  keine linealgerade Linie mit gleichmäßiger Geschwindigkeit ist) stammen
  vom Browser des Besuchers, und eine Tastaturantwort hat überhaupt keine
  Spur – ein Bot kann also beliebige gültige Daten senden. Sie erhöhen
  lediglich den Aufwand für ein Skript, nicht mehr.

### Das Fehlerlimit {#the-miss-limit}

Was ein Skript ausbremst, ist das **Fehlerlimit**: Nach `max_misses`
falschen Antworten (3) wartet ein Client – genauso gezählt wie in den
Filtern (eine IPv4-Adresse oder ein IPv6-Netz mit `ipv6_prefix` Bits) –
bis zu `miss_window` Sekunden (600), und sein Formular zeigt an, wie viele
Minuten noch verbleiben. Jede Antwort verbraucht ihren Versuch beim
Eintreffen, noch bevor sie geprüft wird, sodass auch gleichzeitig
abgesendete Antworten mitzählen. Nur Antworten mit einem gültigen Token
zählen, sodass niemand eine andere Adresse aussperren kann. Gegen Scraper
verwenden Sie `Turnstile` oder `ReCaptcha`.

Der Preis des Fehlerlimits: **Alle hinter derselben Adresse gelten als ein
Client.** Besucher hinter einem Carrier-NAT, in einem Büro oder in einem
/64-Netz einer Schule teilen es sich; macht einer von ihnen drei Fehler,
wartet jeder dort herausgeforderte Besucher bis zu zehn Minuten. Erhöhen
Sie `max_misses`, verkürzen Sie `miss_window` (60 bis 86.400), setzen Sie
`max_misses=0`, um das Limit auszuschalten, oder wählen Sie für eine
Website mit vielen Besuchern hinter geteilten Adressen einen anderen
Treiber.

### Prüfung einer Antwort {#checking-an-answer}

Nur x ist geheim und verlässt niemals den Server: Das Token trägt einen
HMAC davon, und der Server prüft das gesendete x sowie die Pixel
innerhalb von `tolerance` (4, von 1 bis 10) darum herum. Eine Antwort pro
Token, ob richtig oder falsch.

### Größe, Bilder und Aufwand {#size-pictures-and-cost}

Das Bild ist `width` mal `height` groß (320 × 160; 200 bis 640 × 100 bis
400 Pixel) und das Puzzleteil `piece_size` (50; 30 bis 80). Jedes
`form()` zeichnet in reinem Python zwei PNG-Bilder, eingebettet als
`data:`-URIs: das Bild (256 Farben) und das Puzzleteil.

`backgrounds` nimmt eigene PNG-Bilder entgegen (höchstens 12 Megapixel;
etwa die doppelte Puzzlegröße genügt völlig) und schneidet sie passend
zu. Die erste Verwendung eines großen Bildes dekodiert es; eine auf die
doppelte Puzzlegröße skalierte Kopie wird im Prozess und – mit
`cache_directory` – auf der Festplatte abgelegt, nur für ihren Eigentümer
lesbar, sodass ein neuer Worker sie nicht erneut dekodieren muss. Das
Verzeichnis wird angelegt, wenn es fehlt, und muss für den Benutzer der
Website beschreibbar sein.

### Styles und Barrierefreiheit {#styles-and-accessibility}

- Das Bild skaliert mit der Seite herunter. Seine Styles stammen aus
  `styles()` (der Treiber implementiert `HasStyles`), die die Middleware
  in den `<head>` der Challenge-Seite einfügt; eine eigene Seite benötigt
  sie in ihrem `<style>`. Wie bei Proof of Work erfordert eine CSP die
  Nonce.
- Der Schieberegler hat `role="slider"` samt aktuellem Wert, seine
  Tastaturanweisungen werden beim Fokussieren vorgelesen, und jede
  Tastaturbewegung aktiviert den Formular-Button. Ein Besucher, der das
  Bild nicht sehen kann, kann das Puzzle nicht lösen: Bieten Sie auf Ihrer
  Challenge-Seite eine Kontaktmöglichkeit an oder wählen Sie einen anderen
  Treiber.

## Siehe auch {#see-also}

- [Funktionsweise](how-it-works.md#bans): die temporäre Sperre, die ein
  CAPTCHA aufhebt.
- [Middleware und Frameworks](middleware.md#what-the-middleware-answers):
  die Challenge-Seite.
- [Erweitern](extending.md#your-own-captcha): ein eigener Treiber.
