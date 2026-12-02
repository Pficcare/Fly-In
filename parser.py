#!/usr/bin/python3
"""Map file parser: turns the text of a map into a Map."""

from dataclasses import dataclass

from errors import ParseError
from zone import ZONE_INFO, Zone

HUB_KEYS = frozenset(
    ["nb_drones", "start_hub", "end_hub", "hub", "connection"]
)
ZONE_KEYS = frozenset(["zone", "color", "max_drones"])
LINK_KEYS = frozenset(["max_link_capacity"])


@dataclass
class Map:  # Regroupe les donnees pour dijka
    """Validated map data, input of pathfinding and simulation.

    Attributes:
        nodes: Zones by name.
        connections: zone -> neighbour -> link capacity (both directions).
        map_drone_lmt: Number of drones.
        start: The start zone.
        end: The end zone.
    """

    nodes: dict[str, Zone]
    connections: dict[str, dict[str, int]]
    map_drone_lmt: int
    start: Zone
    end: Zone


class PrinceOfParser:
    """Read a map file line by line and validate it."""

    def __init__(self, instruction: str) -> None:
        """Store the raw text and prepare empty containers.

        Args:
            instruction: Full content of the map file.
        """
        self.nodes: dict[str, Zone] = {}
        self.connections: dict[str, dict[str, int]] = {}
        self.instruction = instruction
        self.map_drone_lmt = 0  # 0 = nb_drones pas encore lu
        self.start: Zone | None = None
        self.end: Zone | None = None

    def split_not_spit(self) -> Map:
        """Parse every line and build the Map.

        Returns:
            The validated Map.

        Raises:
            ParseError: On the first invalid line, or if nb_drones,
                start_hub or end_hub is missing.
        """
        for num, line in enumerate(self.instruction.split("\n"), start=1):
            line, _, _ = line.partition("#")

            if not line.strip():  # si que " "
                continue
            hub, sep, datas = line.partition(":")
            hub = hub.strip()

            if not sep or hub not in HUB_KEYS:
                raise ParseError(num, f"unknown line type '{line.strip()}'")
            if hub != "nb_drones" and self.map_drone_lmt == 0:
                raise ParseError(num, "first line must be 'nb_drones: <nb>'")
            if line.count("[") > 1 or line.count("[") != line.count("]"):
                raise ParseError(num, "invalid brackets")
            if "]" in line and not line.rstrip().endswith("]"):
                raise ParseError(num, "text after ']'")

            if hub == "nb_drones":
                if self.map_drone_lmt != 0:
                    raise ParseError(num, "nb_drones defined twice")
                nb = self.to_int(datas, num, "nb_drones")
                self.map_drone_lmt = nb

            elif hub == "start_hub" or hub == "end_hub":
                datas, _, params = datas.partition("[")
                if len(datas.split()) != 3:
                    raise ParseError(num, f"expected '{hub}: <name> <x> <y>'")
                node, sx, sy = datas.split()
                if "-" in node:
                    raise ParseError(num, f"zone name '{node}' has a dash")
                if node in self.nodes:
                    raise ParseError(num, f"zone '{node}' already defined")
                (x, y) = self.convertion(sx, sy, num)
                meta = self.param_or_not_param(params, num, ZONE_KEYS)
                if "max_drones" in meta:  # verifie puis ignore
                    self.to_int(meta["max_drones"], num, "max_drones")
                color1: str | None = meta.get("color")
                zone1: str = meta.get("zone", "normal")
                z = Zone(node, (x, y), zone1, color1, max_drones=None)
                if hub == "start_hub":
                    if self.start is not None:
                        raise ParseError(num, "start_hub defined twice")
                    self.start = z
                else:
                    if self.end is not None:
                        raise ParseError(num, "end_hub defined twice")
                    self.end = z
                self.nodes[node] = z
                self.connections[node] = {}

            elif hub == "hub":
                datas, _, params = datas.partition("[")
                if len(datas.split()) != 3:
                    raise ParseError(num, "expected 'hub: <name> <x> <y>'")
                node, sx, sy = datas.split()
                if "-" in node:
                    raise ParseError(num, f"zone name '{node}' has a dash")
                if node in self.nodes:
                    raise ParseError(num, f"zone '{node}' already defined")
                (x, y) = self.convertion(sx, sy, num)
                meta = self.param_or_not_param(params, num, ZONE_KEYS)
                color2: str | None = meta.get("color")
                max_d = self.to_int(
                    meta.get("max_drones", "1"), num, "max_drones"
                )
                zone: str = meta.get("zone", "normal")
                z = Zone(node, (x, y), zone, color2, max_d)
                self.nodes[node] = z
                self.connections[node] = {}

            elif hub == "connection":
                datas, _, params = datas.partition("[")
                datas = datas.strip()
                if len(datas.split()) != 1 or datas.count("-") != 1:
                    raise ParseError(num, "expected 'connection: <a>-<b>'")
                node, nbor = datas.split("-")
                if node not in self.nodes:
                    raise ParseError(num, f"unknown zone '{node}'")
                if nbor not in self.nodes:
                    raise ParseError(num, f"unknown zone '{nbor}'")
                if node == nbor:
                    raise ParseError(num, f"zone '{node}' linked to itself")
                if nbor in self.connections[node]:
                    raise ParseError(num, f"duplicate connection '{datas}'")
                if not params:
                    nb = 1
                else:
                    meta = self.param_or_not_param(params, num, LINK_KEYS)
                    snb = meta.get("max_link_capacity", "1")
                    nb = self.to_int(snb, num, "max_link_capacity")
                self.connections[node][nbor] = nb
                self.connections[nbor][node] = nb

        if self.map_drone_lmt == 0:
            raise ParseError(None, "empty map: missing 'nb_drones'")
        if self.start is None:
            raise ParseError(None, "missing 'start_hub'")
        if self.end is None:
            raise ParseError(None, "missing 'end_hub'")

        return Map(
            self.nodes,
            self.connections,
            self.map_drone_lmt,
            self.start,
            self.end,
        )

    @staticmethod
    def convertion(x: str, y: str, num: int) -> tuple[int, int]:
        """Convert both coordinates to int.

        Args:
            x: Raw x value.
            y: Raw y value.
            num: Line number, for the error message.

        Returns:
            The (x, y) pair.

        Raises:
            ParseError: If a coordinate is not an integer.
        """
        try:
            a = int(x)
            b = int(y)
        except ValueError:
            raise ParseError(
                num, f"coordinates must be integers, got '{x} {y}'"
            ) from None
        return (a, b)

    @staticmethod
    def to_int(value: str, num: int, what: str) -> int:
        """Convert a value to a strictly positive int.

        Args:
            value: Raw text to convert.
            num: Line number, for the error message.
            what: Name of the field, for the error message.

        Returns:
            The positive integer.

        Raises:
            ParseError: If the value is not an integer or is below 1.
        """
        value = value.strip()
        try:
            nb = int(value)
        except ValueError:
            raise ParseError(
                num, f"{what} must be a positive integer, got '{value}'"
            ) from None
        if nb < 1:
            raise ParseError(num, f"{what} must be positive, got {nb}")
        else:
            return nb

    @staticmethod
    def param_or_not_param(
        datas: str, num: int, allowed: frozenset[str]
    ) -> dict[str, str]:
        """Parse a metadata block into a dict.

        Args:
            datas: Text after '[', e.g. 'zone=restricted color=red]'.
            num: Line number, for the error message.
            allowed: Keys accepted on this kind of line.

        Returns:
            The metadata as {key: value}, empty if there is none.

        Raises:
            ParseError: On a malformed pair, an unknown or repeated key,
                or an invalid zone type.
        """

        param_values: dict[str, str] = {}

        # "zone=restricted color=red]" -> {"zone": "restricted", ...}
        for el in datas.strip().strip("]").split():
            p1, equal, p2 = el.partition("=")
            if not equal or not p1 or not p2 or "=" in p2:
                raise ParseError(num, f"invalid metadata '{el}' (key=value)")
            if p1 not in allowed:
                raise ParseError(num, f"unknown metadata '{p1}'")
            if p1 in param_values:
                raise ParseError(num, f"metadata '{p1}' given twice")
            if p1 == "zone" and p2 not in ZONE_INFO:
                raise ParseError(num, f"invalid zone type '{p2}'")
            param_values[p1] = p2

        return param_values
