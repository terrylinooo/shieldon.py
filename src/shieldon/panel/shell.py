"""The HTML page every page of the admin panel is."""

import json
from html import escape
from typing import Final, TypedDict, final

from shieldon.enums.panel_locale import PanelLocale
from shieldon.panel.logo.panel_logo import LogoState

# The shell's own words before the frontend runs (PHP: resources/lang/*/panel.php).
_LOADING: Final = {
    PanelLocale.ARABIC: "جارٍ تحميل لوحة تحكم Shieldon…",
    PanelLocale.GERMAN: "Shieldon-Panel wird geladen…",
    PanelLocale.ENGLISH: "Loading the Shieldon panel…",
    PanelLocale.SPANISH: "Cargando el panel de Shieldon…",
    PanelLocale.FRENCH: "Chargement du panneau Shieldon…",
    PanelLocale.INDONESIAN: "Memuat panel Shieldon…",
    PanelLocale.ITALIAN: "Caricamento del pannello di Shieldon…",
    PanelLocale.JAPANESE: "Shieldon 管理パネルを読み込んでいます…",
    PanelLocale.KOREAN: "Shieldon 패널을 불러오는 중…",
    PanelLocale.BRAZILIAN_PORTUGUESE: "Carregando o painel do Shieldon…",
    PanelLocale.RUSSIAN: "Загрузка панели Shieldon…",
    PanelLocale.TURKISH: "Shieldon paneli yükleniyor…",
    PanelLocale.VIETNAMESE: "Đang tải bảng quản trị Shieldon…",
    PanelLocale.SIMPLIFIED_CHINESE: "正在加载 Shieldon 管理面板…",
    PanelLocale.TRADITIONAL_CHINESE: "正在載入 Shieldon 管理面板…",
}
_NOSCRIPT: Final = {
    PanelLocale.ARABIC: "تتطلب لوحة تحكم Shieldon تفعيل JavaScript. فعّله ثم أعِد تحميل الصفحة.",
    PanelLocale.GERMAN: (
        "Das Shieldon-Panel benötigt JavaScript. Aktivieren Sie es und laden Sie die Seite neu."
    ),
    PanelLocale.ENGLISH: "The Shieldon panel needs JavaScript. Turn it on and reload the page.",
    PanelLocale.SPANISH: "El panel de Shieldon necesita JavaScript. Actívelo y recargue la página.",
    PanelLocale.FRENCH: (
        "Le panneau Shieldon nécessite JavaScript. Activez-le et rechargez la page."
    ),
    PanelLocale.INDONESIAN: (
        "Panel Shieldon memerlukan JavaScript. Aktifkan JavaScript, lalu muat ulang halaman."
    ),
    PanelLocale.ITALIAN: (
        "Il pannello di Shieldon richiede JavaScript. Attivalo e ricarica la pagina."
    ),
    PanelLocale.JAPANESE: (
        "Shieldon 管理パネルには JavaScript が必要です。"
        "有効にしてからページを再読み込みしてください。"
    ),
    PanelLocale.KOREAN: (
        "Shieldon 패널을 사용하려면 JavaScript가 필요합니다. "
        "JavaScript를 켠 뒤 페이지를 새로고침하세요."
    ),
    PanelLocale.BRAZILIAN_PORTUGUESE: (
        "O painel do Shieldon precisa de JavaScript. Ative-o e recarregue a página."
    ),
    PanelLocale.RUSSIAN: (
        "Для панели Shieldon нужен JavaScript. Включите его и перезагрузите страницу."
    ),
    PanelLocale.TURKISH: (
        "Shieldon paneli için JavaScript gerekir. JavaScript'i açıp sayfayı yeniden yükleyin."
    ),
    PanelLocale.VIETNAMESE: (
        "Bảng quản trị Shieldon cần JavaScript. Hãy bật JavaScript và tải lại trang."
    ),
    PanelLocale.SIMPLIFIED_CHINESE: "Shieldon 管理面板需要 JavaScript。请启用后重新加载页面。",
    PanelLocale.TRADITIONAL_CHINESE: "Shieldon 管理面板需要 JavaScript。請開啟後重新載入頁面。",
}
# Only when the package was installed without its build, from a checkout
# that never ran it: the files cannot go missing from a wheel.
_MISSING: Final = (
    "The panel's built files are missing from this installation of shieldon. "
    "Reinstall the package, or build them: npm ci && npm run build in resources/panel."
)
# JSON in a <script> element: no "<", ">", "&" or "'" that HTML could read
# (PHP's @json does the same, with JSON_HEX_TAG, JSON_HEX_AMP and JSON_HEX_APOS).
_SCRIPT_SAFE: Final = str.maketrans(
    {"<": "\\u003C", ">": "\\u003E", "&": "\\u0026", "'": "\\u0027"}
)


class ShellBootstrap(TypedDict):
    """The contract's ``ShellBootstrap``: the settings the shell hands the frontend."""

    basePath: str
    apiPath: str
    csrfToken: str | None
    locale: str
    appName: str
    logo: LogoState
    auth: str


@final
class Shell:
    """The HTML page every page of the admin panel is (PHP: resources/views/panel.blade.php).

    It loads the built frontend and hands it its settings as JSON in
    ``<script type="application/json" id="shieldon-panel-config">``, not
    an inline script, and has no style attributes: a
    Content-Security-Policy without 'unsafe-inline' for scripts allows it.
    """

    __slots__ = ()

    @staticmethod
    def render(
        locale: PanelLocale,
        static: str,
        script: str | None,
        styles: list[str],
        bootstrap: ShellBootstrap,
    ) -> str:
        """The page, with the built files' URLs under ``static`` (``/shieldon/static``)."""

        def url(file: str) -> str:
            return escape(f"{static}/{file}")

        config = json.dumps(bootstrap, separators=(",", ":")).translate(_SCRIPT_SAFE)
        links = "".join(f'\n    <link rel="stylesheet" href="{url(style)}">' for style in styles)
        alert = (
            ""
            if script is not None
            else f'\n    <div role="alert" class="shieldon-shell-note shieldon-shell-alert">'
            f"<p>{escape(_MISSING)}</p></div>"
        )
        entry = (
            "" if script is None else f'\n    <script type="module" src="{url(script)}"></script>'
        )

        return f"""<!DOCTYPE html>
<html lang="{escape(locale.tag())}" dir="{locale.direction()}">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="noindex, nofollow">
    <meta name="color-scheme" content="light">
    <link rel="icon" type="image/png" sizes="32x32" href="{url("favicon-32.png")}">
    <link rel="icon" type="image/svg+xml" sizes="any" href="{url("favicon.svg")}">
    <link rel="apple-touch-icon" href="{url("apple-touch-icon.png")}">
    <title>Shieldon</title>
    <style>
        :root {{ color-scheme: light; }}
        .shieldon-shell-note {{ margin: 1rem; font-family: system-ui, sans-serif; }}
        .shieldon-shell-alert {{ padding: 1rem; border: 2px solid #b45309; border-radius: 0.5rem; }}
        .shieldon-shell-alert p {{ margin: 0 0 0.5rem; }}
    </style>{links}
</head>
<body>{alert}
    <div id="shieldon-panel">
        <p class="shieldon-shell-note">{escape(_LOADING[locale])}</p>
    </div>
    <noscript><p class="shieldon-shell-note">{escape(_NOSCRIPT[locale])}</p></noscript>
    <script type="application/json" id="shieldon-panel-config">{config}</script>{entry}
</body>
</html>
"""
