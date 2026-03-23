from collections import deque
from pathlib import Path

DIRS = [
    ("north", -1, 0),
    ("south", 1, 0),
    ("west", 0, -1),
    ("east", 0, 1),
]

SUPPORTED_CHARS = {"X", " ", "S", "K", "D", "A", "W", "C", "T"}


def read_map(path):
    with open(path, "r", encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f]


def find_start(grid):
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch == "S":
                return (r, c)
    raise ValueError("No start position 'S' found.")


def find_initial_positions(grid, target):
    out = set()
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch == target:
                out.add((r, c))
    return frozenset(out)


def in_bounds(grid, r, c):
    return 0 <= r < len(grid) and 0 <= c < len(grid[r])


def is_supported_map(grid):
    for row in grid:
        for ch in row:
            if ch not in SUPPORTED_CHARS:
                return False
    return True


def static_cell(grid, pos):
    r, c = pos
    return grid[r][c]


def is_blocked_for_agent(grid, pos, unlocked_doors, dead_wumpi, crates):
    r, c = pos
    if not in_bounds(grid, r, c):
        return True
    if pos in crates:
        return True
    ch = grid[r][c]
    if ch == "X":
        return True
    if ch == "D" and pos not in unlocked_doors:
        return True
    if ch == "W" and pos not in dead_wumpi:
        return True
    return False


def is_walkable(grid, pos, unlocked_doors, dead_wumpi, crates):
    return not is_blocked_for_agent(grid, pos, unlocked_doors, dead_wumpi, crates)


def is_free_for_pushed_object(grid, pos, unlocked_doors, dead_wumpi, crates, trampolines):
    r, c = pos
    if not in_bounds(grid, r, c):
        return False
    if pos in crates:
        return False
    if pos in trampolines:
        return False
    ch = grid[r][c]
    if ch == "X":
        return False
    if ch == "D" and pos not in unlocked_doors:
        return False
    if ch == "W" and pos not in dead_wumpi:
        return False
    return True


def collect_items_at(pos, grid, keys, arrows, collected_keys, collected_arrows):
    r, c = pos
    cell = grid[r][c]
    new_keys = keys
    new_arrows = arrows
    new_collected_keys = set(collected_keys)
    new_collected_arrows = set(collected_arrows)
    if cell == "K" and pos not in collected_keys:
        new_keys += 1
        new_collected_keys.add(pos)
    if cell == "A" and pos not in collected_arrows:
        new_arrows += 1
        new_collected_arrows.add(pos)
    return (
        new_keys,
        new_arrows,
        frozenset(new_collected_keys),
        frozenset(new_collected_arrows),
    )


def bfs_escape(grid):
    start = find_start(grid)
    initial_crates = find_initial_positions(grid, "C")
    initial_trampolines = find_initial_positions(grid, "T")

    start_state = (
        start[0], start[1],
        0, 0,
        frozenset(),  # unlocked_doors
        frozenset(),  # collected_keys
        frozenset(),  # collected_arrows
        frozenset(),  # dead_wumpi
        initial_crates,
        initial_trampolines,
    )

    q = deque([(start_state, [])])
    visited = {start_state}

    while q:
        (
            r, c,
            keys, arrows,
            unlocked_doors,
            collected_keys,
            collected_arrows,
            dead_wumpi,
            crates,
            trampolines,
        ), path = q.popleft()

        cur_pos = (r, c)
        on_trampoline = cur_pos in trampolines

        for direction, dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            next_pos = (nr, nc)

            # ── JUMP (must come before the OOB-continue below) ──────────────
            if on_trampoline:
                mid_r, mid_c = r + dr, c + dc
                land_r, land_c = r + 2 * dr, c + 2 * dc
                mid_pos = (mid_r, mid_c)
                land_pos = (land_r, land_c)

                # Mid out-of-bounds → jump directly off the map
                if not in_bounds(grid, mid_r, mid_c):
                    return path + [f"jump {direction}"]

                # Only walls block the mid cell (crates/trampolines are fine to jump over)
                if static_cell(grid, mid_pos) == "X":
                    continue

                # Land out-of-bounds → escape
                if not in_bounds(grid, land_r, land_c):
                    return path + [f"jump {direction}"]

                # Land cell must be free for the agent
                if land_pos in crates:
                    continue
                land_ch = static_cell(grid, land_pos)
                if land_ch == "X":
                    continue
                if land_ch == "D" and land_pos not in unlocked_doors:
                    continue
                if land_ch == "W" and land_pos not in dead_wumpi:
                    continue

                (new_keys, new_arrows,
                 new_collected_keys_fs, new_collected_arrows_fs) = collect_items_at(
                    land_pos, grid, keys, arrows, collected_keys, collected_arrows,
                )
                new_state = (
                    land_r, land_c, new_keys, new_arrows,
                    unlocked_doors, new_collected_keys_fs, new_collected_arrows_fs,
                    dead_wumpi, crates, trampolines,
                )
                if new_state not in visited:
                    visited.add(new_state)
                    q.append((new_state, path + [f"jump {direction}"]))
                continue  # jump handled this direction; skip walk/push/unlock/shoot

            # ── WALK (not on trampoline) ─────────────────────────────────────
            if not in_bounds(grid, nr, nc):
                return path + [f"walk {direction}"]

            if next_pos not in trampolines and is_walkable(
                grid, next_pos, unlocked_doors, dead_wumpi, crates
            ):
                (new_keys, new_arrows,
                 new_collected_keys_fs, new_collected_arrows_fs) = collect_items_at(
                    next_pos, grid, keys, arrows, collected_keys, collected_arrows,
                )
                new_state = (
                    nr, nc, new_keys, new_arrows,
                    unlocked_doors, new_collected_keys_fs, new_collected_arrows_fs,
                    dead_wumpi, crates, trampolines,
                )
                if new_state not in visited:
                    visited.add(new_state)
                    q.append((new_state, path + [f"walk {direction}"]))

            # Walk onto trampoline
            if next_pos in trampolines:
                new_state = (
                    nr, nc, keys, arrows,
                    unlocked_doors, collected_keys, collected_arrows,
                    dead_wumpi, crates, trampolines,
                )
                if new_state not in visited:
                    visited.add(new_state)
                    q.append((new_state, path + [f"walk {direction}"]))

            # ── PUSH CRATE ───────────────────────────────────────────────────
            if next_pos in crates:
                br, bc = nr + dr, nc + dc
                beyond_pos = (br, bc)
                if is_free_for_pushed_object(
                    grid, beyond_pos, unlocked_doors, dead_wumpi, crates, trampolines
                ):
                    new_crates = frozenset((crates - {next_pos}) | {beyond_pos})
                    new_state = (
                        nr, nc, keys, arrows,
                        unlocked_doors, collected_keys, collected_arrows,
                        dead_wumpi, new_crates, trampolines,
                    )
                    if new_state not in visited:
                        visited.add(new_state)
                        q.append((new_state, path + [f"push {direction}"]))

            # ── PUSH TRAMPOLINE ──────────────────────────────────────────────
            if next_pos in trampolines:
                br, bc = nr + dr, nc + dc
                beyond_pos = (br, bc)
                if is_free_for_pushed_object(
                    grid, beyond_pos, unlocked_doors, dead_wumpi, crates, trampolines
                ):
                    new_trampolines = frozenset((trampolines - {next_pos}) | {beyond_pos})
                    new_state = (
                        nr, nc, keys, arrows,
                        unlocked_doors, collected_keys, collected_arrows,
                        dead_wumpi, crates, new_trampolines,
                    )
                    if new_state not in visited:
                        visited.add(new_state)
                        q.append((new_state, path + [f"push {direction}"]))

            # ── UNLOCK DOOR ──────────────────────────────────────────────────
            cell = static_cell(grid, next_pos)
            if cell == "D" and next_pos not in unlocked_doors and keys > 0:
                new_unlocked = frozenset(unlocked_doors | {next_pos})
                new_state = (
                    r, c, keys - 1, arrows,
                    new_unlocked, collected_keys, collected_arrows,
                    dead_wumpi, crates, trampolines,
                )
                if new_state not in visited:
                    visited.add(new_state)
                    q.append((new_state, path + [f"unlock {direction}"]))

            # ── SHOOT WUMPUS ─────────────────────────────────────────────────
            if cell == "W" and next_pos not in dead_wumpi and arrows > 0:
                new_dead = frozenset(dead_wumpi | {next_pos})
                new_state = (
                    r, c, keys, arrows - 1,
                    unlocked_doors, collected_keys, collected_arrows,
                    new_dead, crates, trampolines,
                )
                if new_state not in visited:
                    visited.add(new_state)
                    q.append((new_state, path + [f"shoot {direction}"]))

    return None


def write_solution(actions, out_path):
    with open(out_path, "w", encoding="utf-8") as f:
        for action in actions:
            f.write(action + "\n")


def solve_one(map_path, out_path):
    grid = read_map(map_path)
    if not is_supported_map(grid):
        return False, "skipped (unsupported map type)"
    actions = bfs_escape(grid)
    if actions is None:
        return False, "no escape found"
    write_solution(actions, out_path)
    return True, f"solved in {len(actions)} steps"


def main():
    maps_dir = Path("example-maps")
    out_dir = Path("my-solutions")
    out_dir.mkdir(exist_ok=True)

    solved = 0
    skipped = 0

    for map_path in sorted(maps_dir.glob("map*.txt")):
        out_path = out_dir / f"{map_path.stem}-solution.txt"
        ok, msg = solve_one(map_path, out_path)
        if ok:
            solved += 1
        else:
            skipped += 1
        print(f"{map_path.name}: {msg}")

    print(f"\nDone. Solved: {solved}, Skipped: {skipped}")


if __name__ == "__main__":
    main()