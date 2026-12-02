*This project has been created as part of the 42 curriculum by pficcare.*

# Fly-in

## Description

Fly-in routes a fleet of drones from a unique `start` zone to a unique `end` zone
through a graph of connected zones, in the **fewest possible simulation turns**.
Zones have a movement cost (`normal`/`priority` = 1 turn, `restricted` = 2 turns,
`blocked` = impassable) and a capacity (`max_drones`); connections have a capacity
too (`max_link_capacity`). The program parses a map file, computes a route,
simulates the drones turn by turn while respecting every constraint, and prints
one line per turn.

## Instructions

```
make install                          # create venv/ and install the dependencies
make run                              # run on the default map (hard/01_maze_nightmare)
make run CONFIG=maps/<level>/<map>.txt   # run on another map
venv/bin/python fly_in.py <map_file>  # same, without make
make debug                            # run under the pdb debugger
make lint                             # flake8 + mypy with the required flags
make lint-strict                      # flake8 + mypy --strict
make test                             # run the tests (pytest, see "Tests")
make clean                            # remove caches
```

Requirements: Python 3.10+, and a display for the graphical window
(`pygame-ce` is installed by `make install`).

The program first prints the whole simulation in the terminal (one line per
turn), then opens the graphical window that replays it. Closing the window
(or `ESC`) ends the program.

Controls in the window:

| Key | Action |
|---|---|
| `SPACE` | pause / play |
| `→` / `←` | next / previous turn |
| `R` | restart from turn 0 (and play) |
| `V` | change the speed: 500 → 250 → 125 → 2000 → 1000 ms per turn |
| `ESC` | quit |

Auto-play stops on the last turn.

## Algorithm choices and implementation

### Project structure

Each step takes a clear input and returns a clear output, so it can be tested on
its own:

| File | Role |
|---|---|
| `errors.py` | exception hierarchy: `FlyInError` → `ParseError`, `NoPathError`, `SimulationError` |
| `parser.py` | map file → `Map` (zones, connections, number of drones) |
| `zone.py` | `Zone` (frozen dataclass) and `ZONE_INFO` (rules of each zone type) |
| `algo.py` | `PathFinder`: path search (Dijkstra, repeated to find several paths) |
| `drone.py` | `Drone`: carries its own data (id, path, position, in-flight state) |
| `engine.py` | `Engine`: runs the turns; `ZoneState` / `LinkZone`: capacity counters |
| `booking.py` | `Clock`: reservation table, plans the timed itinerary of every drone |
| `timeline.py` | `Timeline`: printed output → position of every drone at every turn |
| `render.py` | `Render`: pygame-ce window that replays the `Timeline` |
| `fly_in.py` | entry point: reads the argument, chains the steps, prints the result, opens the window |
| `maps/` | the provided maps (`easy`, `medium`, `hard`, `challenger`) |
| `assets/` | sprites and backgrounds used by the window |

### Zone model

A `Zone` is a **frozen** dataclass: the parsed graph is never modified, so the
path search can reuse it safely. The rules of each zone type (cost, access,
priority) live in a dictionary `ZONE_INFO` of frozen `ZoneRestriction` objects,
which keeps the rules in one place and readable.

### Path search

`PathFinder` runs a hand-written **Dijkstra** (no graph library) weighted by the
cost of the destination zone (`restricted` = 2), skipping `blocked` zones. On
equal number of turns, it prefers the path with the most `priority` zones (see
below).

### Several paths

The drones are spread over several paths. `PathFinder.all_paths` reruns
Dijkstra on the **capacity left**:

1. Dijkstra finds the best path.
2. That path takes one place in every zone it crosses (not `start` and `end`,
   which are unlimited) and in every connection it uses (`use_capacity`).
3. Dijkstra runs again, skipping the zones and connections with no place left
   (`room_left`).
4. It stops when no path is left (`NoPathError`), or when there are as many
   paths as drones (more would be useless).

A path found twice is kept once: `Clock` already sends several drones on one
path when its capacities allow it. On basic capacity, `bottleneck` holds 2
drones, so Dijkstra finds the same path again: one path only.

Example on simple fork (`junction` holds 2 drones, `path_a` and `path_b` 1,
connection `start-junction` 2):

| Run | Path found | Full after this run |
|---|---|---|
| 1 | `start → junction → path_a → goal` | `path_a` |
| 2 | `start → junction → path_b → goal` | `junction`, `start-junction` |
| 3 | none | stop: 2 paths |

**Which drone takes which path** is decided by `Clock` (see *Scheduling*): each
drone takes the path where it **arrives first**, given the drones already
booked. A longer path is only used once the shorter one is busy enough to make
it faster. On a path of `L_i` turns carrying `n_i` drones, the last one arrives
at about `L_i + n_i - 1`; giving each new drone to the path where it arrives
first keeps the largest of these values as small as possible. On two disjoint
paths of 4 turns with 10 drones: 5 drones each, `4 + 5 - 1 = 8` turns, instead
of `4 + 10 - 1 = 13` on one path.

**Why not a full min-cost max-flow.** It was the first plan (successive
shortest paths with Dijkstra inside). Before writing it, the possible gain was
measured on the 10 provided maps:

- **7 maps out of 10 have a max flow of 1**: every drone must cross the same
  connection or zone of capacity 1 (e.g. `maze_c2-bottleneck`, `start-gate_hell1`).
  There, no router can do better than a single path.
- On those maps the score is bounded below by `L + n - 1` (`L` = turns of the
  shortest path, `n` = number of drones). On the challenger map:
  `19 + 25 - 1 = 43`, whatever the routing.
- **Reverse arcs**, what a full min-cost max-flow adds to the method above (they
  let a later path undo the choice of an earlier one), gain **0 turns** on all
  10 maps.

So the simpler method was kept. Its known limit: on a map where the first path
found blocks two better disjoint paths, it can miss the best split. None of the
provided maps has that shape.

The same measures showed that the biggest loss was **in the simulation, not in
the routing**: on `restricted` zones, the first engine only let one drone
through every 2 turns (challenger: 67 turns instead of 43). That was fixed by
the scheduling (see *Scheduling: reservation table*).

### Priority zones (ambiguity in the subject)

The subject only says that a `priority` zone *"costs 1 turn but should be
prioritized in pathfinding"*. It does not say how strong that preference is.
Interpretation chosen here:

- `priority` is a **tie-break only**: between paths with the same number of
  turns, the one with the most `priority` zones wins.
- A longer path is **never** chosen just to cross `priority` zones: the score is
  the number of turns, so that would only lose turns.

Implementation: the preference is put into the costs instead of adding a
special rule to Dijkstra. With `K` = number of zones of the map:

| Zone type | Turns | Cost in Dijkstra |
|---|---|---|
| `normal` | 1 | `K` |
| `priority` | 1 | `K - 1` |
| `restricted` | 2 | `2K` |

A path enters at most `K - 1` zones, so all the `- 1` bonuses together are
always worth less than one turn (`K`): a longer path can never win. The search
stays generic, and the same costs are used for every path of `all_paths`.

Check: on a variant of `priority_puzzle` where both paths take 4 turns, the
path through the two `priority` zones is chosen; on the 10 provided maps, scores
and paths are unchanged.

### Connection name in flight (ambiguity in the subject)

The subject says that a drone in flight toward a `restricted` zone is printed
`D<id>-<connection>`, where `<connection>` is *"the name of the connection"*,
but it does not define that name and gives no example.

**Interpretation chosen here:** the connection is printed **in the direction of
travel**, `D<id>-<from>-<to>`. With `connection: r-a` in the map and a drone
going from `a` to the restricted zone `r`, the output is `D1-a-r`, not `D1-r-a`.

Why the declared order is not printed:

- **The parser does not keep it.** A connection is bidirectional, so it is
  stored in both directions (`connections["r"]["a"]` and
  `connections["a"]["r"]`), and both entries are identical. The capacity
  counters use a `frozenset` of the two names, which has no order either.
- **The name is rebuilt from the move.** `Clock` and `Engine` write
  `f"{curr_zone}-{next_zone}"`, i.e. where the drone leaves from, then where it
  goes.
- **`Timeline` relies on this order.** It reads `D<id>-<from>-<to>` to know
  where the drone comes from and where it goes, and the window draws it on the
  connection accordingly.

On the 10 provided maps the two readings give the same output: every connection
crossed toward a `restricted` zone (4 on the challenger map, 1 on circular loop)
is declared in the direction of travel.

To print the declared name instead, three things would change: the parser would
keep the declared name of each connection, `Clock` and `Engine` would print it,
and `Timeline` would take the departure zone from the drone's previous position
instead of from the order of the text.

### Simulation engine

- **`Clock` decides where and when, the Engine simulates.** `Clock` (see
  *Scheduling: reservation table*) gives each drone its path (`route`) and its
  departure turn, stored in the drone (`start_turn`); a drone stays in `start`
  until that turn. After that, the Engine runs every turn: drones and counters
  only hold information, the Engine reads them, checks the capacities, then
  updates them.
- **One path per drone**, stored in the drone itself. Each path is turned into
  a list of `Zone` objects once, and the drones on the same path share it.
- **Capacity counters:** `ZoneState` and `LinkZone` count the *remaining* places.
  Each connection has **one** counter whatever the direction (dictionary keyed by
  a `frozenset` of the two zone names), otherwise its capacity would be doubled.
- **Turn order replaces a two-phase evaluation:** each turn, drones are sorted
  (closest to the end first, then in flight, then by id). Drones in front move
  first, so a place they free is usable by the drones behind them **in the same
  turn**, as the subject requires. On a tie, the drone in flight goes first: it
  lands and frees the connection, so a drone waiting in its starting zone can
  take that connection in the same turn. The first engine sorted drones in
  flight first; with landing on a `restricted` zone (see below), a drone in
  flight was then checked before the drone in front had left the zone, and the
  landing failed (challenger, turn 9).
- **Connections are freed at the end of the turn**; zones are freed immediately.
- **Restricted zones:** at take-off the drone frees its zone and takes **only the
  connection**. It must land on the next turn: landing takes the destination
  zone and frees the connection. The zone is taken at landing, not at take-off,
  because the departure turns from `Clock` guarantee it will be free then; this
  is what lets one drone through every turn instead of every 2 turns. If the zone
  is still full at landing, the Engine raises an error, since a drone cannot wait
  on a connection: it is a guard in case `Clock` and the Engine ever disagree.
  While in flight the drone is printed as `D<id>-<zone1>-<zone2>`.
- **Deadlock guard:** every state change writes a move, so a turn with no move
  while drones remain means the simulation is stuck; the Engine stops instead of
  looping forever.
- **History:** each turn is stored as a list of moves; the score is the number of
  turns.

### Scheduling: reservation table

**The problem with the first engine.** A drone flying to a `restricted` zone
spends one turn on the connection and **cannot wait there**: it must land on the
next turn. When it takes off, the Engine does not know if the zone will be free
on the next turn, so it reserves the zone at take-off to be safe. The result is
one drone every 2 turns on a `restricted` zone: `L + 2(n - 1)` turns instead of
`L + n - 1` (challenger: 67 instead of 43).

**The idea:** instead of deciding turn by turn, compute the **full timed
itinerary of every drone before the simulation**. A take-off toward a
`restricted` zone is then only planned if the landing turn is known to be free.

How it works (`booking.py`, class `Clock`):

1. `itinerary(path, start_turn)` builds the list of steps of a drone leaving
   `start` at a given turn on a given path: each step says on which turn it
   uses which zone and which connection. A `restricted` zone gives two steps
   (the turn on the connection, then the landing).
2. Two tables count the reservations: **zone × turn** and **connection × turn**.
3. `valid_step` checks that no step of the itinerary exceeds a capacity.
4. Drones are planned one after the other. For each drone and **each path**,
   `first_free_start` increases the start turn until the itinerary is valid.
   The drone takes the path where it **arrives first** (stored in `route`),
   then `book` stores that itinerary.

Rules used in the tables:

- A zone is counted **at the end of the turn** where a drone arrives.
- A `restricted` zone is only needed **at landing**, not at take-off.
- A connection is counted on the turn the drone takes it. Toward a
  `restricted` zone, that is the take-off turn only: the connection is free
  again on the landing turn, so another drone may take off on it that same
  turn, as in the subject's example (v2.0). Tested with
  `tests/maps/valid/restricted_queue.txt`:

  ```
  D1-a-r
  D1-r D2-a-r
  D1-b D2-r
  D2-b
  ```

Why this choice:

- **No deadlock possible.** A drone only waits in `start`, which has unlimited
  capacity; once in the air, its plan never changes. A drone can never be
  stuck behind another one.
- **A plan is never questioned.** A reservation is only made when the whole
  itinerary is valid, so later drones adapt to earlier ones, never the reverse.
- **The search is short.** On a given path, the only free parameter is the
  start turn, and `Clock` keeps one start turn per path. It does not need to
  restart from 0 for the next drone: every earlier start turn on that path
  already failed because of reservations that are still there.
- **It reaches the lower bound.** `Clock` reaches `L + n - 1` on the provided
  maps where one path is optimal, e.g. challenger 43 turns (67 with the first
  engine) and circular loop 10 (15 before). See *Results*.

### Results

Measured with `python3 fly_in.py <map>` on the 10 provided maps. Every output
was also replayed by an independent checker, `tests/checker.py` (zone and
connection capacities, moves along the path, landing on the turn after a
take-off, all drones delivered): all 10 are valid. It runs with `make test`,
see *Tests*.

| Map | Drones | First engine | + reservation table | + several paths (current) | Optimum (subject v2.0) |
|---|---|---|---|---|---|
| easy/01_linear_path | 2 | 4 | 4 | 4 | 4 |
| easy/02_simple_fork | 4 | 6 | 6 | **4** | 4 |
| easy/03_basic_capacity | 4 | 4 | 4 | 4 | 4 |
| medium/01_dead_end_trap | 5 | 8 | 8 | 8 | 8 |
| medium/02_circular_loop | 6 | 15 | **10** | 10 | 10 |
| medium/03_priority_puzzle | 5 | 8 | 8 | **6** | 6 |
| hard/01_maze_nightmare | 8 | 13 | 13 | 13 | 13 |
| hard/02_capacity_hell | 12 | 16 | 16 | 16 | 16 |
| hard/03_ultimate_challenge | 15 | 26 | 26 | 26 | 26 |
| challenger/01_the_impossible_dream | 25 | 67 | **43** | 43 | 43 |

The current version reaches the optimum given by the subject on **every**
provided map, including the optional challenger map (bonus).

- **Reservation table:** circular loop and challenger are the only maps where
  the chosen path crosses a `restricted` zone, which the first engine let
  through one drone every 2 turns. Four other maps contain `restricted` zones,
  but Dijkstra's path avoids them, so nothing changes there.
- **Several paths:** only simple fork and priority puzzle have a second useful
  path (2 paths each). On the other maps `all_paths` finds a single path, so the
  score cannot change. On the test map `two_parallel_paths` (10 drones, two
  disjoint paths of 4 turns): 13 turns with one path, **8** with two.
- On the challenger map, 43 is the lower bound `19 + 25 - 1` (19 turns for
  the first drone, then at most one drone delivered per turn through the
  capacity-1 exit chain): no routing can do better, as the subject states.

### Complexity

Notation: `V` zones, `E` connections, `n` drones, `L` turns needed by one
drone to cross a path, `T` turns of the whole simulation, `R` runs of Dijkstra
in `all_paths` (at most `n`), `P` paths kept (at most `R`).

| Step | Time | Memory |
|---|---|---|
| Parser | `O(V + E)` | `O(V + E)` |
| Paths (`PathFinder.all_paths`) | `O(R · (V² + E))` | `O(V + E + P · L)` |
| Reservation table (`Clock`) | `O(P · (n + T) · L)` | `O(n · L)` |
| Simulation (`Engine`) | `O(T · n log n)` | `O(n + P · L)` |
| `Timeline` | `O(T · n)` | `O(T · n)` |
| Window, per frame | `O(V + E + n)` | `O(n)`, temporary |

- **Dijkstra** has no heap: the next zone is found by scanning every zone, so
  `O(V²)`. A heap would give `O((V + E) log V)`, but it runs only a few times,
  before the simulation, and the largest provided map has 54 zones, so it is
  not where the time goes. `R` stays small: each run uses up at least one
  place of a connection, and the loop stops at `n` runs anyway.
- **`Clock`**: on each path the start turn never goes back (see
  *Scheduling*), so the drones together make at most `n + T` attempts per
  path, each one building and checking an itinerary of about `L` steps.
- **`Engine`**: every turn sorts and scans **all** the drones, delivered ones
  included.
- The number of turns grows with the number of drones (`T ≈ L + n / P` when
  the paths are independent, `L + n - 1` on a bottleneck), so `Engine` and
  `Timeline` are in practice quadratic in `n`.

### Path caching

- **The paths are computed once.** `all_paths` runs before the simulation,
  and the paths are never recalculated: a drone never changes its route.
- **Drones on the same path share it.** `Engine.gen_drones` builds the list of
  `Zone` objects once per path, and every drone on that path receives that
  same list.
- **Not cached: the itineraries in `Clock`.** The itinerary of a drone is
  rebuilt at each attempt. It costs `O(L)`, small compared to the rest, and
  keeping only the reservation tables keeps `Clock` simple.
- **Window:** pixel positions, colours, background and sprites are computed
  once; a frame only reads them. `Timeline` computes the position of every
  drone at every turn once, at creation, so the window can jump to any turn
  (`←` / `→`) instantly. This cache is what costs memory (see below).

### Number of drones

**Any number of drones is accepted**: the code has no limit, and the simulation
stays valid whatever `n`. But **the way the program is written makes memory
explode when `n` grows**, because of `Timeline`: for every turn it stores a full
copy of the positions of all `n` drones, and the number of turns grows with `n`.
Memory is therefore `O(n²)`.

Measured with only `nb_drones` changed (memory measured with `tracemalloc`,
peak value; times vary by a few seconds between runs):

| Map | Paths | Drones | Turns | Simulation time | Memory after the simulation | Memory after `Timeline` |
|---|---|---|---|---|---|---|
| linear_path | 1 | 1 000 | 1 002 | 0.3 s | 2 MB | 40 MB |
| linear_path | 1 | 2 000 | 2 002 | 1.1 s | 5 MB | 153 MB |
| linear_path | 1 | 4 000 | 4 002 | 8.7 s | 9 MB | 601 MB |
| simple_fork | 2 | 1 000 | 502 | 0.3 s | 2 MB | 21 MB |
| simple_fork | 2 | 2 000 | 1 002 | 1.2 s | 4 MB | 78 MB |
| simple_fork | 2 | 4 000 | 2 002 | 5.3 s | 7 MB | 304 MB |

- Doubling the drones multiplies the `Timeline` memory by about **4**
  (40 → 153 → 601 MB): about 10 000 drones would need around 4 GB
  (extrapolated, not measured).
- Several paths halve the number of turns on simple fork, and so the
  `Timeline` memory (601 → 304 MB for 4 000 drones), but it stays `O(n²)`.
- The simulation itself stays small (9 MB for 4 000 drones); only its time
  grows faster than `n` (`O(n² log n)`), because `Engine` scans every drone at
  every turn.
- So the real limit is the machine's memory, around a few thousand drones. An
  absurd value such as `nb_drones: 99999999999999999999` is accepted by the
  parser but never finishes.

Possible improvements (not done): keep only the current positions in `Timeline`
and update them from `Engine.backup` when the turn changes (replaying from turn
0 when going back), which brings the memory down to `O(n)`; and skip delivered
drones in `Engine`.

### Error handling

A bad input must never crash the program: it stops with a clear message on
**stderr** and exit code `1`. Every error the user can cause inherits from one
class, `FlyInError` (`errors.py`), so `fly_in.py` needs a single `except`:

| Exception | Raised by | When |
|---|---|---|
| `ParseError(line, cause)` | `PrinceOfParser` | any invalid line; the message is `line N: cause` |
| `NoPathError` | `PathFinder` | no path from `start` to `end` (missing connections, `blocked` zones, `start` or `end` itself `blocked`) |
| `SimulationError` | `Engine`, `Drone`, `Timeline` | guards that should never fire (e.g. a drone cannot land, no drone can move): they mean `Clock` and the Engine disagree |

What the parser checks:

- **Line by line** (the message gives the line number): unknown line type,
  `nb_drones` not on the first line or defined twice, wrong number of fields,
  coordinates and capacities that are not (positive) integers, a dash in a zone
  name, a zone defined twice, two `start_hub` / `end_hub`, brackets not closed
  or text after `]`, metadata not written `key=value`, unknown or repeated
  metadata key, invalid `zone=` type, connection to an unknown zone, to itself,
  or already defined (`a-b` and `b-a` are the same connection).
- **At the end of the file** (no line to point to): missing `nb_drones`,
  `start_hub` or `end_hub`.
- `max_drones` on `start_hub` / `end_hub` is ignored, as the subject requires,
  but its value must still be a positive integer: the subject also asks every
  metadata block to be valid.
- Lines are split on `\n` only (`str.split("\n")`, not `splitlines()`, which
  also breaks on characters such as `\v`, `\f` or ` ` and would shift the
  line numbers).
- **Known limit:** integers are converted with Python's `int()`, which is more
  permissive than the map format: it also accepts a leading `+`, underscores
  between digits (`1_0` gives 10) and non-ASCII digits (`٣` gives 3). These
  values are kept on purpose: they are still integers, and rejecting them would
  need an extra character check that the provided maps never require.

Other cases handled in `fly_in.py`: wrong number of arguments (usage message),
file that cannot be read (missing, directory, no permission, not a text file).
There is no `except Exception`: an unexpected exception would be a bug in the
code, and hiding it behind a generic message would make it harder to find.

The text output is printed only once the simulation is valid. The window has
its own `try`: if it cannot open (no display, missing asset) or cannot draw a
zone name (pygame refuses a name containing a null character), a warning is
printed and the program still ends normally, since the text output is already
complete. `Ctrl+C` exits with code `130`, without a traceback.

### Tests

`make test` runs the tests with **pytest** (137 tests). They call the parser,
`PathFinder`, `Clock` and `Engine` directly, like `fly_in.py`, but without
opening the window.

| File | What it checks |
|---|---|
| `tests/checker.py` | not a test: the **independent checker** used by the tests |
| `tests/test_parser.py` | every map of `tests/maps/errors/` (26 invalid maps) stops with a `ParseError` carrying the right line and cause; `max_drones` ignored on start/end; connections stored in both directions |
| `tests/test_simulation.py` | scores of the 10 provided maps (each equal to the subject's optimum); every output accepted by the checker; restricted connection freed on the landing turn (subject v2.0 example); `Engine` output identical to the plan of `Clock`; maps of `tests/maps/valid/` and `tests/maps/no_path/`; several paths (paths found by `all_paths`, first path = Dijkstra's, never slower than one path, 10 drones split 5/5 on two parallel paths, never more paths than drones); and the checker itself |

**The checker** (`OutputChecker`) replays the printed output turn by turn
using only the parsed map and the rules of the subject: moves to an adjacent
zone, no `blocked` zone, a `restricted` zone reached only by a take-off then a
landing on the next turn, one move per drone per turn, zone and connection
capacities at the end of each turn, every drone delivered. It does not reuse
`Clock` or `Engine`, so a bug in them cannot hide itself.

**Testing the tests.** A checker that accepts everything would prove nothing,
so 12 hand-written broken outputs (zone or connection over capacity, move to a
zone that is not adjacent, blocked zone, restricted zone reached in one turn,
missing landing, drone not delivered…) must each be rejected with the right
message. The suite was also run on copies of the code with bugs added on
purpose:

- `Clock` ignoring connection capacities: caught by the comparison between
  `Engine` and `Clock` on `link_capacity_bottleneck.txt` (the `Engine` checks
  capacities again, so its output stays valid; only the difference shows the
  bug).
- `Clock` and `Engine` both ignoring zone capacities: caught by the checker,
  `turn 1: 4 drones in 'bottleneck' (max 2)` on `easy/03_basic_capacity`.
- Several paths: `use_capacity` removing nothing (5 tests fail), `Clock`
  always taking the first path (3) or the latest arrival (4), `start` / `end`
  counted as full in `room_left` (80), `Engine` ignoring the path chosen by
  `Clock` (6).

The tests are not part of the program: they are a development tool, as the
subject suggests.

## Visual representation

A **pygame-ce** window (1920×1080) replays the simulation after the terminal
output (controls: see *Instructions*).

**Where the positions come from: `Timeline`.** The renderer does not read the
Engine. After the simulation every drone is on `end`, so the drones themselves
have no history; the only history is the printed output (`Engine.backup`, one
list of moves per turn). `Timeline` re-reads it once, at creation, and builds
the position of every drone at every turn:

- turn 0 = all drones on `start`;
- a drone absent from a turn line did not move: its position is carried forward
  from the previous turn;
- a position is a pair `(from, to)`: `from == to` in a zone, and
  `D<id>-<zone1>-<zone2>` (in flight to a `restricted` zone) gives
  `(zone1, zone2)`. Zone names contain no dash, so `split("-")` is never
  ambiguous (2 parts = in a zone, 3 parts = in flight).

So the window shows **exactly what the program prints**, and does not depend on
how the routing was computed.

**From map coordinates to pixels.** There is no grid: each axis gets its own
scale so that the map fills the window minus a margin, and `y` is flipped
(screen `y` goes down). If every zone has the same `x` (or `y`), that axis is
centred instead of dividing by zero. All pixel positions are computed once.

**What is drawn, in layers (each frame):**

1. Background: a seamless space tile repeated over the window, darkened by a
   black veil so the map stays readable (computed once).
2. Connections: grey lines, each one drawn once (stored in both directions).
3. Zones: same grey disc for all zones (hides line ends, contrast for the drone
   sprite) and a coloured ring: green = `priority`, orange = `restricted`,
   red (thicker) = `blocked`, otherwise the map `color`. A `color` that pygame
   does not know (e.g. `rainbow` on the challenger map) falls back to grey.
   The name is written under the zone.
4. Drones: animated sprite. Several drones in the same intermediate zone are
   drawn side by side; on `start` and `end` a single drone is drawn with a
   counter `×n`. A drone in flight to a `restricted` zone is shown in the
   middle of the connection, which makes the 2-turn cost visible.
5. HUD: `Tour x/y · speed · PAUSE` at the top left, controls at the top right.

**Movement between turns.** Drones do not jump from one turn to the next: with
`p` = time spent in the current turn / duration of a turn (0 → 1), a moving
drone is drawn at `A + (B - A) × p` (linear interpolation between its position
at this turn and at the next one). The sprite animation is driven by real time,
not by turns, so the rotors keep turning while paused.

**Known limits:** zone names can overlap when zones are very close (challenger
map); a zone of type `normal` with `color=red` looks like a `blocked` one.

## Example

Input (`maps/easy/02_simple_fork.txt`):

```
nb_drones: 4

start_hub: start 0 0 [color=green]
hub: junction 1 0 [color=yellow max_drones=2]
hub: path_a 2 1 [color=blue]
hub: path_b 2 -1 [color=blue]
end_hub: goal 3 0 [color=red]

connection: start-junction [max_link_capacity=2]
connection: junction-path_a
connection: junction-path_b
connection: path_a-goal
connection: path_b-goal
```

Output (4 turns; two paths, through `path_a` and `path_b`):

```
D1-junction D2-junction
D1-path_a D2-path_b D3-junction D4-junction
D1-goal D2-goal D3-path_a D4-path_b
D3-goal D4-goal
```

Invalid input (`maps/easy/02_simple_fork.txt`, which starts with a comment line,
with `connection: path_a-junction` added at the end, a duplicate of
`junction-path_a`):

```
$ python3 fly_in.py bad_map.txt
Error: line 15: duplicate connection 'path_a-junction'
$ echo $?
1
```

## Resources

- Dijkstra's algorithm — https://en.wikipedia.org/wiki/Dijkstra%27s_algorithm
- Minimum-cost flow — https://en.wikipedia.org/wiki/Minimum-cost_flow_problem
- Python documentation — https://docs.python.org/3/
- pygame-ce documentation — https://pyga.me/docs/

### Assets

- Drone and mothership sprites (`drone_walk.png`, `mothership_drop.png`) —
  CraftPix, license: https://craftpix.net/file-licenses/ (`assets/license.txt`)
- Space backgrounds (`bg_starfield.png`, `bg_purple_nebula.png`) — SBS,
  free to use for non-commercial projects

### AI usage

Claude (Anthropic) was used as a tutor: explaining concepts (Dijkstra, flows,
simulation order, Python syntax), reviewing code and running test traces on the
maps to find bugs. 
The design decisions and the code were written by Pficcare.
