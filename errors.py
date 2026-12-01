"""Exceptions used to report errors to the user."""


class FlyInError(Exception):
    """Base class of every error reported to the user."""


class ParseError(FlyInError):
    """Invalid map file, with the line number if known."""

    def __init__(self, line: int | None, cause: str) -> None:
        """Build the message 'line <n>: <cause>'.

        Args:
            line: Line number in the map file, None for a global error.
            cause: Human-readable reason.
        """
        self.line = line
        self.cause = cause
        where = f"line {line}: " if line is not None else ""
        super().__init__(f"{where}{cause}")


class NoPathError(FlyInError):
    """No usable path between start and end."""


class SimulationError(FlyInError):
    """Safety net: should never happen if Clock and Engine agree."""
