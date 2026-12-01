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
    """Choose a path and a departure turn for every drone.

    A drone never waits en route: it only delays its departure from
    start until its whole itinerary fits in the zone and connection
    capacities left by the drones already booked. Among the paths, it
    takes the one where it arrives first.
    """

    def __init__(self, paths: list[list[str]], map_info: Map) -> None:
        """Prepare empty reservation tables.

        Args:
            paths: The paths found by PathFinder, each from start to end.
            map_info: The parsed map.
        """
        self.paths = paths
        self.map_info = map_info
        self.link_capacity: dict[frozenset[str], int] = (
            self.gen_link_capacity()
        )
        self.zone_booked: dict[tuple[str, int], int] = {}
        self.link_booked: dict[tuple[frozenset[str], int], int] = {}
        self.result: list[list[str]] = []
        self.start_turn: dict[int, int] = {}
        self.route: dict[int, int] = {}  # drone id -> index in self.paths

    def gen_link_capacity(self) -> dict[frozenset[str], int]:
        """Capacity of each connection used by the paths.

        Returns:
            Capacity by connection (frozenset of its two zones).
        """
        link_capacity: dict[frozenset[str], int] = {}

        for path in self.paths:
            for i in range(len(path) - 1):
                curr_zone = path[i]
                next_zone = path[i + 1]
                key = frozenset({curr_zone, next_zone})
                capacity = self.map_info.connections[curr_zone][next_zone]
                link_capacity[key] = capacity
        return link_capacity

    def itinerary(self, path: list[str], start_turn: int) -> list[Step]:
        """Timed steps of a drone that waits `start_turn` turns at start.

        A move toward a restricted zone takes two steps: take-off on the
        connection, then landing on the next turn.

        Args:
            path: Zone names from start to end.
            start_turn: Number of turns the drone waits at start.

        Returns:
            One Step per turn, until the end zone.
        """
        steps: list[Step] = []
        turn = start_turn

        for i in range(len(path) - 1):
            curr_zone = path[i]
            next_zone = path[i + 1]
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

    def first_free_start(self, path: list[str], start: int) -> int:
        """Earliest valid number of turns to wait at start on a path.

        Args:
            path: Zone names from start to end.
            start: Wait to try first (earlier ones already failed).

        Returns:
            The first wait, from `start` on, whose itinerary is valid.
        """
        while not self.valid_step(self.itinerary(path, start)):
            start += 1
        return start

    def from_time_to_space(self) -> None:
        """Book every drone, in order, on the path where it arrives first.

        For each path, the search starts from the wait found for the
        previous drone: reservations are only ever added, so an earlier
        wait that failed would fail again. Fills start_turn (turn of each
        drone's first move), route (its path) and result.
        """
        start: list[int] = [0] * len(self.paths)  # one wait per path

        for d_id in range(1, self.map_info.map_drone_lmt + 1):
            best = 0
            best_arrival = -1
            for i, path in enumerate(self.paths):
                start[i] = self.first_free_start(path, start[i])
                arrival = self.itinerary(path, start[i])[-1].turn
                if best_arrival == -1 or arrival < best_arrival:
                    best = i
                    best_arrival = arrival
            self.start_turn[d_id] = start[best] + 1
            self.route[d_id] = best
            self.book(self.itinerary(self.paths[best], start[best]), d_id)
