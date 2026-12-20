"""The image formats a custom logo may be in."""

from enum import StrEnum


class LogoFormat(StrEnum):
    """The image formats a custom logo may be in (``shieldon.branding.logo.Logo``)."""

    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"
    SVG = "svg"

    def mime_type(self) -> str:
        """The Content-Type to serve the logo with."""
        match self:
            case LogoFormat.PNG:
                return "image/png"
            case LogoFormat.JPEG:
                return "image/jpeg"
            case LogoFormat.WEBP:
                return "image/webp"
            case LogoFormat.SVG:
                return "image/svg+xml"
