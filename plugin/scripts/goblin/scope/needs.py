"""Find each cut that breaks something they keep, and name both ways out."""

from collections.abc import Iterator
from dataclasses import dataclass

from goblin.scope.choices import Choice, Scope
from goblin.spec.needs import Need, is_missing
from goblin.spec.stops import STOPS


@dataclass(frozen=True)
class Break:
    """A feature that's kept, and the one it needs that was cut too far."""

    kept: Choice
    cut: Choice
    need: Need

    def describe(self) -> str:
        """Say what's wrong, and what goes wrong because of it."""
        return (
            f"{self.kept.feature.name} at {self.kept.stop} needs "
            f"{self.cut.feature.name} at {self.need.at_least} or higher, and that's "
            f"at {self.cut.stop}. {self.need.why}"
        )

    def ways_out(self) -> str:
        """Name both ways out, with the ID and the size that settle each one."""
        lower = STOPS[STOPS.index(self.need.since) - 1]
        return (
            f"Set {self.cut.feature.name} ({self.cut.feature.id}) to "
            f"{self.need.at_least}, or {self.kept.feature.name} "
            f"({self.kept.feature.id}) to {lower}."
        )


def find_breaks(scope: Scope) -> Iterator[Break]:
    """Yield each kept feature that lacks something it needs."""
    choices = {choice.feature.id: choice for choice in scope.choices}
    for kept in scope.choices:
        for need in kept.feature.needs:
            cut = choices[need.feature]
            if is_missing(need.since, kept.stop, need.at_least, cut.stop):
                yield Break(kept, cut, need)
