"""Simulation engine: moves the drones turn by turn."""

from errors import SimulationError
from parser import Map
from zone import Zone
from drone import Drone


class ZoneState:
    """Free slots of a zone during the simulation."""

    def __init__(self, curr_zone: Zone) -> None:
        """Start with the zone's full capacity.

        Args:
            curr_zone: The zone to track (None capacity = unlimited).
        """
        self.capacity = curr_zone.max_drones

    def free_spot(self) -> bool:
        """Whether a drone can enter the zone.

        Returns:
            True if the zone is unlimited or has a free slot.
        """
        return True if self.capacity is None or self.capacity > 0 else False

    def add_slot(self) -> None:
        """Free one slot (a drone left the zone)."""
        if self.capacity is not None:
            self.capacity += 1

    def del_slot(self) -> None:
        """Take one slot (a drone entered the zone)."""
        if self.capacity is not None:
            self.capacity -= 1


class LinkZone:
    """Free slots of a connection during the simulation."""

    def __init__(self, link_capacity: int) -> None:
        """Start with the connection's full capacity.

        Args:
            link_capacity: max_link_capacity of the connection.
        """
        self.capacity = link_capacity

    def free_spot(self) -> bool:
        """Whether a drone can use the connection.

        Returns:
            True if at least one slot is free.
        """
        return self.capacity > 0

    def add_slot(self) -> None:
        """Free one slot (a drone left the connection)."""
        self.capacity += 1

    def del_slot(self) -> None:
        """Take one slot (a drone uses the connection)."""
        self.capacity -= 1


class Engine:
    """Run the turn-by-turn simulation and keep its output.

    The Engine applies the departure turns planned by Clock and checks
    every capacity while moving the drones. `backup` holds one list of
    moves per turn.
    """

    def __init__(
        self,
        paths: list[list[str]],
        route: dict[int, int],
        map_info: Map,
        depart: dict[int, int],
    ) -> None:
        """Build the drones and the zone and connection states.

        Args:
            paths: The paths, each from start to end.
            route: Index in paths of the path of each drone, by drone id.
            map_info: The parsed map.
            depart: First turn each drone may leave start, by drone id.
        """
        self.paths = paths
        self.route = route
        self.map_info = map_info
        self.depart = depart
        self.drone_list: list[Drone] = self.gen_drones()
        self.zone_state: dict[str, ZoneState] = self.gen_zone_state()
        self.links: dict[frozenset[str], LinkZone] = self.gen_links()
        self.backup: list[list[str]] = []

    def gen_drones(self) -> list[Drone]:
        """Create the drones, each on the path chosen by Clock.

        Each path is turned into Zone objects once; drones on the same
        path share that list.

        Returns:
            The drones D1 to Dn.
        """
        drone_list: list[Drone] = []
        zone_paths: list[list[Zone]] = []

        for path in self.paths:
            zone_paths.append(self.gen_path(path))
        for i in range(1, self.map_info.map_drone_lmt + 1):
            drone_path = zone_paths[self.route[i]]
            drone_list.append(Drone(i, drone_path, self.depart[i]))
        return drone_list

    def gen_path(self, path: list[str]) -> list[Zone]:
        """Turn a path of zone names into Zone objects.

        Args:
            path: Zone names from start to end.

        Returns:
            Zones from start to end.
        """
        path_list: list[Zone] = []

        for el in path:
            path_list.append(self.map_info.nodes[el])
        return path_list

    def gen_links(self) -> dict[frozenset[str], LinkZone]:
        """One LinkZone per connection, shared by both directions.

        Returns:
            LinkZone by connection (frozenset of its two zones).
        """
        links: dict[frozenset[str], LinkZone] = {}

        for node, nbors in self.map_info.connections.items():
            for nbor, link_capacity in nbors.items():
                key = frozenset({node, nbor})
                if key not in links:
                    links[key] = LinkZone(link_capacity)
        return links

    def gen_zone_state(self) -> dict[str, ZoneState]:
        """One ZoneState per zone.

        Returns:
            ZoneState by zone name.
        """
        state: dict[str, ZoneState] = {}

        for key, el in self.map_info.nodes.items():
            state[key] = ZoneState(el)
        return state

    def not_all_arrived(self) -> bool:
        """Whether the simulation must go on.

        Returns:
            True while at least one drone is not on the end zone.
        """

        for el in self.drone_list:
            if not el.reach_the_end():
                return True
        return False

    def engine_v12_biturbo(self) -> None:
        """Simulate until every drone is delivered.

        Each turn, drones are handled in key_tuple order: a drone in
        flight lands; another one moves, or takes off toward a restricted
        zone, if the zone and the connection have room. A connection used
        by a normal move is freed at the end of the turn; a restricted one
        stays taken until landing. Each turn's moves go to backup.

        Raises:
            SimulationError: If a drone must land on a full zone, or if no
                drone can move during a turn (deadlock).
        """

        while self.not_all_arrived():
            turn = len(self.backup) + 1
            moves: list[str] = []
            links_used: list[frozenset[str]] = []
            drones_sorted = sorted(self.drone_list, key=Drone.key_tuple)

            for drone in drones_sorted:
                if drone.reach_the_end():
                    continue
                if drone.index == 0 and turn < drone.start_turn:
                    continue
                if drone.flyin:
                    next_zone = drone.drone_path[drone.index + 1].name
                    if not self.zone_state[next_zone].free_spot():
                        raise SimulationError(
                            f"turn {turn}: D{drone.drone_id} cannot land on "
                            f"'{next_zone}' (zone full)"
                        )
                    self.zone_state[next_zone].del_slot()
                    drone.switch_mode()
                    link_to_free = frozenset(
                        {
                            drone.return_position(),
                            next_zone,
                        }
                    )
                    self.links[link_to_free].add_slot()
                    drone.update_position()
                    moves.append(
                        f"D{drone.drone_id}-{drone.return_position()}"
                    )
                else:
                    curr_zone = drone.return_position()
                    next_zone = drone.drone_path[drone.index + 1].name
                    link = self.links[frozenset({curr_zone, next_zone})]
                    if (
                        drone.drone_path[drone.index + 1].zone_status
                        == "restricted"
                    ):
                        if link.free_spot():
                            drone.switch_mode()
                            self.zone_state[curr_zone].add_slot()
                            link.del_slot()
                            moves.append(
                                f"D{drone.drone_id}-{curr_zone}-{next_zone}"
                            )
                    elif (
                        link.free_spot()
                        and self.zone_state[next_zone].free_spot()
                    ):
                        self.zone_state[curr_zone].add_slot()
                        self.zone_state[next_zone].del_slot()
                        link.del_slot()
                        drone.update_position()
                        links_used.append(frozenset({curr_zone, next_zone}))
                        moves.append(
                            f"D{drone.drone_id}-{drone.return_position()}"
                        )
            for el in links_used:
                self.links[el].add_slot()

            if not moves:
                raise SimulationError(f"turn {turn}: no drone can move")

            self.backup.append(moves)

    def print_backup(self) -> None:
        """Print one line per turn, moves separated by spaces."""
        for el in self.backup:
            line = " ".join(el)
            print(line)
