"""Drone: one drone, its path and its progress along it."""

from errors import SimulationError
from zone import ZONE_INFO, Zone


# Creation de la class Drone et de sa logic


class Drone:
    """A drone following its own path from start to end."""

    def __init__(
        self, drone_id: int, drone_path: list[Zone], start_turn: int
    ) -> None:
        """Place the drone on the first zone of its path.

        Args:
            drone_id: Unique identifier (1-based).
            drone_path: Zones from start to end.
            start_turn: First turn the drone may leave start.
        """
        self._drone_id: int = drone_id
        self.drone_path = drone_path
        self.flyin: bool = False
        self.move_cost: int = self.path_cost()
        self.index: int = 0
        self.start_turn = start_turn

    @property
    def drone_id(self) -> int:
        """Identifier of the drone (read-only)."""
        return self._drone_id

    def update_position(self) -> None:
        """Move to the next zone and subtract its cost.

        Raises:
            SimulationError: If the drone is already on the end zone.
        """
        if self.index < len(self.drone_path) - 1:
            self.index += 1
            status = self.drone_path[self.index].zone_status
            self.move_cost -= ZONE_INFO[status].cost
        else:
            raise SimulationError(f"D{self._drone_id} is already on the end")

    def return_position(self) -> str:
        """Name of the current zone (the one left, while in flight).

        Returns:
            The zone name.
        """
        return self.drone_path[self.index].name

    def path_cost(self) -> int:
        """Total cost of the path in turns, start excluded.

        Returns:
            Sum of the costs of the zones entered.
        """
        cost: int = 0

        for i in range(1, len(self.drone_path)):
            cost += ZONE_INFO[self.drone_path[i].zone_status].cost
        return cost

    def switch_mode(self) -> None:
        """Toggle the in-flight state (restricted take-off or landing)."""
        if not self.flyin:
            self.flyin = True
        else:
            self.flyin = False

    def reach_the_end(self) -> bool:
        """Whether the drone is on the end zone.

        Returns:
            True once the drone is delivered.
        """
        return self.index == len(self.drone_path) - 1

    def key_tuple(self) -> tuple[int, bool, int]:
        """Sort key: order in which the Engine moves the drones.

        Least remaining cost first; on a tie, drones in flight first;
        then by id.

        Returns:
            (remaining cost, not in flight, id).
        """
        return (self.move_cost, not self.flyin, self._drone_id)
