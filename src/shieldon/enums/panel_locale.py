"""The languages the admin panel speaks."""

from enum import StrEnum


class PanelLocale(StrEnum):
    """The languages the admin panel speaks (the contract's ``Locale``).

    PHP: Shieldon\\Laravel\\Enums\\Locale. The values are the frontend's;
    any other locale falls back to English there.
    """

    ENGLISH = "en"
    TRADITIONAL_CHINESE = "zh_TW"
    SIMPLIFIED_CHINESE = "zh_CN"
    JAPANESE = "ja"
    KOREAN = "ko"
    FRENCH = "fr"
    GERMAN = "de"
    SPANISH = "es"
    BRAZILIAN_PORTUGUESE = "pt_BR"
    ITALIAN = "it"
    RUSSIAN = "ru"
    TURKISH = "tr"
    VIETNAMESE = "vi"
    INDONESIAN = "id"
    ARABIC = "ar"

    def tag(self) -> str:
        """The language tag of the shell's ``<html lang>``: ``zh-TW`` for ``zh_TW``."""
        return self.value.replace("_", "-")

    def direction(self) -> str:
        """The direction of the shell's ``<html dir>``: ``rtl`` for Arabic, ``ltr`` otherwise."""
        return "rtl" if self is PanelLocale.ARABIC else "ltr"
