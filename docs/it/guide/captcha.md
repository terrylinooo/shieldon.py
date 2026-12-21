# Driver CAPTCHA

[Tutta la documentazione](README.md)

Un visitatore sottoposto a verifica vede una pagina con un CAPTCHA.
Risolverlo rimuove il suo ban temporaneo e azzera i conteggi dei filtri,
così la richiesta successiva passa. Questa pagina confronta i driver,
spiega come quelli self-hosted gestiscono i propri token e approfondisce
la proof of work e il puzzle a scorrimento: cosa dimostra ciascuno, cosa
non ferma e quanto costa.

## Scegliere un driver {#choosing-a-driver}

Passa a `Guard` il driver che un visitatore sottoposto a verifica deve
risolvere, insieme al `ResolveChallenge` che controlla le risposte:

| Driver | Cosa fa il visitatore | Terze parti |
|---|---|---|
| `ImageCaptcha` | Digita i caratteri di un'immagine. | Nessuna. |
| `ProofOfWorkCaptcha` | Nulla: il browser lavora per un istante e invia il modulo da solo. | Nessuna. |
| `SliderCaptcha` | Trascina un tassello del puzzle nello spazio mancante di un'immagine (oppure usa i tasti freccia). | Nessuna. |
| `ReCaptcha`, `ReCaptchaV3` | Seleziona la casella di Google, oppure nulla (v3 assegna un punteggio in background). | Google. |
| `Turnstile` | Di solito nulla; decide Cloudflare. | Cloudflare. |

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

- I driver a immagine e a scorrimento disegnano le proprie immagini con un
  piccolo encoder PNG della libreria standard; non c'è nulla da installare.
- Con `ReCaptchaV3`, un visitatore con punteggio inferiore a `min_score`
  (0.5) non ha alcun puzzle di riserva e continua a vedere "the check
  failed" finché il ban non scade, quindi non affidarti esclusivamente a
  esso per pagine che le persone devono poter raggiungere.
- Gli script dei provider devono essere consentiti dalla tua
  Content-Security-Policy; passa il tuo nonce nelle `FormOptions`
  restituite da `Guard(form_options=...)` (consulta
  [Configurazione](configuration.md#the-pages-visitors-see)).
- Per aggiungere un tuo driver, consulta
  [Estendere](extending.md#your-own-captcha).

## Il modulo di verifica {#the-challenge-form}

Il modulo del middleware invia i dati a `/shieldon/challenge` (sotto il
punto di montaggio dell'app; `Guard(challenge_path=...)` lo modifica) con
la pagina a cui tornare nel campo `return`, e reindirizza lì una volta
risolto. Il middleware risponde da solo a quella POST senza ispezionarla,
come fa la rotta di verifica del pacchetto PHP, quindi una risposta non
viene mai conteggiata a carico del visitatore (né dai filtri né
dall'escalation) e non viene mai registrata come visita bloccata. Non
richiede sessione né token CSRF: agisce solo per l'IP che effettua la
richiesta, e solo dopo un CAPTCHA risolto.

Ogni risposta costa al server un controllo; i token dei driver self-hosted
valgono per un solo tentativo, e il limite di errori dello slider (vedi
sotto) frena un client dopo alcune risposte errate. Il pacchetto PHP
limita la sua rotta di verifica a 10 risposte al minuto; il middleware non
può farlo, quindi per limitare la frequenza con cui un client può
rispondere, imposta nel tuo proxy un rate limit per le richieste POST al
percorso di verifica (ad esempio `limit_req` di nginx).

## Token self-hosted {#self-hosted-tokens}

I tre driver self-hosted non usano alcuna sessione: il modulo trasporta
un token legato all'IP del visitatore, valido per un solo tentativo e
consumato nello store dei contatori. È firmato con il `secret` che passi
al driver, di almeno 16 byte, conservato sul server. Su più server,
ciascuno necessita dello stesso secret e dello stesso store dei contatori;
consulta [Esecuzione su più server](several-servers.md).

## Proof of work {#proof-of-work}

La proof of work (`ProofOfWorkCaptcha`) segue lo spirito di
[ALTCHA](https://altcha.org/): la pagina pubblica lo SHA-256 di un salt
casuale e di un numero segreto, e uno script nel browser prova i numeri
finché non lo trova, quindi invia il modulo; il server verifica la
risposta con un solo hash. Lo script è incorporato nella pagina, anche su
pagine HTTP; non ci sono file esterni, cookie o tracciamento.

- Ciò che dimostra è che il client esegue JavaScript; consumare CPU non
  è l'obiettivo. Un risolutore automatico (la stessa ricerca in codice
  nativo) paga pochi millisecondi per token, e la risoluzione rimuove la
  verifica e azzera i conteggi dei filtri, quindi un client del genere è
  frenato solo da un rate limit sulle risposte; nemmeno l'escalation lo
  ferma. Per fermare gli scraper, usa `ImageCaptcha`, `Turnstile` o
  `ReCaptcha`.
- `max_number` imposta la difficoltà, ossia il numero massimo di tentativi
  eseguiti dal browser (da 1.000 a 10.000.000). Caso peggiore al valore
  predefinito di 250.000: circa 0,3 secondi in Chrome desktop, da 1 a 1,5
  secondi su un telefono di fascia media e circa 3 su un vecchio telefono
  di fascia bassa; la media è la metà. Raddoppiando `max_number`
  raddoppiano tutti i tempi.
- Con una Content-Security-Policy, passa il suo nonce in `FormOptions`,
  altrimenti lo script viene bloccato. Il CAPTCHA a immagine non richiede
  alcuno script.
- Dopo un tentativo fallito attende che il visitatore prema il pulsante
  invece di inviare il modulo da solo.

## Puzzle a scorrimento {#slider-puzzle}

Il puzzle a scorrimento (`SliderCaptcha`) segue l'interazione di
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): uno
spazio a forma di tassello viene ritagliato da un'immagine e il visitatore
vi trascina il pezzo con mouse, dito o penna, oppure lo sposta con i tasti
freccia e preme Invio o il pulsante. Al rilascio, il cursore si blocca e
invia il modulo un istante dopo; nulla indica un successo prima che il
server lo abbia verificato.

### Cosa non ferma {#what-it-does-not-stop}

Il suo vantaggio rispetto al CAPTCHA a immagine è l'usabilità sugli
schermi touch, nulla di più:

- **Tentativi alla cieca.** Uno script che non guarda mai l'immagine e
  invia una coordinata x qualsiasi nell'intervallo disponibile supera la
  verifica in (2 x tolerance + 1) / posizioni dei suoi tentativi: circa
  il 5% con i valori predefiniti. Il driver rifiuta impostazioni superiori
  al 6% (`MAX_BLIND_RATE`). Ogni successo rimuove la verifica e azzera i
  conteggi.
- **Individuazione dello spazio mancante.** È chiaramente visibile
  nell'immagine. L'ombreggiatura dello spazio cambia a ogni rendering, il
  che vanifica un confronto a multiplo fisso; template matching,
  rilevamento dei bordi o un modello di visione lo trovano comunque. Un
  finto incavo più tenue di un'altra forma può essere ritagliato alla sua
  destra: costringe le persone a osservare la forma e non aggiunge nulla
  contro le macchine.
- **Trascinamenti simulati.** I controlli sul trascinamento (almeno
  `min_duration` ms, 300 per impostazione predefinita; una traccia del
  puntatore che non sia una linea perfettamente retta a velocità costante)
  vengono eseguiti dal browser del visitatore, e una risposta da tastiera
  non ha alcuna traccia, quindi un bot può inviare qualsiasi dato superi
  il controllo. Aumentano il costo di uno script, nulla di più.

### Il limite di errori {#the-miss-limit}

Ciò che frena uno script è il **limite di errori**: dopo `max_misses`
risposte errate (3), un client, conteggiato come lo conteggiano i filtri
(un indirizzo IPv4 oppure una rete IPv6 di `ipv6_prefix` bit), attende
fino a `miss_window` secondi (600) e il suo modulo indica quanti minuti
mancano. Ogni risposta consuma il proprio tentativo appena arriva, prima
di essere verificata, quindi anche le risposte inviate tutte insieme
vengono conteggiate. Contano solo le risposte con un token autentico,
quindi nessuno può bloccare un altro indirizzo. Per gli scraper, usa
`Turnstile` o `ReCaptcha`.

Il costo del limite di errori: **tutti coloro che condividono uno stesso
indirizzo sono un unico client.** I visitatori dietro il NAT di un
operatore, in un ufficio o su una /64 di una scuola lo condividono;
quando uno di loro sbaglia tre volte, ogni visitatore sottoposto a
verifica lì attende fino a dieci minuti. Aumenta `max_misses`, accorcia
`miss_window` (da 60 a 86.400), imposta `max_misses=0` per disattivare il
limite, oppure scegli un altro driver per un sito con molti visitatori
dietro indirizzi condivisi.

### Verifica di una risposta {#checking-an-answer}

Solo x è segreto e non lascia mai il server: il token trasporta un HMAC
di questo valore, e il server verifica la x inviata e i pixel entro
`tolerance` (4, da 1 a 10) da essa. Una risposta per token, giusta o
sbagliata.

### Dimensioni, immagini e costi {#size-pictures-and-cost}

L'immagine misura `width` per `height` (320 per 160; da 200 a 640 per
100 a 400 pixel) e il tassello `piece_size` (50; da 30 a 80). Ogni
`form()` disegna due immagini PNG in Python puro, incorporate come URI
`data:`: l'immagine (256 colori) e il tassello.

`backgrounds` accetta immagini PNG proprie (al massimo 12 megapixel; circa
il doppio della dimensione del puzzle è più che sufficiente), ritagliate
per adattarsi. Il primo utilizzo di un'immagine grande la decodifica; una
copia scalata al doppio del puzzle viene conservata nel processo e, con
`cache_directory`, su disco, leggibile solo dal suo proprietario, così un
nuovo worker non deve decodificarla di nuovo. La directory viene creata
se manca e l'utente del sito deve poterci scrivere.

### Stili e accessibilità {#styles-and-accessibility}

- L'immagine si ridimensiona con la pagina. I suoi stili provengono da
  `styles()` (il driver implementa `HasStyles`), che il middleware
  inserisce nel `<head>` della pagina di verifica; una tua pagina
  personale ne ha bisogno nel proprio `<style>`. Come per la proof of
  work, una CSP richiede il nonce.
- Il cursore ha `role="slider"` con il relativo valore, le istruzioni da
  tastiera vengono lette quando riceve il focus e ogni spostamento da
  tastiera abilita il pulsante del modulo. Un visitatore che non può
  vedere l'immagine non può risolverlo: offri un modo per contattarti
  nella tua pagina di verifica, oppure scegli un altro driver.

## Vedi anche {#see-also}

- [Come funziona](how-it-works.md#bans): il ban temporaneo che un CAPTCHA rimuove.
- [Middleware e framework](middleware.md#what-the-middleware-answers):
  la pagina di verifica.
- [Estendere](extending.md#your-own-captcha): un proprio driver.
