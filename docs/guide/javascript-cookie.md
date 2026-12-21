# The JavaScript cookie

[All documentation](README.md)

`CookieFilter` challenges clients that run no JavaScript. This page
covers turning it on, the script that sets the cookie, which requests
carry it (AJAX, single-page apps, other hosts, API clients) and what the
filter does not stop.

## Turning it on

1. Add `CookieFilter` to the pipeline, after the frequency filter:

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

2. Print its script in the `<head>` of every page the firewall protects,
   before your own scripts. `cookie_filter.script(nonce)` returns it, with
   your Content-Security-Policy nonce when you pass one:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   It is one inline script, which sets the cookie for 30 days:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   In a template, render the string unescaped (`{{ cookie_script|safe }}`
   in Jinja and Django, `Markup(...)` in Flask).

The browser then sends the cookie with every request to the same host,
including `fetch` and XHR calls from the page, so they pass. A request
without it is counted per client: `limit` of them (5) within `window`
seconds (an hour) pass, since a first visit has no cookie yet; the next
one is challenged, and the client is banned like any other challenged
visitor.

## AJAX and APIs

What matters is whether the client ran the script, not whether the
request is AJAX:

| Request | Has the cookie? |
|---|---|
| `fetch` / XHR / htmx from a page that printed the script | Yes, on the same host. |
| A single-page app whose HTML is not rendered by your Python app, on the same host | Only if the app sets the cookie itself (below). |
| A front-end on another host (`app.example.com` calling `api.example.com`) | No: the cookie is set for the page's host only. |
| curl, mobile apps, webhooks, other servers, API clients | No. |

Clients without the cookie are challenged after `limit` requests, which
an API client cannot solve. So keep routes for such clients out of the
firewall's middleware: wrap only the part of your site that serves pages,
and mount the API beside it (see
[Mount points](middleware.md#mount-points)). The stages apply to every
request the middleware sees, so the filter cannot be turned off for some
routes only.

## A front-end not rendered by your app

A front-end your Python app does not render sets the same cookie before
its first request, with the `name` and `value` you gave the filter:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## What it does not stop

The cookie carries no secret and cannot be `HttpOnly`, since JavaScript
writes it. A bot that sets it by hand passes: the filter only weeds out
clients that run no script at all, and the frequency filter still counts
everyone.

## See also

- [How it works](how-it-works.md#filters): the other filters.
- [CAPTCHA drivers](captcha.md): what a challenged client sees.
