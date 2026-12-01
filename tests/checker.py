"""Independent checker: replays a Fly-in output and checks the rules."""

from parser import Map


class InvalidOutput(Exception):
    """The output breaks a rule of the subject."""


class OutputChecker:
    """Replay an output turn by turn, using only the map and the rules.

    It reuses neither Clock nor Engine, so a bug in them cannot hide
    itself. Rules checked:

    - a move goes to an adjacent zone, never to a blocked one;
    - a restricted zone is reached by a take-off ('D<id>-<a>-<b>') and
      a landing ('D<id>-<b>') on the next turn, never in one move;
    - a drone moves at most once per turn and never leaves the end;
    - at the end of each turn, no zone holds more than max_drones
      (start and end are unlimited) and no connection is used by more
      than max_link_capacity drones;
    - at the end, every drone is on the end zone.
    """

    def __init__(self, map_info: Map) -> None:
        """Put every drone on the start zone.

        Args:
            map_info: The parsed map the output was computed for.
        """
        self.map = map_info
        self.position: dict[int, str] = {}
        self.flying: dict[int, str] = {}  # drone -> restricted zone ahead
        for drone in range(1, map_info.map_drone_lmt + 1):
            self.position[drone] = map_info.start.name

    def check(self, lines: list[str]) -> int:
        """Replay the whole output.

        Args:
            lines: One line per turn, moves separated by spaces.

        Returns:
            The number of turns.

        Raises:
            InvalidOutput: On the first rule that is broken.
        """
        for turn, line in enumerate(lines, start=1):
            self.play_turn(turn, line)
        if self.flying:
            raise InvalidOutput(f"still in flight at the end: {self.flying}")
        late = [d for d, z in self.position.items() if z != self.map.end.name]
        if late:
            raise InvalidOutput(f"drones not delivered: {late}")
        return len(lines)

    def play_turn(self, turn: int, line: str) -> None:
        """Apply every move of one turn, then check the capacities.

        Args:
            turn: Turn number (1-based), for the messages.
            line: The moves of this turn.

        Raises:
            InvalidOutput: If a move or a capacity is invalid.
        """
        must_land = set(self.flying)
        links: dict[frozenset[str], int] = {}
        moved: set[int] = set()

        for token in line.split():
            drone, zones = self.read_move(turn, token)
            if drone in moved:
                raise InvalidOutput(f"turn {turn}: D{drone} moves twice")
            moved.add(drone)
            if len(zones) == 2:
                self.take_off(turn, drone, zones[0], zones[1], links)
            elif drone in self.flying:
                self.land(turn, drone, zones[0])
            else:
                self.move(turn, drone, zones[0], links)

        for drone in must_land:
            if drone in self.flying:
                raise InvalidOutput(f"turn {turn}: D{drone} did not land")
        self.check_links(turn, links)
        self.check_zones(turn)

    def read_move(self, turn: int, token: str) -> tuple[int, list[str]]:
        """Split 'D<id>-<zone>' or 'D<id>-<a>-<b>'.

        Args:
            turn: Turn number, for the messages.
            token: One move of the output.

        Returns:
            The drone id and the zone names after it (1 or 2).

        Raises:
            InvalidOutput: If the format or the drone id is wrong.
        """
        parts = token.split("-")
        if len(parts) not in (2, 3) or not parts[0].startswith("D"):
            raise InvalidOutput(f"turn {turn}: bad move '{token}'")
        if not parts[0][1:].isdigit():
            raise InvalidOutput(f"turn {turn}: bad drone id in '{token}'")
        drone = int(parts[0][1:])
        if drone not in self.position:
            raise InvalidOutput(f"turn {turn}: unknown drone D{drone}")
        return drone, parts[1:]

    def take_off(
        self,
        turn: int,
        drone: int,
        src: str,
        dest: str,
        links: dict[frozenset[str], int],
    ) -> None:
        """Start a 2-turn flight toward a restricted zone.

        Args:
            turn: Turn number, for the messages.
            drone: Drone id.
            src: Zone the drone leaves.
            dest: Restricted zone it flies to.
            links: Connections used this turn, updated.

        Raises:
            InvalidOutput: If the drone is not on src, is already in
                flight, or dest is not an adjacent restricted zone.
        """
        if drone in self.flying:
            raise InvalidOutput(f"turn {turn}: D{drone} already in flight")
        if self.position[drone] != src:
            raise InvalidOutput(
                f"turn {turn}: D{drone} takes off from '{src}' "
                f"but is on '{self.position[drone]}'"
            )
        self.require_connection(turn, drone, src, dest)
        if self.map.nodes[dest].zone_status != "restricted":
            raise InvalidOutput(
                f"turn {turn}: D{drone} flies to '{dest}', not restricted"
            )
        self.flying[drone] = dest
        self.use_link(links, src, dest)

    def land(self, turn: int, drone: int, zone: str) -> None:
        """End a flight on the restricted zone announced at take-off.

        Args:
            turn: Turn number, for the messages.
            drone: Drone id.
            zone: Zone written in the output.

        Raises:
            InvalidOutput: If zone is not the one announced.
        """
        if zone != self.flying[drone]:
            raise InvalidOutput(
                f"turn {turn}: D{drone} lands on '{zone}' "
                f"instead of '{self.flying[drone]}'"
            )
        del self.flying[drone]
        self.position[drone] = zone

    def move(
        self,
        turn: int,
        drone: int,
        dest: str,
        links: dict[frozenset[str], int],
    ) -> None:
        """Move a drone by one zone in one turn.

        Args:
            turn: Turn number, for the messages.
            drone: Drone id.
            dest: Zone it moves to.
            links: Connections used this turn, updated.

        Raises:
            InvalidOutput: If the drone is delivered, dest is not
                adjacent, blocked, or restricted (needs a take-off).
        """
        src = self.position[drone]
        if src == self.map.end.name:
            raise InvalidOutput(f"turn {turn}: D{drone} moves after delivery")
        self.require_connection(turn, drone, src, dest)
        status = self.map.nodes[dest].zone_status
        if status == "blocked":
            raise InvalidOutput(
                f"turn {turn}: D{drone} enters blocked '{dest}'"
            )
        if status == "restricted":
            raise InvalidOutput(
                f"turn {turn}: D{drone} reaches restricted '{dest}' in 1 turn"
            )
        self.use_link(links, src, dest)
        self.position[drone] = dest

    def require_connection(
        self, turn: int, drone: int, src: str, dest: str
    ) -> None:
        """Check that a connection links src and dest.

        Args:
            turn: Turn number, for the messages.
            drone: Drone id, for the messages.
            src: Zone the drone leaves.
            dest: Zone it goes to.

        Raises:
            InvalidOutput: If there is no such connection.
        """
        if dest not in self.map.connections[src]:
            raise InvalidOutput(
                f"turn {turn}: D{drone} '{src}' -> '{dest}' not connected"
            )

    @staticmethod
    def use_link(
        links: dict[frozenset[str], int], src: str, dest: str
    ) -> None:
        """Count one more drone on a connection this turn.

        Args:
            links: Connections used this turn, updated.
            src: One end of the connection.
            dest: The other end.
        """
        key = frozenset({src, dest})
        links[key] = links.get(key, 0) + 1

    def check_links(self, turn: int, links: dict[frozenset[str], int]) -> None:
        """Compare the use of each connection with its capacity.

        Args:
            turn: Turn number, for the messages.
            links: Connections used this turn.

        Raises:
            InvalidOutput: If a connection is used by too many drones.
        """
        for key, used in links.items():
            a, b = sorted(key)
            capacity = self.map.connections[a][b]
            if used > capacity:
                raise InvalidOutput(
                    f"turn {turn}: {used} drones on '{a}-{b}' "
                    f"(capacity {capacity})"
                )

    def check_zones(self, turn: int) -> None:
        """Compare the occupation of each zone with max_drones.

        Drones in flight are on a connection, not in a zone.

        Args:
            turn: Turn number, for the messages.

        Raises:
            InvalidOutput: If a zone holds too many drones.
        """
        count: dict[str, int] = {}
        for drone, zone in self.position.items():
            if drone not in self.flying:
                count[zone] = count.get(zone, 0) + 1
        for zone, nb in count.items():
            limit = self.map.nodes[zone].max_drones
            if limit is not None and nb > limit:
                raise InvalidOutput(
                    f"turn {turn}: {nb} drones in '{zone}' (max {limit})"
                )
