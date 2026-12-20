# CAPTCHA drivers

[All documentation](README.md)

A challenged visitor sees a page with a CAPTCHA. Solving it lifts their
temporary ban and starts the filter counts over, so the next request goes
through. This page compares the drivers, explains how the self-hosted
ones keep their tokens, and covers proof of work and the slider puzzle:
what each proves, what it does not stop, and what it costs.

## Choosing a driver

Give `Guard` the driver a challenged visitor solves:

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
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")
# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
captcha = Turnstile(UrllibFormPoster(UrllibClient(timeout=5)), site_key, secret_key)
```

- The image and slider drivers draw their pictures with a small PNG
  encoder in the standard library; there is nothing to install.
- With `ReCaptchaV3`, a visitor scored under `min_score` (0.5) has no
  puzzle to fall back on and keeps seeing "the check failed" until the
  ban expires, so do not rely on it alone for pages people must reach.
- The providers' scripts must be allowed by your
  Content-Security-Policy; pass your nonce in the `FormOptions` that
  `Guard(form_options=...)` returns.
- A driver of your own is any object with `form(visitor, options)` and
  `verify(visitor, input)` (`shieldon.captcha.captcha_interface.CaptchaInterface`);
  subclass `HasStyles` when its form needs a stylesheet.

## The challenge form

The middleware's form posts to `/shieldon/challenge` (below the app's
mount point; `Guard(challenge_path=...)` changes it) with the page to go
back to in the field `return`, and redirects there once it is solved. The
middleware answers that POST itself without inspecting it, as the PHP
package's challenge route does, so an answer is never counted against
the visitor (by the filters or the escalation) and never logged as a
blocked visit. It needs no session or CSRF token: it only acts for the
requesting IP, and only after a solved CAPTCHA. Each answer costs the server
one check; the self-hosted drivers' tokens are good for one try, and the
slider's miss limit (below) holds a client back after a few wrong
answers. To bound how often a client may answer at all, put a rate limit
for POST requests in your proxy.

## Self-hosted tokens

The three self-hosted drivers keep no session: the form carries a token
bound to the visitor's IP, good for one try and spent in the counter
store. It is signed with the `secret` you give the driver, at least 16
bytes, kept on the server (`secrets.token_urlsafe(32)` makes one). On
several servers, each needs the same secret and the same counter store.

## Proof of work

Proof of work is in the spirit of [ALTCHA](https://altcha.org/): the page
publishes the SHA-256 of a random salt and a secret number, and a script
in the browser tries numbers until it finds it, then submits the form;
the server checks the answer with one hash. The script is inlined in the
page; there is no external file, cookie or tracking.

- What it proves is that the client runs JavaScript; burning CPU is not
  the point. A scripted solver pays a few milliseconds per token, and
  solving lifts the challenge and starts the counts over, so such a
  client is held back only by a rate limit on the answers. To stop
  scrapers, use the image CAPTCHA, Turnstile or reCAPTCHA.
- `max_number` sets the difficulty, the most numbers the browser tries
  (1,000 to 10,000,000). Worst case at the default, 250,000: about 0.3
  seconds in desktop Chrome, 1 to 1.5 seconds on a mid-range phone.
  Doubling `max_number` doubles every time.
- With a Content-Security-Policy, pass its nonce in `FormOptions` or the
  script is blocked. The image CAPTCHA needs no script.
- After a failed try it waits for the visitor to press the button instead
  of sending the form itself.

## Slider puzzle

The slider puzzle follows the interaction of
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): a
jigsaw-shaped gap is cut out of a picture, and the visitor drags the
piece into it with a mouse, a finger or a pen, or moves it with the arrow
keys and presses Enter. Its upside over the image CAPTCHA is usability on
touch screens, nothing more:

- **Blind guessing.** A script posting any x within reach passes
  (2 x tolerance + 1) / positions of its tries: about 5% at the defaults.
  The driver refuses settings above 6%.
- **Finding the gap.** It is plainly visible; template matching or a
  vision model finds it. The decoy and the changing shading make people
  look at the shape and add little against machines.
- **Faked drags.** The drag checks (at least `min_duration` ms, a
  pointer trail that is not a straight line at an even speed) are made by
  the visitor's browser, so a bot can send whatever passes.

What holds a script back is the **miss limit**: after `max_misses` wrong
answers (3) a client (an IPv4 address, or an IPv6 network of
`ipv6_prefix` bits) waits up to `miss_window` seconds (600), and its form
says how many minutes. Everyone behind one address is one client, so a
carrier's NAT or an office shares the wait; raise `max_misses`, shorten
`miss_window`, or set `max_misses=0` to turn the limit off.

The picture is `width` by `height` (320 by 160) and the piece
`piece_size` (50). `backgrounds` takes PNG pictures of your own (at most
12 megapixels; about twice the puzzle's size is plenty). The first use of
a large one decodes it; a copy scaled to twice the puzzle is kept in the
process and, with `cache_directory`, on disk, readable by its owner
alone. Its styles come from `styles()`, which the middleware puts in the
page's `<head>`; a page of your own needs them in its `<style>`.

## See also

- [How it works](how-it-works.md#bans): the temporary ban a CAPTCHA lifts.
- [Without a framework](without-a-framework.md#the-middleware): the
  challenge page and its options.
