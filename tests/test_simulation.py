"""Simulation tests: scores, validity of every output, and the checker."""

from pathlib import Path

import pytest

from algo import PathFinder
from booking import Clock
from checker import InvalidOutput, OutputChecker
from engine import Engine
from errors import NoPathError
from parser import Map, PrinceOfParser

ROOT = Path(__file__).parent.parent
TEST_MAPS = Path(__file__).parent / "maps"

# Turns reached by the current version (several paths + reservation table).
PROVIDED_MAPS: list[tuple[str, int]] = [
    ("easy/01_linear_path.txt", 4),
    ("easy/02_simple_fork.txt", 4),
    ("easy/03_basic_capacity.txt", 4),
    ("medium/01_dead_end_trap.txt", 8),
    ("medium/02_circular_loop.txt", 10),
    ("medium/03_priority_puzzle.txt", 6),
    ("hard/01_maze_nightmare.txt", 13),
    ("hard/02_capacity_hell.txt", 16),
    ("hard/03_ultimate_challenge.txt", 26),
    ("challenger/01_the_impossible_dream.txt", 43),
]

# Targets of the subject (VII.7).
SUBJECT_TARGETS: dict[str, int] = {
    "easy/01_linear_path.txt": 6,
    "easy/02_simple_fork.txt": 8,
    "easy/03_basic_capacity.txt": 6,
    "medium/01_dead_end_trap.txt": 12,
    "medium/02_circular_loop.txt": 15,
    "medium/03_priority_puzzle.txt": 12,
    "hard/01_maze_nightmare.txt": 30,
    "hard/02_capacity_hell.txt": 35,
    "hard/03_ultimate_challenge.txt": 45,
    "challenger/01_the_impossible_dream.txt": 45,
}

VALID_EDGE_MAPS: list[str] = sorted(
    p.name for p in (TEST_MAPS / "valid").glob("*.txt")
)
NO_PATH_MAPS: list[str] = sorted(
    p.name for p in (TEST_MAPS / "no_path").glob("*.txt")
)


def load(path: Path) -> Map:
    """Parse a map file.

    Args:
        path: Map file to parse.

    Returns:
        The parsed map.
    """
    return PrinceOfParser(path.read_text(encoding="utf-8")).split_not_spit()


def simulate(map_info: Map) -> tuple[list[str], list[list[str]]]:
    """Run the same chain as fly_in.py, without the window.

    Args:
        map_info: The parsed map.

    Returns:
        The output lines of the Engine, and the moves planned by Clock.
    """
    return simulate_on(PathFinder(map_info).all_paths(), map_info)


def simulate_on(
    paths: list[list[str]], map_info: Map
) -> tuple[list[str], list[list[str]]]:
    """Plan and simulate on given paths.

    Args:
        paths: The paths the drones may use.
        map_info: The parsed map.

    Returns:
        The output lines of the Engine, and the moves planned by Clock.
    """
    clock = Clock(paths, map_info)
    clock.from_time_to_space()
    engine = Engine(paths, clock.route, map_info, clock.start_turn)
    engine.engine_v12_biturbo()
    return [" ".join(turn) for turn in engine.backup], clock.result


@pytest.mark.parametrize(("name", "turns"), PROVIDED_MAPS)
def test_provided_map(name: str, turns: int) -> None:
    """A provided map gives a valid output with the expected score."""
    map_info = load(ROOT / "maps" / name)
    lines, _ = simulate(map_info)
    assert OutputChecker(map_info).check(lines) == turns
    assert turns <= SUBJECT_TARGETS[name]


ALL_RUNNABLE_MAPS: list[Path] = [
    ROOT / "maps" / name for name, _ in PROVIDED_MAPS
] + [TEST_MAPS / "valid" / name for name in VALID_EDGE_MAPS]


@pytest.mark.parametrize(
    "path", ALL_RUNNABLE_MAPS, ids=[p.name for p in ALL_RUNNABLE_MAPS]
)
def test_engine_matches_clock(path: Path) -> None:
    """The Engine executes exactly the plan computed by Clock.

    The Engine checks the capacities again while it moves the drones, so
    a capacity bug in Clock alone would still give a valid output; it
    shows up here as a difference between the plan and the execution.
    """
    lines, planned = simulate(load(path))
    assert lines == [" ".join(turn) for turn in planned]


def test_link_capacity_is_the_bottleneck() -> None:
    """A capacity-1 link lets one drone through per turn (2 + 3 - 1)."""
    map_info = load(TEST_MAPS / "valid" / "link_capacity_bottleneck.txt")
    lines, _ = simulate(map_info)
    assert OutputChecker(map_info).check(lines) == 4


@pytest.mark.parametrize("name", VALID_EDGE_MAPS)
def test_valid_edge_map(name: str) -> None:
    """A valid edge-case map gives a valid output."""
    map_info = load(TEST_MAPS / "valid" / name)
    lines, _ = simulate(map_info)
    OutputChecker(map_info).check(lines)


@pytest.mark.parametrize("name", NO_PATH_MAPS)
def test_no_path(name: str) -> None:
    """A map where end cannot be reached raises NoPathError."""
    map_info = load(TEST_MAPS / "no_path" / name)
    with pytest.raises(NoPathError):
        PathFinder(map_info).all_paths()


def test_connection_printed_in_travel_direction() -> None:
    """A flight is printed '<from>-<to>', even if declared 'r-a'."""
    map_info = load(TEST_MAPS / "valid" / "restricted_connection_reversed.txt")
    lines, _ = simulate(map_info)
    assert lines[0] == "D1-a-r"


def test_blocked_zone_avoided() -> None:
    """The path goes around a blocked zone, even if it is shorter."""
    map_info = load(TEST_MAPS / "valid" / "blocked_zone_avoided.txt")
    path = PathFinder(map_info).dijkstra_not_djikarta()
    assert path == ["a", "c", "d", "b"]


# ---------------------------------------------------------------------------
# The checker itself: it must reject broken outputs, otherwise a passing test
# above would prove nothing.

LINE_MAP = (
    "nb_drones: 2\nstart_hub: a 0 0\nend_hub: b 2 0\n"
    "hub: c 1 0\nhub: x 1 1 [zone=blocked]\n"
    "connection: a-c\nconnection: c-b\nconnection: a-x\nconnection: x-b\n"
)
RESTRICTED_MAP = (
    "nb_drones: 1\nstart_hub: a 0 0\nend_hub: b 2 0\n"
    "hub: r 1 0 [zone=restricted]\nconnection: a-r\nconnection: r-b\n"
)
ZONE_CAP_MAP = (
    "nb_drones: 2\nstart_hub: a 0 0\nend_hub: b 2 0\nhub: c 1 0\n"
    "connection: a-c [max_link_capacity=2]\n"
    "connection: c-b [max_link_capacity=2]\n"
)
WIDE_LINK_MAP = (
    "nb_drones: 2\nstart_hub: a 0 0\nend_hub: b 1 0\nconnection: a-b\n"
)


@pytest.mark.parametrize(
    ("text", "lines"),
    [
        (LINE_MAP, ["D1-c", "D1-b D2-c", "D2-b"]),
        (RESTRICTED_MAP, ["D1-a-r", "D1-r", "D1-b"]),
        (WIDE_LINK_MAP, ["D1-b", "D2-b"]),
    ],
)
def test_checker_accepts_valid_output(text: str, lines: list[str]) -> None:
    """A hand-written valid output is accepted."""
    map_info = PrinceOfParser(text).split_not_spit()
    assert OutputChecker(map_info).check(lines) == len(lines)


@pytest.mark.parametrize(
    ("text", "lines", "error"),
    [
        (ZONE_CAP_MAP, ["D1-c D2-c", "D1-b D2-b"], "2 drones in 'c'"),
        (WIDE_LINK_MAP, ["D1-b D2-b"], "2 drones on 'a-b'"),
        (LINE_MAP, ["D1-b"], "not connected"),
        (LINE_MAP, ["D1-x"], "enters blocked 'x'"),
        (RESTRICTED_MAP, ["D1-r", "D1-b"], "in 1 turn"),
        (RESTRICTED_MAP, ["D1-a-r", "", "D1-r"], "did not land"),
        (RESTRICTED_MAP, ["D1-a-r", "D1-b"], "lands on 'b'"),
        (LINE_MAP, ["D1-c D1-b"], "moves twice"),
        (LINE_MAP, ["D1-c", "D1-b D2-c"], "not delivered"),
        (LINE_MAP, ["D1-c", "D1-b", "D1-c"], "after delivery"),
        (LINE_MAP, ["D3-c"], "unknown drone D3"),
        (LINE_MAP, ["1-c"], "bad move"),
    ],
)
def test_checker_rejects_broken_output(
    text: str, lines: list[str], error: str
) -> None:
    """A broken output is rejected with a message naming the rule."""
    map_info = PrinceOfParser(text).split_not_spit()
    with pytest.raises(InvalidOutput, match=error):
        OutputChecker(map_info).check(lines)


# ---------------------------------------------------------------------------
# Several paths (PathFinder.all_paths + Clock choosing the earliest arrival).

@pytest.mark.parametrize(
    ("name", "paths"),
    [
        (
            "easy/02_simple_fork.txt",
            [
                ["start", "junction", "path_a", "goal"],
                ["start", "junction", "path_b", "goal"],
            ],
        ),
        (
            "medium/03_priority_puzzle.txt",
            [
                ["start", "fast_junction", "fast_path", "merge_point", "goal"],
                ["start", "slow_path1", "slow_path2", "merge_point", "goal"],
            ],
        ),
        # bottleneck holds 2 drones: the same path is found twice, kept once
        (
            "easy/03_basic_capacity.txt",
            [["start", "bottleneck", "wide_area", "goal"]],
        ),
    ],
)
def test_all_paths(name: str, paths: list[list[str]]) -> None:
    """The paths found once the capacity of the previous ones is used."""
    assert PathFinder(load(ROOT / "maps" / name)).all_paths() == paths


@pytest.mark.parametrize(
    "path", ALL_RUNNABLE_MAPS, ids=[p.name for p in ALL_RUNNABLE_MAPS]
)
def test_first_path_is_dijkstra(path: Path) -> None:
    """The first path of all_paths is the single Dijkstra path."""
    map_info = load(path)
    single = PathFinder(map_info).dijkstra_not_djikarta()
    assert PathFinder(map_info).all_paths()[0] == single


@pytest.mark.parametrize(
    "path", ALL_RUNNABLE_MAPS, ids=[p.name for p in ALL_RUNNABLE_MAPS]
)
def test_never_slower_than_one_path(path: Path) -> None:
    """Several paths never take more turns than the best path alone."""
    map_info = load(path)
    several, _ = simulate(map_info)
    single, _ = simulate_on(
        [PathFinder(map_info).dijkstra_not_djikarta()], map_info
    )
    assert len(several) <= len(single)


def test_drones_split_over_parallel_paths() -> None:
    """10 drones, 2 disjoint paths of 4 turns: 5 per path, 4 + 5 - 1."""
    map_info = load(TEST_MAPS / "valid" / "two_parallel_paths.txt")
    paths = PathFinder(map_info).all_paths()
    clock = Clock(paths, map_info)
    clock.from_time_to_space()
    assert len(paths) == 2
    assert sorted(clock.route.values()).count(0) == 5
    lines, _ = simulate(map_info)
    assert OutputChecker(map_info).check(lines) == 8


def test_no_more_paths_than_drones() -> None:
    """With 1 drone, a second path would be useless: only one is kept."""
    text = (
        "nb_drones: 1\nstart_hub: s 0 0\nend_hub: e 2 0\n"
        "hub: a 1 1\nhub: b 1 -1\n"
        "connection: s-a\nconnection: a-e\nconnection: s-b\nconnection: b-e\n"
    )
    map_info = PrinceOfParser(text).split_not_spit()
    assert len(PathFinder(map_info).all_paths()) == 1
