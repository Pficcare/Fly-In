"""Reservation table: plan each drone's departure turn."""

from dataclasses import dataclass

from parser import Map


@dataclass(frozen=True)
class Step:
    """One planned action of a drone, for one turn.

    Attributes:
        turn: Turn of the action (1-based).
        zone: Zone occupied at the end of the turn, None while in flight.
        link: Connection used this turn, None when landing.
        move: Text printed for this turn (zone, or 'a-b' in flight).
    """

    turn: int
    zone: str | None
    link: frozenset[str] | None
    move: str


class Clock:
    """Plan the departure turn of every drone.

    All drones follow the same path and never wait en route: a drone
    only delays its departure from start until its whole itinerary fits
    in the zone and connection capacities left by the drones already
    booked.
    """

    def __init__(self, path: list[str], map_info: Map) -> None:
        """Prepare empty reservation tables.

        Args:
            path: Zone names from start to end.
            map_info: The parsed map.
        """
        self.path = path
        self.map_info = map_info
        self.link_capacity: dict[frozenset[str], int] = (
            self.gen_link_capacity()
        )
        self.zone_booked: dict[tuple[str, int], int] = {}
        self.link_booked: dict[tuple[frozenset[str], int], int] = {}
        self.result: list[list[str]] = []
        self.start_turn: dict[int, int] = {}

    def gen_link_capacity(self) -> dict[frozenset[str], int]:
        """Capacity of each connection on the path.

        Returns:
            Capacity by connection (frozenset of its two zones).
        """
        link_capacity: dict[frozenset[str], int] = {}

        for i in range(len(self.path) - 1):
            curr_zone = self.path[i]
            next_zone = self.path[i + 1]
            key = frozenset({curr_zone, next_zone})
            capacity = self.map_info.connections[curr_zone][next_zone]
            link_capacity[key] = capacity
        return link_capacity

    def itinerary(self, start_turn: int) -> list[Step]:
        """Timed steps of a drone that waits `start_turn` turns at start.

        A move toward a restricted zone takes two steps: take-off on the
        connection, then landing on the next turn.

        Args:
            start_turn: Number of turns the drone waits at start.

        Returns:
            One Step per turn, until the end zone.
        """
        steps: list[Step] = []
        turn = start_turn

        for i in range(len(self.path) - 1):
            curr_zone = self.path[i]
            next_zone = self.path[i + 1]
            link = frozenset({curr_zone, next_zone})
            if self.map_info.nodes[next_zone].zone_status == "restricted":
                move = f"{curr_zone}-{next_zone}"
                steps.append(Step(turn + 1, None, link, move))
                steps.append(Step(turn + 2, next_zone, None, next_zone))
                turn += 2
            else:
                steps.append(Step(turn + 1, next_zone, link, next_zone))
                turn += 1
        return steps

    def valid_step(self, steps: list[Step]) -> bool:
        """Check an itinerary against the reservation tables.

        Args:
            steps: Itinerary to check.

        Returns:
            True if no zone or connection would exceed its capacity.
        """
        for step in steps:
            if step.zone is not None:
                limit = self.map_info.nodes[step.zone].max_drones
                booked = self.zone_booked.get((step.zone, step.turn), 0)
                if limit is not None and booked >= limit:
                    return False
            if step.link is not None:
                limit = self.link_capacity[step.link]
                booked = self.link_booked.get((step.link, step.turn), 0)
                if booked >= limit:
                    return False
        return True

    def book(self, steps: list[Step], drone_id: int) -> None:
        """Reserve an itinerary and write its moves in the result.

        Args:
            steps: Itinerary to reserve.
            drone_id: Drone identifier, for the output.
        """
        for step in steps:
            if step.zone is not None:
                zone_key = (step.zone, step.turn)
                booked = self.zone_booked.get(zone_key, 0)
                self.zone_booked[zone_key] = booked + 1
            if step.link is not None:
                link_key = (step.link, step.turn)
                booked = self.link_booked.get(link_key, 0)
                self.link_booked[link_key] = booked + 1
            while len(self.result) < step.turn:
                self.result.append([])
            self.result[step.turn - 1].append(f"D{drone_id}-{step.move}")

    def from_time_to_space(self) -> None:
        """Book every drone, in order, at its earliest valid departure.

        Fills start_turn (turn of each drone's first move) and result.
        """
        start: int = 0

        for d_id in range(1, self.map_info.map_drone_lmt + 1):
            while True:
                steps = self.itinerary(start)
                if self.valid_step(steps):
                    self.start_turn[d_id] = start + 1
                    self.book(steps, d_id)
                    break
                start += 1
