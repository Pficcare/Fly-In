"""Pathfinding: hand-written Dijkstra, repeated to find several paths."""

from errors import NoPathError
from parser import Map
from zone import ZONE_INFO


class PathFinder:
    """Find the paths the drones will use, from start to end.

    Each path found consumes one place in every zone and connection it
    uses; the next search only goes where some capacity is left.
    """

    def __init__(self, data_parsed: Map):
        """Keep the map to search and its remaining capacities.

        Args:
            data_parsed: The parsed map.
        """
        self.graph = data_parsed
        self.zone_left: dict[str, int] = self.gen_zone_left()
        self.link_left: dict[frozenset[str], int] = self.gen_link_left()

    def all_paths(self) -> list[list[str]]:
        """Find the paths to share between the drones.

        Dijkstra runs again after each path, on the capacity left. A path
        found twice is kept once: Clock already sends several drones on
        the same path when its capacities allow it. There are never more
        paths than drones.

        Returns:
            The paths, best first, each from start to end.

        Raises:
            NoPathError: If end cannot be reached at all.
        """
        start = self.graph.start
        if not ZONE_INFO[start.zone_status].access:
            raise NoPathError(f"start zone '{start.name}' is blocked")
        paths: list[list[str]] = [self.dijkstra_not_djikarta()]

        for _ in range(self.graph.map_drone_lmt - 1):
            self.use_capacity(paths[-1])
            try:
                new_path = self.dijkstra_not_djikarta()
            except NoPathError:
                break
            if new_path not in paths:
                paths.append(new_path)
        return paths

    def gen_zone_left(self) -> dict[str, int]:
        """Initial places of every zone with a limit.

        Start and end (max_drones None) are left out: they are unlimited.

        Returns:
            Remaining places by zone name.
        """
        zone_left: dict[str, int] = {}

        for name, zone in self.graph.nodes.items():
            if zone.max_drones is not None:
                zone_left[name] = zone.max_drones
        return zone_left

    def gen_link_left(self) -> dict[frozenset[str], int]:
        """Initial places of every connection.

        Returns:
            Remaining places by connection (frozenset of its two zones).
        """
        link_left: dict[frozenset[str], int] = {}

        for node, nbors in self.graph.connections.items():
            for nbor, capacity in nbors.items():
                link_left[frozenset({node, nbor})] = capacity
        return link_left

    def room_left(self, curr: str, next_node: str) -> bool:
        """Whether a new path may still go from curr to next_node.

        Args:
            curr: Zone the path is in.
            next_node: Neighbour it would go to.

        Returns:
            False if the connection or the zone has no place left.
        """
        if self.link_left[frozenset({curr, next_node})] == 0:
            return False
        if next_node not in self.zone_left:  # start or end: unlimited
            return True
        return self.zone_left[next_node] > 0

    def use_capacity(self, path: list[str]) -> None:
        """Take one place in every zone and connection of a path.

        Args:
            path: Zone names from start to end.
        """
        for zone in path[1:-1]:  # start and end are unlimited
            self.zone_left[zone] -= 1
        for i in range(len(path) - 1):
            self.link_left[frozenset({path[i], path[i + 1]})] -= 1

    def dijkstra_not_djikarta(self) -> list[str]:
        """Run Dijkstra from start to end.

        The cost of a move is the cost of the destination zone multiplied
        by the number of zones. A priority zone costs one unit less, so it
        wins ties without ever making a path longer in turns. Blocked zones,
        and zones or connections with no capacity left, are skipped.

        Returns:
            Zone names from start to end.

        Raises:
            NoPathError: If end cannot be reached.
        """

        visited: set[str] = set()
        previous: dict[str, str] = {}
        start: str = self.graph.start.name
        end: str = self.graph.end.name
        k = len(self.graph.nodes)

        distance: dict[str, float] = self.infinity(start)
        curr: str | None = None

        while True:
            curr = None
            for node in distance:
                if node in visited:
                    continue
                if curr is None:
                    curr = node
                elif distance[node] < distance[curr]:
                    curr = node
            if curr == end:
                break
            if curr is None:
                break
            visited.add(curr)

            for next_node in self.graph.connections[curr]:
                status = ZONE_INFO[self.graph.nodes[next_node].zone_status]
                cost = (
                    (status.cost * k) - 1
                    if status.priority
                    else status.cost * k
                )
                if not status.access or not self.room_left(curr, next_node):
                    continue
                if distance[curr] + cost < distance[next_node]:
                    distance[next_node] = distance[curr] + cost
                    previous[next_node] = curr

        return self.follow_this_path(previous, start, end)

    @staticmethod
    def follow_this_path(
        previous: dict[str, str], start: str, end: str
    ) -> list[str]:
        """Rebuild the path by walking `previous` back from end.

        Args:
            previous: For each reached zone, the zone it was reached from.
            start: Start zone name.
            end: End zone name.

        Returns:
            Zone names from start to end.

        Raises:
            NoPathError: If end was never reached.
        """
        path: list[str] = []

        if end not in previous:
            raise NoPathError(f"no path from '{start}' to '{end}'")

        last_node = previous[end]
        path.append(end)

        while True:
            path.append(last_node)
            if last_node == start:
                break
            last_node = previous[last_node]
        path.reverse()
        return path

    def infinity(self, start: str) -> dict[str, float]:
        """Initial distances: 0 for start, infinity elsewhere.

        Args:
            start: Start zone name.

        Returns:
            Distance by zone name.
        """

        dist: dict[str, float] = {}

        for k in self.graph.nodes:
            dist[k] = 0 if k == start else float("inf")
        return dist
