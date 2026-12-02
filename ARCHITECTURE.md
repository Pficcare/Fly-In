# Fly-in — guide du code

Notes de révision : ce que fait chaque fonction, et comment elles s'enchaînent.
Les noms de code restent en anglais. Exemples chiffrés sur
`maps/easy/02_simple_fork.txt` (4 drones).

---

## 1. Vue d'ensemble : le pipeline

```
fly_in.py  main()
   │  lit le fichier (sys.argv[1])
   ▼
PrinceOfParser.split_not_spit()          texte ──► Map
   ▼
PathFinder.all_paths()                   Map ──► list[list[str]]  (les chemins)
   ▼
Clock.from_time_to_space()               chemins ──► route + start_turn + result
   │                                     (quel chemin, quel tour de départ, pour chaque drone)
   ▼
Engine.engine_v12_biturbo()              simule tour par tour ──► backup
   ▼
Engine.print_backup()                    affiche une ligne par tour  (la sortie notée)
   ▼
Timeline(backup, …)                      backup ──► position de chaque drone à chaque tour
   ▼
Render.run_run()                         fenêtre pygame qui rejoue la Timeline
```

**Idée directrice :** chaque étape prend une entrée claire et rend une sortie
claire. Aucune étape ne lit l'intérieur d'une autre : on peut tester chacune
seule (c'est ce que font les tests).

**Répartition des rôles :**

| Qui | Décide quoi |
|---|---|
| `PathFinder` | **par où** on peut passer (les chemins) |
| `Clock` | **quel chemin** et **quand partir**, pour chaque drone (le plan) |
| `Engine` | **exécute** le plan tour par tour, en revérifiant chaque capacité |
| `Timeline` / `Render` | **montrent** ce que le programme a affiché, rien de plus |

---

## 2. Les données qui circulent

| Donnée | Type | Où | Contenu |
|---|---|---|---|
| `Zone` | dataclass gelée | `zone.py` | `name`, `coordo (x, y)`, `zone_status`, `color`, `max_drones` (`None` = illimité : start/end) |
| `ZONE_INFO` | `dict[str, ZoneRestriction]` | `zone.py` | règles par type : `cost` (tours), `access` (False = blocked), `priority` |
| `Map` | dataclass | `parser.py` | `nodes` (nom → Zone), `connections`, `map_drone_lmt` (nb de drones), `start`, `end` |
| `connections` | `dict[str, dict[str, int]]` | dans `Map` | `connections["a"]["b"]` = capacité du lien. **Rangé dans les deux sens** |
| clé de lien | `frozenset({a, b})` | `algo`, `booking`, `engine` | même clé pour `a-b` et `b-a` → un seul compteur par lien |
| chemin | `list[str]` | sortie de `PathFinder` | noms de zones de start à end |
| `Step` | dataclass gelée | `booking.py` | une action d'un drone pour un tour : `turn`, `zone`, `link`, `move` (texte) |
| `backup` | `list[list[str]]` | `Engine` | un élément par tour, la liste des mouvements `"D1-junction"` |

| Type de zone | `cost` | `access` | `priority` |
|---|---|---|---|
| `normal` | 1 | oui | non |
| `priority` | 1 | oui | oui |
| `restricted` | 2 | oui | non |
| `blocked` | 1 | **non** | non |

---

## 3. Fichier par fichier

### `fly_in.py` — point d'entrée

| Fonction | Rôle |
|---|---|
| bloc `if "PYGAME_HIDE_SUPPORT_PROMPT"…` | crée la variable d'environnement **avant** `import pygame`, pour que pygame n'affiche pas sa bannière sur stdout |
| `main()` | vérifie l'argument, lit le fichier (`with open`), enchaîne parser → PathFinder → Clock → Engine → Timeline dans un `try` (`FlyInError` → message sur stderr, code 1), affiche la sortie, puis ouvre la fenêtre dans un **second** `try` (`pygame.error`, `OSError` → simple avertissement) |
| `if __name__ == "__main__"` | appelle `main()`, `Ctrl+C` → code 130 sans traceback |

Ordre voulu : la sortie texte n'est affichée **qu'une fois la simulation
valide**, et une fenêtre qui ne s'ouvre pas n'empêche pas la sortie.

### `errors.py` — les erreurs

| Classe | Levée par | Quand |
|---|---|---|
| `FlyInError` | — | mère de toutes : `main()` n'a qu'un `except` |
| `ParseError(line, cause)` | parser | ligne invalide ; message `line N: cause` (`line=None` pour une erreur globale) |
| `NoPathError` | `PathFinder` | end inatteignable |
| `SimulationError` | `Engine`, `Drone`, `Timeline` | garde-fous qui ne doivent jamais se déclencher (Clock et Engine en désaccord) |

### `zone.py` — le modèle

Pas de fonction : `ZoneRestriction`, `Zone` et `ZONE_INFO`. Les règles de
chaque type sont au même endroit ; ajouter un type = une ligne dans le dict.

### `parser.py` — texte → `Map`

| Fonction | Rôle |
|---|---|
| `PrinceOfParser.__init__(instruction)` | garde le texte, prépare `nodes`, `connections`, `start`, `end` vides |
| `split_not_spit()` | **la boucle principale.** Pour chaque ligne : coupe le commentaire (`#`), saute les lignes vides, sépare `type: données`, vérifie le type, que `nb_drones` est en premier, les crochets. Puis une branche par type (`nb_drones`, `start_hub`/`end_hub`, `hub`, `connection`). À la fin : vérifie que `nb_drones`, start et end existent, et rend la `Map` |
| `convertion(x, y, num)` | `str` → `(int, int)`, sinon `ParseError` |
| `to_int(value, num, what)` | `str` → entier **> 0**, sinon `ParseError` (utilisé pour `nb_drones`, `max_drones`, `max_link_capacity`) |
| `param_or_not_param(datas, num, allowed)` | `"zone=restricted color=red]"` → `{"zone": "restricted", "color": "red"}` ; refuse clé inconnue, répétée, sans `=`, type de zone invalide |

Points à connaître :
- start/end : `max_drones` est **ignoré** et mis à `None` (illimité),
  mais sa valeur est quand même vérifiée par `to_int` (entier > 0).
- les lignes sont coupées avec `split("\n")`, pas `splitlines()` (qui coupe
  aussi sur `\v`, `\f`, `\u2028`... et décale les numéros de ligne).
- une connexion est stockée **deux fois** (`connections[a][b]` et
  `connections[b][a]`), d'où la détection du doublon `b-a` après `a-b`.

### `algo.py` — `PathFinder` : trouver les chemins

| Fonction | Rôle |
|---|---|
| `__init__(data_parsed)` | garde la `Map` et crée les capacités restantes `zone_left`, `link_left` |
| `all_paths()` | **point d'entrée.** Dijkstra une 1re fois (s'il échoue, `NoPathError` remonte). Puis, au plus `nb_drones - 1` fois : retire la capacité du dernier chemin (`use_capacity`), relance Dijkstra, s'arrête sur `NoPathError`, ajoute le chemin s'il est nouveau |
| `gen_zone_left()` | `max_drones` de chaque zone ; start/end absents (illimités) |
| `gen_link_left()` | capacité de chaque lien, clé `frozenset` |
| `room_left(curr, next_node)` | un nouveau chemin peut-il aller de `curr` à `next_node` ? Non si le lien est à 0 ; oui si `next_node` est start/end ; sinon oui si la zone a encore une place |
| `use_capacity(path)` | retire 1 à chaque zone intermédiaire (`path[1:-1]`) et à chaque lien du chemin |
| `dijkstra_not_djikarta()` | Dijkstra sans tas : à chaque tour, prend la zone non visitée la plus proche (parcours de toutes les zones), relâche ses voisins. Saute les zones `blocked` et celles sans place (`room_left`). Rend le chemin via `follow_this_path` |
| `follow_this_path(previous, start, end)` | remonte `previous` depuis end jusqu'à start, inverse ; `NoPathError` si end n'a jamais été atteint |
| `infinity(start)` | distances initiales : 0 pour start, `inf` ailleurs |

**Coût d'un mouvement dans Dijkstra** (`K` = nombre de zones) : `cost × K`,
moins 1 si la zone est `priority`. Les bonus `-1` réunis valent toujours moins
d'un tour (`K`) : `priority` départage deux chemins de même durée, sans jamais
faire choisir un chemin plus long.

**Sur simple_fork :**

| Run | Chemin trouvé | Devient plein |
|---|---|---|
| 1 | `start → junction → path_a → goal` | path_a (junction : 2 → 1) |
| 2 | `start → junction → path_b → goal` | path_b, junction, lien start-junction |
| 3 | `NoPathError` → fin | 2 chemins |

### `booking.py` — `Clock` : le plan (table de réservation)

| Fonction | Rôle |
|---|---|
| `__init__(paths, map_info)` | garde les chemins ; crée les tables vides `zone_booked[(zone, tour)]`, `link_booked[(lien, tour)]`, et les sorties `result`, `start_turn`, `route` |
| `gen_link_capacity()` | capacité de chaque lien utilisé par un des chemins |
| `itinerary(path, start_turn)` | les `Step` d'un drone qui attend `start_turn` tours au départ : 1 step par zone normale, **2** pour une zone `restricted` (décollage sur le lien, puis atterrissage) |
| `valid_step(steps)` | l'itinéraire tient-il dans les places restantes ? (zone comptée en fin de tour, lien compté le tour où il est pris) |
| `book(steps, drone_id)` | réserve chaque step dans les tables, écrit `D<id>-…` dans `result` |
| `first_free_start(path, start)` | augmente l'attente à partir de `start` jusqu'à un itinéraire valide |
| `from_time_to_space()` | **la boucle principale.** Pour chaque drone, dans l'ordre : sur chaque chemin, cherche la première attente valide et l'arrivée correspondante ; garde le chemin où il **arrive le plus tôt** (égalité → le premier) ; note `route`, `start_turn`, réserve |

Pourquoi c'est sûr : un drone n'attend **qu'à start** (illimité) ; une fois
parti, son plan est fixe et déjà réservé. Pas de blocage possible, et une zone
`restricted` n'est visée que si l'atterrissage est déjà garanti.

Pourquoi c'est rapide : une attente par chemin (`start` est une **liste**), qui
ne revient jamais en arrière — les réservations ne font que s'ajouter, donc une
attente qui a échoué échouerait encore.

**Sur simple_fork** (chemin 0 = path_a, chemin 1 = path_b) :

| Drone | Chemin 0 (attente → arrivée) | Chemin 1 (attente → arrivée) | Choix |
|---|---|---|---|
| D1 | 0 → tour 3 | 0 → tour 3 | chemin 0 (égalité → le premier) |
| D2 | 1 → tour 4 | 0 → tour 3 | **chemin 1** |
| D3 | 1 → tour 4 | 1 → tour 4 | chemin 0 |
| D4 | 2 → tour 5 | 1 → tour 4 | chemin 1 |

Résultat : 4 tours (6 avec un seul chemin).

### `drone.py` — `Drone` : porte ses propres infos

| Fonction | Rôle |
|---|---|
| `__init__(drone_id, drone_path, start_turn)` | chemin (liste de `Zone`), `index = 0` (sur start), `flyin = False`, `move_cost` = coût restant |
| `drone_id` (property) | id en lecture seule |
| `update_position()` | avance d'une zone, retire son coût de `move_cost` ; `SimulationError` si déjà sur end |
| `return_position()` | nom de la zone actuelle (celle qu'il quitte, s'il est en vol) |
| `path_cost()` | somme des coûts des zones du chemin, start exclu |
| `switch_mode()` | bascule `flyin` (décollage / atterrissage restricted) |
| `reach_the_end()` | est-il sur end ? |
| `key_tuple()` | clé de tri pour `Engine` : `(coût restant, pas en vol, id)` |

### `engine.py` — `Engine` : exécute tour par tour

| Fonction | Rôle |
|---|---|
| `ZoneState` | places libres d'une zone (`None` = illimité) : `free_spot`, `add_slot` (un drone part), `del_slot` (un drone entre) |
| `LinkZone` | pareil pour un lien |
| `Engine.__init__(paths, route, map_info, depart)` | crée drones, compteurs de zones, compteurs de liens, `backup` vide |
| `gen_drones()` | transforme **chaque chemin une fois** en liste de `Zone` (`gen_path`), puis donne à chaque drone celle de son chemin (`route`) et son tour de départ |
| `gen_path(path)` | noms → objets `Zone` |
| `gen_links()` | un `LinkZone` par lien (clé `frozenset`, un seul compteur pour les deux sens) |
| `gen_zone_state()` | un `ZoneState` par zone |
| `not_all_arrived()` | reste-t-il un drone non livré ? |
| `engine_v12_biturbo()` | **la boucle de simulation** (détail ci-dessous) |
| `print_backup()` | affiche `backup`, une ligne par tour |

**Un tour de `engine_v12_biturbo` :**
1. Trie les drones par `key_tuple` : le plus proche de end d'abord. Comme ils
   bougent en premier, la place qu'ils libèrent est utilisable par ceux de
   derrière **dans le même tour** (ce que le sujet exige), sans évaluation en
   deux phases.
2. Pour chaque drone :
   - livré → rien ; sur start avant son `start_turn` → attend ;
   - **en vol** → atterrit : prend la zone (sinon `SimulationError`), libère
     le lien, avance ;
   - **zone suivante `restricted`** → décolle si le lien est libre : libère
     sa zone, prend le lien, écrit `D<id>-<de>-<vers>` (il n'avance pas encore) ;
   - **sinon** → bouge si le lien et la zone ont de la place : libère sa zone,
     prend la suivante, prend le lien, avance ;
   - sinon → reste sur place.
3. Libère les liens des mouvements normaux (un lien `restricted` reste pris
   jusqu'à l'atterrissage).
4. Aucun mouvement alors qu'il reste des drones → `SimulationError` (blocage).
5. Ajoute les mouvements du tour à `backup`.

`Engine` suit le plan de `Clock` mais **revérifie tout** : c'est une seconde
barrière. Les tests vérifient que sa sortie est identique au plan.

### `timeline.py` — `Timeline` : positions à chaque tour

| Fonction | Rôle |
|---|---|
| `__init__(backup, start, end, nb_drones)` | calcule tout une fois : `sequence[t]` = position de chaque drone au tour `t` |
| `laps()` | nombre de tours |
| `add_start_sequence()` | tour 0 : tous sur start |
| `add_sequences()` | pour chaque ligne de `backup` : copie l'état précédent (les drones absents n'ont pas bougé), puis applique les mouvements. 2 morceaux après `split("-")` → dans une zone `(z, z)` ; 3 morceaux → en vol `(de, vers)` |

Elle relit la **sortie texte**, pas l'Engine : la fenêtre montre exactement ce
qui a été affiché. Coût : une copie complète par tour → mémoire `O(n²)`.

### `render.py` — `Render` : la fenêtre

| Fonction | Rôle |
|---|---|
| `__init__(map_info, timeline, …)` | réglages, puis `mesures`, `pixart`, `colors` (calculés une fois) |
| `mesures()` | min/max des coordonnées, une échelle par axe (0 si toutes les zones sont alignées) |
| `pixart()` | pixel de chaque zone (y inversé, centré si échelle 0) |
| `colors()` | couleur de chaque zone ; gris si pygame ne connaît pas le nom (`rainbow`) |
| `load_strip(file, size)` | découpe une planche de sprites en images carrées |
| `load_background(file, veil)` | répète une texture sur la fenêtre et l'assombrit |
| `run_run()` | ouvre la fenêtre, charge les images, puis boucle : touches (ESPACE, ←/→, R, V, ESC), lecture auto (un tour tous les `speeds[speed_i]` ms), dessin |
| `drone_mov(src, dest)` | pixel d'un drone : sa zone, ou le milieu du lien s'il est en vol |
| `draw_map()` | dessine par couches : liens → zones (disque + anneau selon le statut) → drones (interpolés entre deux tours avec `p = temps écoulé / durée du tour`) → texte du haut |

---

## 4. Qui appelle qui

```
main
├── PrinceOfParser.split_not_spit
│     ├── convertion
│     ├── to_int
│     └── param_or_not_param
├── PathFinder.__init__ ── gen_zone_left, gen_link_left
├── PathFinder.all_paths
│     ├── dijkstra_not_djikarta ── infinity, room_left, follow_this_path
│     └── use_capacity
├── Clock.__init__ ── gen_link_capacity
├── Clock.from_time_to_space
│     ├── first_free_start ── itinerary, valid_step
│     ├── itinerary
│     └── book
├── Engine.__init__ ── gen_drones (── gen_path, Drone), gen_zone_state, gen_links
├── Engine.engine_v12_biturbo
│     ├── not_all_arrived ── Drone.reach_the_end
│     ├── Drone.key_tuple / switch_mode / update_position / return_position
│     └── ZoneState / LinkZone : free_spot, add_slot, del_slot
├── Timeline.__init__ ── add_start_sequence, add_sequences
├── Engine.print_backup
└── Render.__init__ ── mesures, pixart, colors
    Render.run_run ── load_strip, load_background, draw_map ── drone_mov
```

---

## 5. Les règles du sujet et où elles sont appliquées

| Règle | Où |
|---|---|
| zone `blocked` jamais traversée | `dijkstra_not_djikarta` (`status.access`) ; vérifiée par `tests/checker.py` |
| `restricted` = 2 tours, impossible d'attendre sur le lien | `itinerary` (2 steps), `engine_v12_biturbo` (décollage puis atterrissage forcé) |
| `priority` préférée | coûts `K - 1` dans Dijkstra |
| capacité des zones (`max_drones`) | `valid_step` (plan) + `ZoneState` (exécution) |
| capacité des liens (`max_link_capacity`) | `valid_step` + `LinkZone` |
| une place libérée est réutilisable le même tour | ordre de tri `key_tuple` dans l'Engine ; zone comptée en fin de tour dans `Clock` |
| start / end illimités | `max_drones = None` (parser) |
| répartition sur plusieurs chemins | `all_paths` + choix de l'arrivée la plus tôt dans `from_time_to_space` |
| attente stratégique | uniquement à start (`start_turn`) |
| pas de blocage | plan fixe réservé à l'avance + garde `SimulationError` |
| format `D<id>-<zone>` / `D<id>-<de>-<vers>` | `itinerary` / `engine_v12_biturbo` ; drones immobiles omis |
| erreur de parsing = ligne + cause | `ParseError(num, cause)` |

---

## 6. Les tests (pour mémoire)

| Fichier | Rôle |
|---|---|
| `tests/checker.py` | `OutputChecker` rejoue la sortie avec seulement la `Map` et les règles (sans réutiliser `Clock` ni `Engine`) : `check` → `play_turn` → `read_move`, puis `take_off` / `land` / `move`, et `check_links`, `check_zones` |
| `tests/test_parser.py` | 25 maps invalides : bonne ligne, bonne cause |
| `tests/test_simulation.py` | scores, validité, `Engine == Clock`, plusieurs chemins, et 12 sorties fausses que le vérificateur doit refuser |

Lancer : `make test`.

---

## 7. Questions probables en soutenance

- **Pourquoi `Clock` ET `Engine` ?** `Clock` planifie sans risque (il sait à
  l'avance si l'atterrissage sera libre) ; `Engine` exécute et revérifie. Le
  test `Engine == Clock` montre qu'ils sont d'accord.
- **Pourquoi comparer l'arrivée et pas le départ ?** Un chemin long avec départ
  immédiat peut arriver après un chemin court où il faut attendre.
- **Pourquoi `start` est une liste dans `from_time_to_space` ?** Une attente par
  chemin : chacune ne fait que monter, indépendamment des autres.
- **Pourquoi un `frozenset` comme clé de lien ?** `a-b` et `b-a` sont le même
  lien : un seul compteur, sinon la capacité serait doublée.
- **Pourquoi la mémoire explose avec beaucoup de drones ?** `Timeline` garde
  une copie des `n` positions pour chacun des `≈ n` tours.
- **Pourquoi pas de min-cost max-flow complet ?** Les arcs inverses ne gagnent
  aucun tour sur les 10 maps ; la relance de Dijkstra sur la capacité restante
  suffit (limite connue : un premier chemin peut bloquer deux meilleurs chemins).
