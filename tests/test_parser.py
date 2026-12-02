"""Parser tests: every invalid map stops with its line and its cause."""

from pathlib import Path

import pytest

from errors import ParseError
from parser import PrinceOfParser

MAPS = Path(__file__).parent / "maps"

INVALID_MAPS: list[tuple[str, int | None, str]] = [
    ("connection_to_itself.txt", 4, "zone 'a' linked to itself"),
    ("connection_unknown_zone.txt", 4, "unknown zone 'z'"),
    ("connection_with_spaces.txt", 5, "expected 'connection: <a>-<b>'"),
    ("dash_in_zone_name.txt", 4, "zone name 'c-d' has a dash"),
    ("duplicate_connection_reversed.txt", 5, "duplicate connection 'b-a'"),
    ("empty_file.txt", None, "missing 'nb_drones'"),
    ("float_coordinates.txt", 3, "coordinates must be integers"),
    ("invalid_zone_type.txt", 4, "invalid zone type 'lava'"),
    ("link_capacity_negative.txt", 4, "max_link_capacity must be positive"),
    ("max_drones_not_integer.txt", 4, "max_drones must be a positive integer"),
    ("max_drones_zero.txt", 4, "max_drones must be positive"),
    ("max_drones_invalid_on_start.txt", 2,
     "max_drones must be a positive integer"),
    ("metadata_given_twice.txt", 4, "given twice"),
    ("metadata_without_equal.txt", 4, "invalid metadata 'restricted'"),
    ("missing_end_hub.txt", None, "missing 'end_hub'"),
    ("missing_start_hub.txt", None, "missing 'start_hub'"),
    ("nb_drones_not_first.txt", 1, "first line must be 'nb_drones: <nb>'"),
    ("nb_drones_twice.txt", 2, "nb_drones defined twice"),
    ("nb_drones_zero.txt", 1, "nb_drones must be positive"),
    ("text_after_bracket.txt", 4, "text after ']'"),
    ("two_start_hubs.txt", 3, "start_hub defined twice"),
    ("unclosed_bracket.txt", 4, "invalid brackets"),
    ("unknown_line_type.txt", 4, "unknown line type"),
    ("unknown_metadata.txt", 4, "unknown metadata 'foo'"),
    ("wrong_number_of_fields.txt", 3, "expected 'end_hub: <name> <x> <y>'"),
    ("zone_defined_twice.txt", 4, "zone 'a' already defined"),
]


def parse(path: Path) -> None:
    """Parse a map file, discarding the result.

    Args:
        path: Map file to parse.
    """
    PrinceOfParser(path.read_text(encoding="utf-8")).split_not_spit()


@pytest.mark.parametrize(("name", "line", "cause"), INVALID_MAPS)
def test_invalid_map(name: str, line: int | None, cause: str) -> None:
    """An invalid map raises ParseError with the right line and cause."""
    with pytest.raises(ParseError) as error:
        parse(MAPS / "errors" / name)
    assert error.value.line == line
    assert cause in error.value.cause


def test_every_error_map_is_tested() -> None:
    """No map of tests/maps/errors is forgotten in INVALID_MAPS."""
    on_disk = {p.name for p in (MAPS / "errors").glob("*.txt")}
    assert on_disk == {name for name, _, _ in INVALID_MAPS}


def test_max_drones_ignored_on_start_and_end() -> None:
    """max_drones on start/end is ignored: both stay unlimited."""
    text = (MAPS / "valid" / "max_drones_on_start_and_end.txt").read_text()
    map_info = PrinceOfParser(text).split_not_spit()
    assert map_info.start.max_drones is None
    assert map_info.end.max_drones is None


def test_connection_is_bidirectional() -> None:
    """A connection is stored in both directions with its capacity."""
    text = (
        "nb_drones: 1\nstart_hub: a 0 0\nend_hub: b 1 0\n"
        "connection: a-b [max_link_capacity=3]\n"
    )
    map_info = PrinceOfParser(text).split_not_spit()
    assert map_info.connections["a"]["b"] == 3
    assert map_info.connections["b"]["a"] == 3
