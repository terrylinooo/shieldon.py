# CAPTCHA drivers

[All documentation](README.md)

A challenged visitor sees a page with a CAPTCHA. Solving it lifts their
temporary ban and starts the filter counts over, so the next request goes
through. This page compares the drivers, explains how the self-hosted
ones keep their tokens, and covers proof of work and the slider puzzle in
detail: what each proves, what it does not stop, and what it costs.

## Choosing a driver

Give `Guard` the driver a challenged visitor solves, with the
`ResolveChallenge` that checks the answers:

| Driver | What the visitor does | Third party |
|---|---|---|
| `ImageCaptcha` | Types the characters of an image. | None. |
| `ProofOfWorkCaptcha` | Nothing: the browser works for a moment and submits the form itself. | None. |
| `SliderCaptcha` | Drags a puzzle piece into the gap of a picture (or uses the arrow keys). | None. |
| `ReCaptcha`, `ReCaptchaV3` | Ticks Google's checkbox, or nothing (v3 scores in the background). | Google. |
| `Turnstile` | Usually nothing; Cloudflare decides. | Cloudflare. |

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

- The image and slider drivers draw their pictures with a small PNG
  encoder in the standard library; there is nothing to install.
- With `ReCaptchaV3`, a visitor scored under `min_score` (0.5) has no
  puzzle to fall back on and keeps seeing "the check failed" until the
  ban expires, so do not rely on it alone for pages people must reach.
- The providers' scripts must be allowed by your
  Content-Security-Policy; pass your nonce in the `FormOptions` that
  `Guard(form_options=...)` returns (see
  [Configuration](configuration.md#the-pages-visitors-see)).
- To add a driver of your own, see
  [Extending](extending.md#your-own-captcha).

## The challenge form

The middleware's form posts to `/shieldon/challenge` (below the app's
mount point; `Guard(challenge_path=...)` changes it) with the page to go
back to in the field `return`, and redirects there once it is solved. The
middleware answers that POST itself without inspecting it, as the PHP
package's challenge route does, so an answer is never counted against
the visitor (by the filters or the escalation) and never logged as a
blocked visit. It needs no session or CSRF token: it only acts for the
requesting IP, and only after a solved CAPTCHA.

Each answer costs the server one check; the self-hosted drivers' tokens
are good for one try, and the slider's miss limit (below) holds a client
back after a few wrong answers. The PHP package throttles its challenge
route to 10 answers a minute; the middleware cannot, so to bound how often
a client may answer at all, put a rate limit for POST requests to the
challenge path in your proxy (nginx's `limit_req`, for example).

## Self-hosted tokens

The three self-hosted drivers keep no session: the form carries a token
bound to the visitor's IP, good for one try and spent in the counter
store. It is signed with the `secret` you give the driver, at least 16
bytes, kept on the server. On several servers, each needs the same secret
and the same counter store; see
[Running on several servers](several-servers.md).

## Proof of work

Proof of work (`ProofOfWorkCaptcha`) is in the spirit of
[ALTCHA](https://altcha.org/): the page publishes the SHA-256 of a random
salt and a secret number, and a script in the browser tries numbers until
it finds it, then submits the form; the server checks the answer with one
hash. The script is inlined in the page, on HTTP pages too; there is no
external file, cookie or tracking.

- What it proves is that the client runs JavaScript; burning CPU is not
  the point. A scripted solver (the same search in native code) pays a
  few milliseconds per token, and solving lifts the challenge and starts
  the filters' counts over, so such a client is held back only by a rate
  limit on the answers; escalation does not catch it either. To stop
  scrapers, use `ImageCaptcha`, `Turnstile` or `ReCaptcha`.
- `max_number` sets the difficulty, the most numbers the browser tries
  (1,000 to 10,000,000). Worst case at the default, 250,000: about 0.3
  seconds in desktop Chrome, 1 to 1.5 seconds on a mid-range phone and
  about 3 on an old low-end one; the average is half of that. Doubling
  `max_number` doubles every time.
- With a Content-Security-Policy, pass its nonce in `FormOptions` or the
  script is blocked. The image CAPTCHA needs no script.
- After a failed try it waits for the visitor to press the button instead
  of sending the form itself.

## Slider puzzle

The slider puzzle (`SliderCaptcha`) follows the interaction of
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): a
jigsaw-shaped gap is cut out of a picture, and the visitor drags the
piece into it with a mouse, a finger or a pen, or moves it with the arrow
keys and presses Enter or the button. Letting go locks the handle and
sends the form a moment later; nothing looks like a pass before the
server has checked it.

### What it does not stop

Its upside over the image CAPTCHA is usability on touch screens, nothing
more:

- **Blind guessing.** A script that never looks at the picture, posting
  any x within reach, passes (2 x tolerance + 1) / positions of its
  tries: about 5% at the defaults. The driver refuses settings above 6%
  (`MAX_BLIND_RATE`). Each pass lifts the challenge and starts the counts
  over.
- **Finding the gap.** It is plainly visible in the picture. The gap's
  shading changes with every render, which defeats a fixed-multiple
  comparison; template matching, edge detection or a vision model still
  find it. A fainter decoy of another shape may be cut to its right: it
  makes people look at the shape and adds nothing against machines.
- **Faked drags.** The drag checks (at least `min_duration` ms, 300 by
  default; a pointer trail that is not a ruler-straight line at an even
  speed) are made by the visitor's browser, and a keyboard answer has no
  trail at all, so a bot can send whatever passes. They raise the cost of
  a script, nothing more.

### The miss limit

What holds a script back is the **miss limit**: after `max_misses` wrong
answers (3) a client, counted as the filters count it (an IPv4 address,
or an IPv6 network of `ipv6_prefix` bits), waits up to `miss_window`
seconds (600) and its form says how many minutes. Each answer takes its
try as it arrives, before it is checked, so answers posted at once count
too. Only answers with an authentic token count, so nobody can lock out
another address. For scrapers, use `Turnstile` or `ReCaptcha`.

The miss limit's cost: **everyone behind one address is one client.**
Visitors on a carrier's NAT, in an office or on a school's /64 share it;
when one of them misses three times, every visitor challenged there waits
up to ten minutes. Raise `max_misses`, shorten `miss_window` (60 to
86,400), set `max_misses=0` to turn the limit off, or choose another
driver for a site with many visitors behind shared addresses.

### Checking an answer

Only x is secret, and it never leaves the server: the token carries an
HMAC of it, and the server checks the posted x and the pixels within
`tolerance` (4, from 1 to 10) of it. One answer per token, right or
wrong.

### Size, pictures and cost

The picture is `width` by `height` (320 by 160; 200 to 640 by 100 to 400
pixels) and the piece `piece_size` (50; 30 to 80). Each `form()` draws
two PNG images in pure Python, inlined as `data:` URIs: the picture (256
colours) and the piece.

`backgrounds` takes PNG pictures of your own (at most 12 megapixels;
about twice the puzzle's size is plenty), cropped to fit. The first use
of a large one decodes it; a copy scaled to twice the puzzle is kept in
the process and, with `cache_directory`, on disk, readable by its owner
alone, so a new worker does not decode it again. The directory is made
when missing and must be writable by the site's user.

### Styles and accessibility

- The picture scales down with the page. Its styles come from
  `styles()` (the driver implements `HasStyles`), which the middleware
  puts in the challenge page's `<head>`; a page of your own needs them in
  its `<style>`. As with proof of work, a CSP needs the nonce.
- The handle is a `role="slider"` with its value, its keyboard
  instructions are read out when it gets focus, and each keyboard move
  turns the form's button on. A visitor who cannot see the picture cannot
  solve it: offer a way to reach you on your challenge page, or choose
  another driver.

## See also

- [How it works](how-it-works.md#bans): the temporary ban a CAPTCHA lifts.
- [Middleware and frameworks](middleware.md#what-the-middleware-answers):
  the challenge page.
- [Extending](extending.md#your-own-captcha): a driver of your own.
