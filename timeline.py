"""Timeline: drone positions at each turn, for the renderer."""

from errors import SimulationError


class Timeline:
    """Positions of every drone at every turn.

    A position is (src, dest): src == dest when the drone is in a zone,
    different while it flies toward a restricted zone. sequence[0] is
    the starting state.
    """

    def __init__(
        self,
        backup: list[list[str]],
        start: str,
        end: str,
        nb_drones: int,
    ) -> None:
        """Rebuild every turn's positions from the output.

        Args:
            backup: Engine output, one list of moves per turn.
            start: Start zone name.
            end: End zone name.
            nb_drones: Number of drones.
        """
        self.backup: list[list[str]] = backup  # result de la simulation final
        self.start: str = start
        self.end: str = end
        self.nb_d: int = nb_drones
        self.sequence: list[dict[int, tuple[str, str]]] = []
        self.add_start_sequence()
        self.add_sequences()  # call les 2 methodes a la creation de class

    def laps(self) -> int:
        """Number of turns of the simulation.

        Returns:
            The number of turns.
        """
        return len(self.backup)

    def add_start_sequence(self) -> None:
        """Add turn 0: every drone on start."""
        d_pos: dict[int, tuple[str, str]] = {}

        for d in range(1, self.nb_d + 1):
            d_pos[d] = (self.start, self.start)
        self.sequence.append(d_pos)

    def add_sequences(self) -> None:
        """Add one state per turn; drones that did not move keep their place.

        Raises:
            SimulationError: If a move is not 'D<id>-<zone>' or
                'D<id>-<a>-<b>'.
        """

        d_pos: dict[int, tuple[str, str]]

        for line in self.backup:
            # seq est une liste mais [-1] est un dic
            d_pos = self.sequence[-1].copy()
            for el in line:
                tmp: list[str] = el.split("-")
                drone: str = tmp[0]
                d_id: int = int(drone[1::])
                if len(tmp) == 2:
                    zone: str = tmp[1]
                    d_pos[d_id] = (zone, zone)
                elif len(tmp) == 3:
                    src: str = tmp[1]
                    dest: str = tmp[2]
                    d_pos[d_id] = (src, dest)
                else:
                    raise SimulationError(f"invalid move '{el}' in the output")
            self.sequence.append(d_pos)
