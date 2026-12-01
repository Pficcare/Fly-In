"""Zone model: zone types, their movement rules and Zone."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ZoneRestriction:
    """Movement rules attached to a zone type.

    Attributes:
        cost: Turns needed to enter a zone of this type.
        access: False if drones may never enter it (blocked).
        priority: True if pathfinding should prefer this type.
    """

    cost: int
    access: bool
    priority: bool


@dataclass(frozen=True)
class Zone:
    """One zone (hub) of the map, immutable after parsing.

    Attributes:
        name: Unique zone name (no dash, no space).
        coordo: Integer (x, y) coordinates.
        zone_status: Zone type, a key of ZONE_INFO.
        color: Optional display color.
        max_drones: Capacity; None means unlimited (start and end).
    """

    name: str
    coordo: tuple[int, int]
    zone_status: str = "normal"
    color: str | None = None
    max_drones: int | None = 1


ZONE_INFO: dict[str, ZoneRestriction] = {
    "normal": ZoneRestriction(1, True, False),
    "priority": ZoneRestriction(1, True, True),
    "restricted": ZoneRestriction(2, True, False),
    "blocked": ZoneRestriction(1, False, False),
}  # Data du dic ne sont pas frozen
