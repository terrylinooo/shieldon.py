"""Why a file was refused as a logo (``InvalidLogo.problem``)."""

from enum import StrEnum


class LogoProblem(StrEnum):
    """Why a file was refused as a logo (``InvalidLogo.problem``).

    So a form can word the refusal in the reader's language.
    """

    TOO_LARGE = "too_large"
    UNSUPPORTED = "unsupported"
    UNSAFE_SVG = "unsafe_svg"
