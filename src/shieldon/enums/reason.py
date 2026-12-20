"""Why the firewall reached a verdict."""

from enum import StrEnum


class Reason(StrEnum):
    """Why the firewall reached a verdict.

    Every 2.x reason code that still applies maps to one case; the 2.x codes
    are noted on each case so logs and settings can be migrated. Codes that
    no longer apply: 2 (unused in 2.x), 40 (an invalid IP can no longer reach
    the pipeline, Visitor rejects it) and 81 (merged into IP_DENIED).
    """

    # The IP matches the allow list. 2.x: 42.
    IP_ALLOWED = "ip_allowed"
    # A search engine or social network crawler verified by DNS. 2.x: 100-103, 110-112.
    TRUSTED_BOT = "trusted_bot"
    # The IP matches the deny list, or the rule denies every unlisted IP. 2.x: 41, 81.
    IP_DENIED = "ip_denied"
    # The user agent matches the deny list or is empty. 2.x: 84.
    USER_AGENT_DENIED = "user_agent_denied"
    # A header matches the deny list or a required header is missing. 2.x: 83.
    HEADER_DENIED = "header_denied"
    # The reverse DNS hostname is denied, missing or not forward-confirmed. 2.x: 82.
    RDNS_DENIED = "rdns_denied"
    # The user agent claims a trusted bot, but DNS does not confirm it. 2.x: 85.
    FAKE_TRUSTED_BOT = "fake_trusted_bot"
    # An administrator banned the IP. 2.x: 99.
    MANUAL_BAN = "manual_ban"
    # The visitor asked for a decoy URL that only the site's scripts mention
    # and no person follows (HoneypotRule); the IP is banned. New in 3.x.
    HONEYPOT = "honeypot"
    # The visitor asked for a path vulnerability scanners try, such as /.env
    # or /wp-login.php, which no route of the app answers (ProbeRule); the IP
    # is banned once it keeps doing so. New in 3.x.
    SCAN_PROBE = "scan_probe"
    # Too many requests in one second. 2.x: 14.
    SECONDLY_LIMIT = "secondly_limit"
    # Too many requests in one minute. 2.x: 13.
    MINUTELY_LIMIT = "minutely_limit"
    # Too many requests in one hour. 2.x: 12.
    HOURLY_LIMIT = "hourly_limit"
    # Too many requests in one day. 2.x: 11.
    DAILY_LIMIT = "daily_limit"
    # Too many requests without the cookie set by the JavaScript snippet. 2.x: 3.
    MISSING_JS_COOKIE = "missing_js_cookie"
    # Too many requests without a Referer header. 2.x: 4.
    MISSING_REFERER = "missing_referer"
    # Too many different sessions from one IP. 2.x: 1.
    TOO_MANY_SESSIONS = "too_many_sessions"
    # The online visitor cap is reached; the visitor waits in a queue. 2.x: session limit.
    ONLINE_LIMIT_REACHED = "online_limit_reached"
    # A stage of your own reached the verdict; its `detail` says which rule
    # matched. New in 3.x, for the stages you add to shieldon.stages and the
    # components built in the panel (whose `detail` is the component's name),
    # so their blocks are not mistaken for a built-in reason.
    CUSTOM_RULE = "custom_rule"
