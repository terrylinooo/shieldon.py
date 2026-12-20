"""Tiny real images (2 x 1 pixels) and SVGs for the logo tests."""

import base64
from typing import Final, final


@final
class LogoFiles:
    """Tiny real images (2 x 1 pixels) and SVGs for the logo tests."""

    SVG: Final = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        b'<rect width="10" height="10" fill="#08796d"/></svg>'
    )

    @staticmethod
    def png() -> bytes:
        return _decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAIAAAABAQMAAADO7O3JAAAAA1BMVEUKfW/tccN+AAAACklEQVQI12NgAAAAAgAB4iG8MwAAAABJRU5ErkJggg=="
        )

    @staticmethod
    def jpeg() -> bytes:
        return _decode(
            "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERXRTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2P/wAARCAABAAIDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAX/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAwX/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCWAZFf/9k="
        )

    @staticmethod
    def webp() -> bytes:
        return _decode(
            "UklGRjYAAABXRUJQVlA4ICoAAABwAQCdASoCAAEAAgA0JaACdAFAAAD+71EuBJWrC9/87B/96P/THqIAAAA="
        )

    @staticmethod
    def gif() -> bytes:
        return _decode("R0lGODlhAgABAPAAAAp9bwAAACH5BAAAAAAALAAAAAACAAEAAAICBAoAOw==")


def _decode(text: str) -> bytes:
    return base64.b64decode(text, validate=True)
