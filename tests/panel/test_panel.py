"""Panel: the routes of this stage, their sessions and their headers."""

import json
from pathlib import Path

import pytest
from tests.fakes.logo_files import LogoFiles
from tests.fakes.panels import make_panel, signed_in

from shieldon.branding.logo import Logo
from shieldon.panel.assets import PanelAssets
from shieldon.panel.panel import LOGO_CSP, Panel
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse
from shieldon.panel.shell import ShellBootstrap

HTML = {"accept": "text/html,application/xhtml+xml"}
JSON = {"accept": "application/json", "x-requested-with": "XMLHttpRequest"}


class StoredLogo:
    def __init__(self, logo: Logo | None) -> None:
        self.logo = logo

    def get(self) -> Logo | None:
        return self.logo


class BrokenLogo:
    def get(self) -> Logo | None:
        raise OSError("the files table is not there")


def get(
    panel: Panel,
    path: str,
    cookie: str | None = None,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    query: dict[str, str] | None = None,
    body: bytes = b"",
) -> PanelResponse:
    sent = dict(headers or HTML)

    if cookie is not None:
        sent["cookie"] = f"shieldon_session={cookie}"

    return panel.handle(PanelRequest(method, path, query or {}, sent, body, "127.0.0.1"))


def bootstrap(response: PanelResponse) -> ShellBootstrap:
    page = response.body.decode()
    start = page.index('id="shieldon-panel-config">') + len('id="shieldon-panel-config">')
    data: ShellBootstrap = json.loads(page[start : page.index("</script>", start)])
    return data


def session_of(response: PanelResponse) -> str:
    cookie = response.header("set-cookie")
    assert cookie is not None
    return cookie.split(";")[0].partition("=")[2]


def test_every_answer_refuses_to_be_framed() -> None:
    panel, _ = make_panel()

    for path in [
        "/shieldon/login",
        "/shieldon/nowhere",
        "/shieldon/static/favicon.svg",
        "/elsewhere",
    ]:
        response = get(panel, path)
        assert response.header("x-frame-options") == "DENY"
        assert response.header("content-security-policy") == "frame-ancestors 'none'"


def test_the_login_page_opens_a_session_with_a_csrf_token() -> None:
    panel, _ = make_panel()
    response = get(panel, "/shieldon/login")
    cookie = response.header("set-cookie") or ""
    session_id = session_of(response)

    assert response.status == 200
    assert response.header("cache-control") == "no-store, private"
    assert response.header("x-robots-tag") == "noindex, nofollow"
    assert cookie == (
        f"shieldon_session={session_id}; Path=/shieldon; Max-Age=7200; HttpOnly; SameSite=Lax"
    )

    session = panel.sessions.read(session_id)

    assert session is not None
    assert bootstrap(response)["csrfToken"] == session.csrf_token

    again = get(panel, "/shieldon/login", session_id)

    assert session_of(again) == session_id
    assert bootstrap(again)["csrfToken"] == session.csrf_token


def test_a_cookie_of_no_session_gets_a_new_one() -> None:
    panel, _ = make_panel()

    assert session_of(get(panel, "/shieldon/login", "x" * 43)) != "x" * 43


def test_the_cookie_is_secure_by_default() -> None:
    panel, _ = make_panel(secure_cookie=True, cookie_name="panel", path="/admin/waf")
    cookie = get(panel, "/admin/waf/login").header("set-cookie") or ""

    assert cookie.startswith("panel=")
    assert cookie.endswith("; Path=/admin/waf; Max-Age=7200; HttpOnly; SameSite=Lax; Secure")


def test_a_guest_goes_to_the_login_page_or_gets_401() -> None:
    panel, _ = make_panel(path="/admin")

    for path in ["/admin", "/admin/", "/admin/rules", "/admin/logo"]:
        redirect = get(panel, path)
        assert (redirect.status, redirect.header("location")) == (302, "/admin/login")
        assert redirect.header("set-cookie") is not None

        refused = get(panel, path, headers=JSON)
        assert refused.status == 401
        assert json.loads(refused.body) == {
            "message": "Unauthenticated.",
            "reason": "unauthenticated",
        }


def test_someone_signed_in_gets_every_page() -> None:
    panel, _ = make_panel()
    cookie = signed_in(panel, "vera")

    for path in ["/shieldon", "/shieldon/", "/shieldon/edge/ranges/aws", "/shieldon/api-docs/mcp"]:
        response = get(panel, path, cookie)
        assert response.status == 200, path
        assert bootstrap(response)["basePath"] == "/shieldon"


@pytest.mark.parametrize(
    "path",
    [
        "/shieldon/rules/",
        "/shieldon/edge/AWS",
        "/shieldon/unknown",
        "/shieldon/api/dashboard",
        "/shieldonx",
        "/",
    ],
)
def test_anything_else_is_not_found(path: str) -> None:
    panel, _ = make_panel()
    cookie = signed_in(panel, "ada")
    page = get(panel, path, cookie)
    answer = get(panel, path, cookie, headers=JSON)

    assert page.status == 404
    assert page.header("content-type") == "text/html; charset=utf-8"
    assert page.header("set-cookie") is None
    assert (answer.status, json.loads(answer.body)) == (404, {"message": ""})


def test_the_pages_take_only_get_and_head() -> None:
    panel, _ = make_panel()
    page = get(panel, "/shieldon/login", method="POST")
    answer = get(panel, "/shieldon/static/favicon.svg", method="DELETE", headers=JSON)
    head = get(panel, "/shieldon/login", method="HEAD")

    assert (page.status, page.header("allow")) == (405, "GET, HEAD")
    assert page.header("content-type") == "text/html; charset=utf-8"
    assert (answer.status, answer.header("allow")) == (405, "GET, HEAD")
    assert json.loads(answer.body)["message"].startswith("The DELETE method is not supported")
    assert head.status == 200


def test_refuses_a_body_too_large() -> None:
    panel, _ = make_panel()
    response = get(panel, "/shieldon/login", method="POST", body=b"x" * (Panel.MAX_BODY + 1))

    assert response.status == 413
    assert get(panel, "/shieldon/login", body=b"x" * Panel.MAX_BODY).status == 200


def test_serves_the_built_files_to_anyone() -> None:
    panel, _ = make_panel()
    assets = PanelAssets()
    script = assets.script()
    assert script is not None
    response = get(panel, f"/shieldon/static/{script}")

    assert response.status == 200
    assert response.header("content-type") == "text/javascript; charset=utf-8"
    assert response.header("cache-control") == "public, max-age=31536000, immutable"
    assert response.header("x-content-type-options") == "nosniff"
    assert response.header("set-cookie") is None
    assert get(panel, "/shieldon/static/manifest.json").status == 404


def test_the_shell_names_the_built_files() -> None:
    panel, _ = make_panel()
    page = get(panel, "/shieldon/login").body.decode()
    assets = PanelAssets()

    assert f'src="/shieldon/static/{assets.script()}"' in page

    for style in assets.styles():
        assert f'href="/shieldon/static/{style}"' in page


def test_the_shell_says_when_the_build_is_missing(tmp_path: Path) -> None:
    panel, _ = make_panel()
    bare = Panel(panel.options, PanelAssets(tmp_path))

    assert 'role="alert"' in get(bare, "/shieldon/login").body.decode()


def test_the_bootstrap_carries_the_options() -> None:
    panel, _ = make_panel(app_name="  ", locale="zh_TW")
    response = get(panel, "/shieldon/login")

    assert bootstrap(response)["appName"] == "Shieldon"
    assert bootstrap(response)["locale"] == "zh_TW"
    assert response.body.decode().startswith('<!DOCTYPE html>\n<html lang="zh-TW" dir="ltr">')

    named, _ = make_panel(app_name="Example Shop")

    assert bootstrap(get(named, "/shieldon/login"))["appName"] == "Example Shop"

    # As PHP: a name that is not blank is sent as it is.
    spaced, _ = make_panel(app_name=" Example Shop ")

    assert bootstrap(get(spaced, "/shieldon/login"))["appName"] == " Example Shop "


def test_someone_signed_in_sees_the_configured_logo_and_a_guest_shieldon_s() -> None:
    panel, _ = make_panel(logo_url="https://cdn.example.com/logo.svg")
    cookie = signed_in(panel, "ada")

    assert bootstrap(get(panel, "/shieldon/", cookie))["logo"] == {
        "url": "https://cdn.example.com/logo.svg",
        "custom": False,
        "max_bytes": 262144,
    }
    assert bootstrap(get(panel, "/shieldon/login"))["logo"]["url"] is None


def test_serves_an_uploaded_logo_cached_by_its_version() -> None:
    logo = Logo(LogoFiles.png())
    panel, _ = make_panel(logo=StoredLogo(logo))
    cookie = signed_in(panel, "ada")

    assert bootstrap(get(panel, "/shieldon/", cookie))["logo"] == {
        "url": f"/shieldon/logo?v={logo.version()}",
        "custom": True,
        "max_bytes": 262144,
    }

    response = get(panel, "/shieldon/logo", cookie, query={"v": logo.version()})

    assert response.status == 200
    assert response.body == logo.bytes
    assert response.header("content-type") == "image/png"
    assert response.header("content-disposition") == 'inline; filename="logo.png"'
    assert response.header("x-content-type-options") == "nosniff"
    assert response.header("cache-control") == "private, max-age=31536000, immutable"
    assert [value for name, value in response.headers if name == "Content-Security-Policy"] == [
        LOGO_CSP,
        "frame-ancestors 'none'",
    ]
    assert get(panel, "/shieldon/logo", cookie).header("cache-control") == "private, no-cache"


def test_a_logo_that_cannot_be_read_leaves_shieldon_s() -> None:
    panel, _ = make_panel(logo=BrokenLogo())
    cookie = signed_in(panel, "ada")

    assert bootstrap(get(panel, "/shieldon/", cookie))["logo"]["custom"] is False


def test_a_sign_in_that_ended_is_a_guest_again() -> None:
    panel, clock = make_panel()
    cookie = signed_in(panel, "ada")
    clock.advance(31 * 60)
    response = get(panel, "/shieldon/rules", cookie)

    assert response.status == 302
    assert session_of(response) == cookie, "the session stays, signed out"
    assert get(panel, "/shieldon/login", cookie).status == 200
