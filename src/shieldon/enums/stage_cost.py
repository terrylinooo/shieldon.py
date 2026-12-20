"""What running a stage costs on each request it sees."""

from enum import StrEnum


class StageCost(StrEnum):
    """What running a stage costs on each request it sees, from cheapest to dearest.

    The order judge (OrderJudge) and the panel's dry run (PipelineTrial)
    read it. MEMORY reads the request only, in memory, and keeps nothing (no
    store, no network), so a dry run may run it; DATABASE is one lookup in
    the database per request (RuleListRule); COUNTERS writes to the counter
    store per request (the filters); DNS may make DNS lookups, which can
    block for the resolver's timeout.
    """

    MEMORY = "memory"
    DATABASE = "database"
    COUNTERS = "counters"
    DNS = "dns"

    def rank(self) -> int:
        """How dear it is next to the others.

        A stage with a higher rank placed before a cheaper one that could
        have decided first costs for nothing.
        """
        match self:
            case StageCost.MEMORY:
                return 0
            case StageCost.DATABASE:
                return 1
            case StageCost.COUNTERS:
                return 2
            case StageCost.DNS:
                return 3
