"""A CAPTCHA whose form needs styles of its own."""

from abc import ABC, abstractmethod


class HasStyles(ABC):
    """A CAPTCHA whose form needs styles of its own.

    The page puts them in a ``<style>`` element in its ``<head>``, with the
    CSP nonce if it has one, so the form's markup carries no style attribute
    for a policy to refuse. A page that shows a driver checks
    ``isinstance(captcha, HasStyles)``, an app's own driver included.

    An ``abc.ABC`` a driver subclasses, not a structural Protocol, so an
    unrelated ``styles()`` method is never taken for one (as ``Resettable``).
    """

    __slots__ = ()

    @abstractmethod
    def styles(self) -> str:
        """A stylesheet, as plain CSS without a ``<style>`` element."""
