"""SendersTest.php (the PSR-18 poster's cases on UrllibWebhookPoster)."""

import copy
import json
import pickle
from collections.abc import Callable

import pytest
from tests.fakes.fake_http_client import FakeHttpClient

from shieldon.alerts.alert import Alert
from shieldon.alerts.alert_failed import AlertFailed
from shieldon.alerts.discord_webhook_sender import DiscordWebhookSender
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.secret import Secret
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender
from shieldon.alerts.telegram_bot_sender import TelegramBotSender
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.contracts.alert_sender import AlertSender
from shieldon.contracts.webhook_poster import WebhookPoster
from shieldon.enums.alert_kind import AlertKind
from shieldon.http_client.errors import HttpClientError, NetworkError, RequestError
from shieldon.http_client.message import HttpResponse
from shieldon.http_client.urllib_client import UrllibClient

SLACK_URL = "https://hooks.slack.com/services/T000/B000/secret-slack"
DISCORD_URL = "https://discord.com/api/webhooks/123/secret-discord"
TELEGRAM_TOKEN = "123456:secret-telegram_TOKEN"  # noqa: S105 -- a test token


def webhook_client(client: FakeHttpClient) -> UrllibWebhookPoster:
    return UrllibWebhookPoster(client)


def sample_alert() -> Alert:
    return Alert(
        AlertKind.BAN_ESCALATED,
        "Site: 192.0.2.1 is now banned for good",
        "A <b>visitor</b> & *friends* @everyone",
        {"IP address": "192.0.2.1"},
        "192.0.2.1",
    )


def failure_of(run: Callable[[], object]) -> AlertFailed:
    with pytest.raises(AlertFailed) as caught:
        run()
    return caught.value


def test_posts_a_slack_message_in_plain_text_blocks_with_markup_escaped_in_the_notification_text() -> (  # noqa: E501
    None
):
    client = FakeHttpClient()

    SlackWebhookSender(webhook_client(client), SLACK_URL).send(sample_alert())

    request = client.requests[0]

    assert request.method == "POST"
    assert request.url == SLACK_URL
    assert request.header("Content-Type") == "application/json"
    assert request.header("Accept") == "application/json"
    assert client.last_json() == {
        "text": "Site: 192.0.2.1 is now banned for good\n"
        "A &lt;b&gt;visitor&lt;/b&gt; &amp; *friends* @everyone\nIP address: 192.0.2.1",
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "Site: 192.0.2.1 is now banned for good",
                    "emoji": False,
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "plain_text",
                    "text": "A <b>visitor</b> & *friends* @everyone\nIP address: 192.0.2.1",
                    "emoji": False,
                },
            },
        ],
        "unfurl_links": False,
        "unfurl_media": False,
    }


def test_leaves_out_the_slack_blocks_that_would_have_no_text_and_keeps_the_rest_within_slacks_limits() -> (  # noqa: E501
    None
):
    assert SlackWebhookSender.payload(Alert(None, "", "")) == {
        "text": "\n",
        "unfurl_links": False,
        "unfurl_media": False,
    }
    assert len(SlackWebhookSender.payload(Alert(None, "S", " \n"))["blocks"]) == 1

    blocks = SlackWebhookSender.payload(Alert(None, "s" * 200, "i" * 4000))["blocks"]

    assert len(blocks[0]["text"]["text"]) == SlackWebhookSender.HEADER_LENGTH
    assert len(blocks[1]["text"]["text"]) == SlackWebhookSender.SECTION_LENGTH


def test_posts_a_discord_message_that_pings_no_one_and_previews_no_links_with_markdown_escaped() -> (  # noqa: E501
    None
):
    client = FakeHttpClient()

    DiscordWebhookSender(webhook_client(client), DISCORD_URL).send(sample_alert())

    assert client.requests[0].url == DISCORD_URL
    assert client.last_json() == {
        "content": "**Site: 192.0.2.1 is now banned for good**\n"
        "A \\<b\\>visitor\\</b\\> & \\*friends\\* @everyone\nIP address: 192.0.2.1",
        "allowed_mentions": {"parse": []},
        "flags": DiscordWebhookSender.SUPPRESS_EMBEDS,
    }


@pytest.mark.parametrize(
    ("intro", "escaped"),
    [
        pytest.param("# Big", "\\# Big", id="heading"),
        pytest.param("-# small", "\\-# small", id="small text"),
        pytest.param("- one\n  + two", "\\- one\n  \\+ two", id="list"),
        pytest.param("12. twelve", "12\\. twelve", id="ordered list"),
        pytest.param(
            "hi <@123> at <t:1700000000>",
            "hi \\<@123\\> at \\<t:1700000000\\>",
            id="mention and timestamp",
        ),
        pytest.param("a - b # c 1. d", "a - b # c 1. d", id="not at the start of a line"),
        pytest.param(
            "Site: https://my_site.example/a*b and http://x.example/_y_ *z*",
            "Site: https://my_site.example/a*b and http://x.example/_y_ \\*z\\*",
            id="links left whole",
        ),
        pytest.param(
            "see https://a_b.example<@1>",
            "see https://a_b.example\\<@1\\>",
            id="a link ends at a tag",
        ),
        # Python-only: a link ends at ASCII whitespace only, as PCRE's \s
        # without /u, and its scheme is matched in any case.
        pytest.param(
            "HTTPS://a_b.example\u00a0_x_ https://c_d\te_f",
            "HTTPS://a_b.example\u00a0_x_ https://c_d\te\\_f",
            id="link edges",
        ),
    ],
)
def test_escapes_discord_headings_lists_and_tags(intro: str, escaped: str) -> None:
    content = DiscordWebhookSender.payload(Alert(None, "S", intro))["content"]

    assert content == "**S**\n" + escaped


def test_cuts_a_long_discord_subject_before_setting_it_in_bold_so_it_stays_bold() -> None:
    content = DiscordWebhookSender.payload(Alert(None, "s" * 3000, "intro"))["content"]

    assert content == "**" + "s" * (DiscordWebhookSender.SUBJECT_LENGTH - 1) + "…**\nintro"


def test_keeps_slack_discord_and_telegram_messages_within_their_limits() -> None:
    long = Alert(None, "S", "x" * 50000)

    assert len(SlackWebhookSender.payload(long)["text"]) == SlackWebhookSender.MAX_LENGTH
    assert len(DiscordWebhookSender.payload(long)["content"]) == DiscordWebhookSender.MAX_LENGTH
    assert len(TelegramBotSender.payload(long, "-1001")["text"]) == TelegramBotSender.MAX_LENGTH


def test_sends_a_telegram_message_as_plain_text_through_the_bot_api() -> None:
    client = FakeHttpClient()

    TelegramBotSender(webhook_client(client), TELEGRAM_TOKEN, "-100123").send(sample_alert())

    assert client.requests[0].url == f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    assert client.last_json() == {
        "chat_id": "-100123",
        "text": sample_alert().text(),
        "link_preview_options": {"is_disabled": True},
    }


def test_accepts_a_public_channel_name_as_the_telegram_chat() -> None:
    client = FakeHttpClient()

    TelegramBotSender(webhook_client(client), TELEGRAM_TOKEN, "@shieldon_alerts").send(
        sample_alert()
    )

    assert client.last_json()["chat_id"] == "@shieldon_alerts"


@pytest.mark.parametrize(
    ("build", "message", "key"),
    [
        pytest.param(
            lambda http: SlackWebhookSender(http, "http://hooks.slack.com/secret"),
            "The Slack webhook URL must be an https URL.",
            "slack_webhook_url",
            id="slack over http",
        ),
        pytest.param(
            lambda http: SlackWebhookSender(http, "https:///secret"),
            "The Slack webhook URL must be an https URL.",
            "slack_webhook_url",
            id="slack without host",
        ),
        pytest.param(
            lambda http: DiscordWebhookSender(http, "secret"),
            "The Discord webhook URL must be an https URL.",
            "discord_webhook_url",
            id="discord not a URL",
        ),
        pytest.param(
            lambda http: TelegramBotSender(http, "secret token", "1"),
            'The Telegram bot token must look like "123456:ABC-DEF...".',
            "telegram_bot_token",
            id="telegram token",
        ),
        pytest.param(
            lambda http: TelegramBotSender(http, TELEGRAM_TOKEN, "secret chat"),
            'The Telegram chat id must be a number or a public channel\'s "@name".',
            "telegram_chat_id",
            id="telegram chat",
        ),
        pytest.param(
            lambda http: TelegramBotSender(http, TELEGRAM_TOKEN, "@abcd"),
            'The Telegram chat id must be a number or a public channel\'s "@name".',
            "telegram_chat_id",
            id="telegram name too short",
        ),
        pytest.param(
            lambda http: TelegramBotSender(http, TELEGRAM_TOKEN, "1", "http://secret.example"),
            "The Telegram Bot API URL must be an https URL.",
            "telegram_api_base",
            id="telegram API over http",
        ),
        pytest.param(
            lambda http: TelegramBotSender(
                http, TELEGRAM_TOKEN, "1", "https://user:secret@proxy.example"
            ),
            "The Telegram Bot API URL must not carry a user name or password;"
            " put the credentials in the HTTP client instead.",
            "telegram_api_base",
            id="telegram API with credentials",
        ),
        pytest.param(
            lambda http: SlackWebhookSender(
                http, "https://secret@hooks.slack.com/services/T0/B0/x"
            ),
            "The Slack webhook URL must not carry a user name or password;"
            " put the credentials in the HTTP client instead.",
            "slack_webhook_url",
            id="slack with a user name",
        ),
        # Python-only: what PHP's parse_url() refuses, urlsplit() refuses too.
        pytest.param(
            lambda http: SlackWebhookSender(http, "https://hooks.slack.com:99999/secret"),
            "The Slack webhook URL must be an https URL.",
            "slack_webhook_url",
            id="slack with a bad port",
        ),
        pytest.param(
            lambda http: SlackWebhookSender(http, "https://[secret/x"),
            "The Slack webhook URL must be an https URL.",
            "slack_webhook_url",
            id="slack with a broken host",
        ),
        pytest.param(
            lambda http: TelegramBotSender(http, TELEGRAM_TOKEN + "\n", "1"),
            'The Telegram bot token must look like "123456:ABC-DEF...".',
            "telegram_bot_token",
            id="telegram token with a newline",
        ),
    ],
)
def test_refuses_malformed_settings_without_quoting_them_naming_the_setting(
    build: Callable[[WebhookPoster], AlertSender], message: str, key: str
) -> None:
    with pytest.raises(InvalidAlertSetting) as caught:
        build(webhook_client(FakeHttpClient()))

    assert isinstance(caught.value, ValueError)
    assert str(caught.value) == message
    assert caught.value.key == key
    assert "secret" not in str(caught.value)


def _send_slack(http: WebhookPoster) -> None:
    SlackWebhookSender(http, SLACK_URL).send(sample_alert())


def _send_discord(http: WebhookPoster) -> None:
    DiscordWebhookSender(http, DISCORD_URL).send(sample_alert())


def _send_telegram(http: WebhookPoster) -> None:
    TelegramBotSender(http, TELEGRAM_TOKEN, "1").send(sample_alert())


# PHP's anonymous classes have no name; a class named "" stands for one.
_Anonymous = type("", (HttpClientError,), {})


@pytest.mark.parametrize(
    ("send", "answer", "message"),
    [
        pytest.param(
            _send_slack, HttpResponse(404), "Slack answered with HTTP 404.", id="slack status"
        ),
        pytest.param(
            _send_discord,
            HttpResponse(302),
            "Discord answered with HTTP 302.",
            id="discord redirect",
        ),
        pytest.param(
            _send_telegram,
            _Anonymous(f"Could not reach https://api.telegram.org/bot{TELEGRAM_TOKEN}"),
            "Telegram could not be reached.",
            id="telegram network",
        ),
        pytest.param(
            _send_slack,
            NetworkError(f"Could not resolve host for {SLACK_URL}"),
            "Slack could not be reached (network error).",
            id="network error",
        ),
        pytest.param(
            _send_discord,
            RequestError(f"Invalid request to {DISCORD_URL}"),
            "Discord could not be reached (request refused by the HTTP client).",
            id="request refused",
        ),
        pytest.param(
            _send_telegram,
            LookupError(f"TLS failed for https://api.telegram.org/bot{TELEGRAM_TOKEN}"),
            "Telegram could not be reached (LookupError).",
            id="named exception",
        ),
    ],
)
def test_reports_failures_without_the_url_or_token(
    send: Callable[[WebhookPoster], None], answer: HttpResponse | Exception, message: str
) -> None:
    failure = failure_of(lambda: send(webhook_client(FakeHttpClient(answer))))

    assert str(failure) == message
    assert failure.__cause__ is None
    assert failure.__context__ is None
    assert "secret" not in str(failure)


def test_reads_only_the_start_of_an_error_answer() -> None:
    # Read whole, the second line would make it a page rather than a one-line explanation.
    body = b"y" * UrllibWebhookPoster.MAX_ERROR_BODY + b"\nsecond line"
    poster = webhook_client(FakeHttpClient(HttpResponse(502, (), body)))

    failure = failure_of(lambda: poster.post("Slack", SLACK_URL, {}))

    assert str(failure) == (
        "Slack answered with HTTP 502: " + "y" * (AlertFailed.MAX_DETAIL - 1) + "…"
    )


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b" \r\n\t", id="blank"),
    ],
)
def test_reports_a_refusal_whose_answer_cannot_be_read(body: bytes) -> None:
    # The PHP stream that is not readable or fails to read: an HttpResponse
    # holds its body already read, so an empty or blank one stands for it.
    poster = webhook_client(FakeHttpClient(HttpResponse(500, (), body)))

    assert str(failure_of(lambda: poster.post("Slack", SLACK_URL, {}))) == (
        "Slack answered with HTTP 500."
    )


@pytest.mark.parametrize(
    ("body", "message"),
    [
        pytest.param(
            b'{"description":"Bad Request: chat not found"}',
            "Telegram answered with HTTP 400: Bad Request: chat not found",
            id="until the end",
        ),
        pytest.param(
            b"invalid_token",
            "Telegram answered with HTTP 400: invalid_token",
            id="until an empty read",
        ),
    ],
)
def test_reads_an_error_answer_that_arrives_in_pieces(body: bytes, message: str) -> None:
    # The client hands over the whole body (up to its own limit), however it arrived.
    poster = webhook_client(FakeHttpClient(HttpResponse(400, (), body)))

    assert str(failure_of(lambda: poster.post("Telegram", SLACK_URL, {}))) == message


def test_stops_reading_an_error_answer_at_its_limit() -> None:
    body = b"a" * 4000 + b"b" * (UrllibWebhookPoster.MAX_ERROR_BODY - 4000) + b"\n<html>"
    poster = webhook_client(FakeHttpClient(HttpResponse(500, (), body)))

    assert str(failure_of(lambda: poster.post("Slack", SLACK_URL, {}))).startswith(
        "Slack answered with HTTP 500: aaa"
    )


def test_names_the_channel_of_a_failure() -> None:
    failure = AlertFailed.status("Slack", 500)

    assert failure.channel == "Slack"
    with pytest.raises(AttributeError):
        failure.channel = "Discord"  # type: ignore[misc]


@pytest.mark.parametrize(
    "url", ["https://[::1/secret", "https://hooks.slack.com:secret/x", "https://[secret]/x"]
)
def test_reports_a_request_that_cannot_be_built_without_the_url(url: str) -> None:
    client = FakeHttpClient()

    failure = failure_of(lambda: UrllibWebhookPoster(client).post("Slack", url, {}))

    assert str(failure) == "Slack: the request could not be built; check the webhook URL or token."
    assert client.requests == []


def test_posts_to_a_telegram_bot_api_server_of_your_own() -> None:
    client = FakeHttpClient()

    TelegramBotSender(
        webhook_client(client), TELEGRAM_TOKEN, "@abcde", "https://tg.example.com/"
    ).send(sample_alert())

    assert client.requests[0].url == f"https://tg.example.com/bot{TELEGRAM_TOKEN}/sendMessage"


def test_counts_the_telegram_limit_in_utf_16_code_units_as_telegram_does() -> None:
    text = TelegramBotSender.payload(Alert(None, "S", "🔥" * 3000), "1")["text"]

    assert len(text.encode("utf-16-le")) // 2 <= TelegramBotSender.MAX_LENGTH
    assert text.endswith("🔥…")


@pytest.mark.parametrize(
    ("xs", "end"),
    [
        pytest.param(SlackWebhookSender.MAX_LENGTH - 6, "x…", id="inside an entity"),
        pytest.param(SlackWebhookSender.MAX_LENGTH - 8, "x&amp;…", id="after a whole entity"),
    ],
)
def test_leaves_no_half_entity_where_slacks_limit_cuts_the_notification_text(
    xs: int, end: str
) -> None:
    # "S" and its newline take 2 characters; 39,999 are kept before the "…".
    text = SlackWebhookSender.payload(Alert(None, "S", "x" * xs + "&&&"))["text"]

    assert text.endswith(end)
    assert len(text) <= SlackWebhookSender.MAX_LENGTH


def test_leaves_no_lone_backslash_where_discords_limit_cuts_an_escape() -> None:
    # "**S**" and its newline take 6 characters; the cut falls inside the first escaped "*".
    intro = "x" * (DiscordWebhookSender.MAX_LENGTH - 8) + "*****"
    content = DiscordWebhookSender.payload(Alert(None, "S", intro))["content"]

    assert content.endswith("x…")
    assert len(content) <= DiscordWebhookSender.MAX_LENGTH


def test_keeps_an_escaped_backslash_whole_where_discords_limit_cuts_after_it() -> None:
    intro = "x" * (DiscordWebhookSender.MAX_LENGTH - 9) + "\\\\\\"
    content = DiscordWebhookSender.payload(Alert(None, "S", intro))["content"]

    assert content.endswith("x\\\\…")


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"text": float("nan")}, id="NaN"),
        pytest.param({"text": object()}, id="not JSON"),
    ],
)
def test_reports_a_payload_that_cannot_be_encoded_as_a_request_that_cannot_be_built(
    payload: dict[str, object],
) -> None:
    poster = webhook_client(FakeHttpClient())

    assert str(failure_of(lambda: poster.post("Slack", SLACK_URL, payload))) == (
        "Slack: the request could not be built; check the webhook URL or token."
    )


@pytest.mark.parametrize(
    ("channel", "url", "body", "message"),
    [
        pytest.param(
            "Telegram",
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            '{"ok":false,"error_code":400,"description":"Bad Request: chat not found"}',
            "Telegram answered with HTTP 400: Bad Request: chat not found",
            id="telegram",
        ),
        pytest.param(
            "Telegram",
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            '{"description":"Unauthorized: bot' + TELEGRAM_TOKEN + ' or secret-telegram_TOKEN"}',
            "Telegram answered with HTTP 400: Unauthorized: [redacted]:[redacted] or [redacted]",
            id="telegram quoting the token",
        ),
        pytest.param(
            "Discord",
            DISCORD_URL,
            '{"message":"Cannot send an empty message\\nat ' + DISCORD_URL + '","code":50006}',
            "Discord answered with HTTP 400: Cannot send an empty message at [redacted]",
            id="discord",
        ),
        pytest.param(
            "Slack",
            SLACK_URL,
            "invalid_payload\n",
            "Slack answered with HTTP 400: invalid_payload",
            id="slack plain text",
        ),
        pytest.param(
            "Slack",
            SLACK_URL,
            "<html>\n<body>secret</body></html>",
            "Slack answered with HTTP 400.",
            id="html error page",
        ),
        pytest.param(
            "Discord",
            DISCORD_URL,
            '{"code":0}',
            "Discord answered with HTTP 400.",
            id="json without an explanation",
        ),
        pytest.param(
            "Telegram",
            "https://api.telegram.org/bot1:x/sendMessage",
            '{"description":"' + "y" * 300 + '"}',
            "Telegram answered with HTTP 400: " + "y" * (AlertFailed.MAX_DETAIL - 1) + "…",
            id="long explanation",
        ),
        # Python-only cases: what json_decode() refuses reads as plain text,
        # a JSON list holds no explanation, and "message" is read when
        # "description" is not a string.
        pytest.param(
            "Slack", SLACK_URL, "NaN", "Slack answered with HTTP 400: NaN", id="NaN is not JSON"
        ),
        pytest.param(
            "Slack",
            SLACK_URL,
            "[" * 512 + "]" * 512,
            "Slack answered with HTTP 400: " + "[" * 199 + "…",
            id="too deep for json_decode",
        ),
        pytest.param(
            "Slack",
            SLACK_URL,
            "[" * 511 + "]" * 511,
            "Slack answered with HTTP 400.",
            id="deep enough for json_decode",
        ),
        pytest.param(
            "Slack", SLACK_URL, '["oops"]', "Slack answered with HTTP 400.", id="a JSON list"
        ),
        pytest.param(
            "Discord",
            DISCORD_URL,
            '{"description":null,"message":"Unknown Webhook"}',
            "Discord answered with HTTP 400: Unknown Webhook",
            id="message after a description that is not text",
        ),
        pytest.param(
            "Slack",
            SLACK_URL,
            "bad\x00\x1fbyte\x7f",
            "Slack answered with HTTP 400: bad byte",
            id="control characters",
        ),
    ],
)
def test_keeps_the_services_explanation_of_a_refusal_without_the_secrets(
    channel: str, url: str, body: str, message: str
) -> None:
    poster = webhook_client(FakeHttpClient(HttpResponse(400, (), body.encode())))

    failure = failure_of(lambda: poster.post(channel, url, {}))

    assert str(failure) == message
    assert "secret" not in str(failure)


def test_keeps_an_explanation_as_it_is_when_there_is_no_url_to_hide() -> None:
    assert str(AlertFailed.status("Custom", 503, "down for maintenance")) == (
        "Custom answered with HTTP 503: down for maintenance"
    )


def test_redacts_the_whole_url_when_it_cannot_be_split() -> None:
    url = "https://[::1/secret-path-that-is-long"

    assert str(AlertFailed.status("Custom", 400, f"bad {url}", url)) == (
        "Custom answered with HTTP 400: bad [redacted]"
    )


def test_hides_the_secrets_from_var_dump_and_print_r() -> None:
    poster = webhook_client(FakeHttpClient())
    dump = repr(
        [
            SlackWebhookSender(poster, SLACK_URL),
            DiscordWebhookSender(poster, DISCORD_URL),
            TelegramBotSender(poster, TELEGRAM_TOKEN, "-1001"),
        ]
    )

    assert "secret" not in dump
    assert "[redacted]" in dump
    assert "-1001" in dump


@pytest.mark.parametrize(
    "sender",
    [
        pytest.param(lambda poster: SlackWebhookSender(poster, SLACK_URL), id="slack"),
        pytest.param(lambda poster: DiscordWebhookSender(poster, DISCORD_URL), id="discord"),
        pytest.param(
            lambda poster: TelegramBotSender(poster, TELEGRAM_TOKEN, "-1001"), id="telegram"
        ),
    ],
)
def test_refuses_to_be_serialized_which_would_write_the_secret_out(
    sender: Callable[[WebhookPoster], AlertSender],
) -> None:
    built = sender(webhook_client(FakeHttpClient()))

    with pytest.raises(TypeError) as caught:
        pickle.dumps(built)

    # Python 3.14's pickle adds notes saying where; the message is the secret's.
    assert caught.value.args == (
        "A secret (a webhook URL, bot token or API token) is not serialized;"
        " build its owner again from the configuration.",
    )


def test_keeps_a_secret_out_of_print_r_and_serialize_and_hands_it_over_when_asked() -> None:
    secret = Secret(SLACK_URL)

    dump = f"{secret!r} {secret} {secret!s}"

    assert secret.reveal() == SLACK_URL
    assert "[redacted]" in dump
    assert "secret" not in dump
    with pytest.raises(TypeError):
        pickle.dumps(secret)
    with pytest.raises(TypeError):
        pickle.dumps(secret, protocol=0)
    # A secret never changes, so a copy is the secret itself.
    assert copy.copy(secret) is secret
    assert copy.deepcopy(secret) is secret


# -- Python-only cases ---------------------------------------------------------


def test_posts_compact_json_in_utf_8_with_invalid_text_substituted() -> None:
    client = FakeHttpClient()

    webhook_client(client).post("Slack", SLACK_URL, {"text": "café/x \udc80 \ud800", "n": [1]})

    assert client.requests[0].body == '{"text":"café/x � �","n":[1]}'.encode()
    assert json.loads(client.requests[0].body) == {"text": "café/x � �", "n": [1]}


def test_posts_through_the_urllib_client_by_default() -> None:
    poster = UrllibWebhookPoster()

    assert isinstance(poster._client, UrllibClient)
    # A hostile endpoint cannot make the banned request read megabytes.
    assert poster._client._max_response_bytes == UrllibWebhookPoster.MAX_RESPONSE_BODY == 256 * 1024
