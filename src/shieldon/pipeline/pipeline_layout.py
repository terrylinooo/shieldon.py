"""The stages of the pipeline in the order they run, each switched on or off."""

from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType
from typing import TypedDict, final

from shieldon import _php
from shieldon.enums.stage_kind import StageKind
from shieldon.pipeline.pipeline_entry import PipelineEntry


class Overrides(TypedDict):
    """The stages switched the other way than the configuration has them."""

    enabled: list[str]
    disabled: list[str]


class LayoutSettings(TypedDict):
    """The settings that store a layout: the values to save and the keys to forget."""

    values: dict[str, list[str]]
    forget: list[str]


@final
class PipelineLayout:
    """The stages of the pipeline in the order they run, each switched on or off.

    What the configuration gives (the default), with what was stored at run
    time over it (the settings ``pipeline.order``, ``pipeline.enabled`` and
    ``pipeline.disabled``, which the Rule components page saves).

    The stored settings hold only what differs from the configuration, so a
    later change to the configuration still takes effect:

    - The default order is the configured stages, in their order and
      switched on; then each built-in stage the configuration leaves out,
      switched off, right after the built-in that comes before it in
      ``BuiltinStages.CLASSES``; then the components built in the panel,
      switched off, before the first filter.
    - Switches: a stage in ``pipeline.enabled`` is on, one in
      ``pipeline.disabled`` is off (it wins should a stage be in both), and
      any other follows the configuration. Adding a built-in to the
      configured stages switches it on, removing one switches it off,
      unless the page switched it the other way.
    - Order: ``pipeline.order`` holds positions only, and is stored only
      when it differs from the default. A stage it does not name (a class
      added to the configuration, a new component) is put right after the
      stage that comes before it in the default order.
    - An id the stored settings name that no stage has (a class removed from
      the configuration, a deleted component) is left out and listed in
      ``unknown``.

    Build one with ``arrange()``; the constructor takes what it computed.

    - ``entries``: the stages in the order they run.
    - ``defaults``: the ids in the default order.
    - ``stored``: whether anything is stored over the configuration.
    - ``unknown``: ids the stored settings name that no stage has.
    """

    __slots__ = ("_default_switches", "_index", "defaults", "entries", "stored", "unknown")

    def __init__(
        self,
        entries: Iterable[PipelineEntry],
        defaults: Iterable[str],
        default_switches: Mapping[str, bool],
        stored: bool,
        unknown: Iterable[str],
    ) -> None:
        self.entries: tuple[PipelineEntry, ...] = tuple(entries)
        self.defaults: tuple[str, ...] = tuple(defaults)
        self._default_switches: Mapping[str, bool] = MappingProxyType(dict(default_switches))
        self.stored = stored
        self.unknown: tuple[str, ...] = tuple(unknown)
        # Each id's position in the entries.
        self._index = MappingProxyType(
            {entry.id(): position for position, entry in enumerate(self.entries)}
        )

    @classmethod
    def arrange(
        cls,
        configured: Iterable[PipelineEntry],
        builtins: Iterable[PipelineEntry],
        components: Iterable[PipelineEntry],
        order: Sequence[str] | None = None,
        enabled: Sequence[str] = (),
        disabled: Sequence[str] = (),
    ) -> "PipelineLayout":
        """Arrange the stages of the configuration with what was stored over it.

        - ``configured``: the configured stages in their order, on (their
          ``enabled`` is ignored).
        - ``builtins``: every built-in stage, in the order of
          ``BuiltinStages.CLASSES``; those configured already are skipped.
        - ``components``: the components built in the panel, by id.
        - ``order``: the stored order, or None when none is stored.
        - ``enabled`` / ``disabled``: the stored ids of the stages switched
          on / off over the configuration.

        Raise TypeError when ``order``, ``enabled`` or ``disabled`` is one
        string, which PHP's ``array`` type refuses.
        """
        _php.refuse_one_string(order, "The order")
        _php.refuse_one_string(enabled, "The stages switched on")
        _php.refuse_one_string(disabled, "The stages switched off")
        configured = tuple(configured)
        by_id: dict[str, PipelineEntry] = {}

        for entry in configured:
            by_id.setdefault(entry.id(), entry.switched(True))

        # Each left-out built-in goes right after the built-in before it.
        after: dict[str, list[str]] = {}
        previous = ""

        for entry in builtins:
            id = entry.id()

            if id not in by_id:
                by_id[id] = entry.switched(False)
                after.setdefault(previous, []).append(id)

            previous = id

        defaults = _followers(after, "")
        listed: set[str] = set()

        for entry in configured:
            if entry.id() not in listed:
                listed.add(entry.id())
                defaults += [entry.id(), *_followers(after, entry.id())]

        first_filter = next(
            (
                position
                for position, id in enumerate(defaults)
                if by_id[id].stage.kind is StageKind.FILTER
            ),
            len(defaults),
        )
        new: list[str] = []

        for entry in components:
            if entry.id() not in by_id:
                by_id[entry.id()] = entry.switched(False)
                new.append(entry.id())

        defaults[first_filter:first_filter] = new
        switches = {id: entry.enabled for id, entry in by_id.items()}

        return cls._merge(by_id, defaults, switches, order, enabled, disabled)

    def rearranged(self, order: Sequence[object], disabled: Sequence[object]) -> "PipelineLayout":
        """This layout in another order and with other switches.

        As the Rule components page saves it: ``order`` must name every
        stage once, and ``disabled`` only stages there are. Every stage not
        in ``disabled`` is on. Raise ValueError when ``order`` is not every
        stage once, or ``disabled`` names a stage there is not, and
        TypeError when either is one string, which PHP's ``array`` type
        refuses.
        """
        _php.refuse_one_string(order, "The order")
        _php.refuse_one_string(disabled, "The stages switched off")
        strings = [id for id in order if isinstance(id, str)]
        off = [id for id in disabled if isinstance(id, str)]
        given = set(strings)

        if (
            len(strings) != len(order)
            or len(given) != len(order)
            or len(given) != len(self._index)
            or not given <= self._index.keys()
        ):
            msg = "The order must name every stage of the pipeline once."
            raise ValueError(msg)

        if len(off) != len(disabled) or not set(off) <= self._index.keys():
            msg = "Only a stage of the pipeline can be switched off."
            raise ValueError(msg)

        off_set = set(off)
        on: list[str] = []
        off_overrides: list[str] = []

        for id, default in self._default_switches.items():
            wanted = id not in off_set

            if wanted and not default:
                on.append(id)
            elif not wanted and default:
                off_overrides.append(id)

        return self._merge(
            self._by_id(),
            list(self.defaults),
            self._default_switches,
            None if tuple(strings) == self.defaults else strings,
            on,
            off_overrides,
        )

    def reset(self) -> "PipelineLayout":
        """The layout the configuration gives on its own, with nothing stored."""
        return self._merge(self._by_id(), list(self.defaults), self._default_switches, None, (), ())

    def _by_id(self) -> dict[str, PipelineEntry]:
        return {entry.id(): entry for entry in self.entries}

    @classmethod
    def _merge(
        cls,
        by_id: Mapping[str, PipelineEntry],
        defaults: list[str],
        switches: Mapping[str, bool],
        order: Sequence[str] | None,
        enabled: Sequence[str],
        disabled: Sequence[str],
    ) -> "PipelineLayout":
        ids: list[str] = []
        seen: set[str] = set()
        # Ordered and without repeats, as PHP's array keys.
        unknown: dict[str, None] = {}

        for id in order or ():
            if id not in by_id:
                unknown[id] = None
            elif id not in seen:
                seen.add(id)
                ids.append(id)

        # A stage the stored order does not name goes right after the stage
        # before it in the default order (first when none is).
        follow: dict[str, list[str]] = {}
        anchor = ""

        for id in defaults:
            if id in seen:
                anchor = id
            else:
                follow.setdefault(anchor, []).append(id)

        merged = list(follow.get("", []))

        for id in ids:
            merged += [id, *follow.get(id, [])]

        on = set(enabled)
        off = set(disabled)

        for id in [*enabled, *disabled]:
            if id not in by_id:
                unknown[id] = None

        entries = [
            by_id[id].switched(False if id in off else (True if id in on else switches[id]))
            for id in merged
        ]

        return cls(
            entries,
            defaults,
            switches,
            order is not None or bool(enabled) or bool(disabled),
            unknown,
        )

    def ids(self) -> list[str]:
        return list(self._index)

    def enabled(self) -> list[PipelineEntry]:
        """The stages switched on, in the order they run."""
        return [entry for entry in self.entries if entry.enabled]

    def find(self, id: str) -> PipelineEntry | None:
        position = self._index.get(id)
        return None if position is None else self.entries[position]

    def is_enabled(self, id: str) -> bool:
        entry = self.find(id)
        return entry is not None and entry.enabled

    def moved(self) -> bool:
        """Whether the order differs from the default one."""
        return tuple(self._index) != self.defaults

    def overrides(self) -> Overrides:
        """The stages switched the other way than the configuration has them."""
        overrides: Overrides = {"enabled": [], "disabled": []}

        for entry in self.entries:
            if entry.enabled != self._default_switches[entry.id()]:
                overrides["enabled" if entry.enabled else "disabled"].append(entry.id())

        return overrides

    def differs_from_default(self) -> bool:
        """Whether the order or a switch differs from what the configuration gives on its own."""
        overrides = self.overrides()
        return self.moved() or bool(overrides["enabled"]) or bool(overrides["disabled"])

    def to_settings(self) -> LayoutSettings:
        """The settings that store this layout over the configuration.

        The order when it differs from the default, and the switches that
        differ. What does not differ is forgotten, so it follows the
        configuration again.
        """
        overrides = self.overrides()
        settings: LayoutSettings = {"values": {}, "forget": []}
        stored = {
            "pipeline.order": self.ids() if self.moved() else [],
            "pipeline.enabled": overrides["enabled"],
            "pipeline.disabled": overrides["disabled"],
        }

        for key, ids in stored.items():
            if ids:
                settings["values"][key] = ids
            else:
                settings["forget"].append(key)

        return settings


def _followers(after: Mapping[str, list[str]], id: str) -> list[str]:
    """The built-ins that go after ``id``, each followed by its own."""
    ids: list[str] = []

    for following in after.get(id, []):
        ids += [following, *_followers(after, following)]

    return ids
