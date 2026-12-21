"""The app's routes as a list of the paths it serves."""

from collections.abc import Iterable
from typing import final

from shieldon import _php
from shieldon.inspection.visitor import Visitor
from shieldon.probes.probe_catalogue import ProbeCatalogue


@final
class StaticAppRoutes:
    """The app's routes as a list of the paths it serves, written as ProbePattern writes them.

    ("/info.php", "/admin/", "**/status.json"), for a platform without a
    router to ask: ProbeRule lets a path of the list through, whatever a
    pattern of the catalogue says. It is an ``AppRoutes``.

    It holds a catalogue of one group, so a path is compared as the probes
    are: decoded, resolved, in lower case.

    Unlike the catalogue's exceptions, which say a path is never a probe for
    whatever reason (a page the web server serves without the app, an old
    link kept alive), this says which paths are the app's own: a ProbeRule
    built without it takes only the exceptions for those. The effect on a
    request is the same; keeping the app's paths here leaves the exceptions
    to say why the others pass.
    """

    def __init__(self, paths: Iterable[object]) -> None:
        """Raise InvalidProbePattern when a path does not fit the patterns' syntax.

        Raise TypeError when ``paths`` is one string rather than a list.
        """
        _php.refuse_one_string(paths, "The app's paths")
        self._paths = ProbeCatalogue({"app": list(paths)})

    def answering(self, visitor: Visitor) -> str | None:
        """The pattern of the list that takes the visitor's path, or None."""
        found = self._paths.find(visitor.normalized_path)

        return None if found is None else found.pattern
