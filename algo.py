"""Pathfinding: hand-written Dijkstra from start to end."""

from errors import NoPathError
from parser import Map
from zone import ZONE_INFO


class PathFinder:
    """Find the cheapest path from start to end."""

    def __init__(self, data_parsed: Map):
        """Keep the map to search.

        Args:
            data_parsed: The parsed map.
        """
        self.graph = data_parsed

    def dijkstra_not_djikarta(self) -> list[str]:
        """Run Dijkstra from start to end.

        The cost of a move is the cost of the destination zone multiplied
        by the number of zones. A priority zone costs one unit less, so it
        wins ties without ever making a path longer in turns. Blocked zones
        are skipped.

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
                if not status.access:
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


"""
    dijka, il faut un visited, et on marque le visited
    seulement une fois qu on a quitter le curr node et qu on a a safe
    les short path donc il faut garder track, de ou on est, ou on va
    et le cout pour les mouvements
    ensuite additioner ce coute pour chaque node, et une fois fait on bouge to
    the next node et on marque l ancien node comme visited. Ensuite, il suffira
    de backtrack la listes des nodes qu on a save, cette liste ne sera
    constituer que des nodes aux coups les plus bas.

    Il faut aussi utiliser heapq (check si obligatoire ou si je peux
    contourner)

"""
