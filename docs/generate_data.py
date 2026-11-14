#!/usr/bin/env python3
"""
Generate data files for the G-index web landing page (dual-mode).

Modes:
  - "all"     — all tournaments (except Общий зачёт)
  - "offline" — excludes all Асинхрон + Обычный with "онлайн" in name

Outputs per mode:
  - inline_data.js  — TOP_PLAYERS + DISTRIBUTION (both modes, embedded in HTML)
  - data.js / data_offline.js          — PLAYER_INDEX + COPLAY for g >= PRIORITY_G
  - data_extra.js / data_extra_offline.js — PLAYER_INDEX + COPLAY for g < PRIORITY_G
"""

import sqlite3
import json
from collections import defaultdict, Counter
from itertools import combinations
import os

# The SQLite dump of rating.chgk.info is not part of the repo (see README).
# Put it in the repo root, or point G_INDEX_DB at it.
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get(
    "G_INDEX_DB", os.path.join(OUTPUT_DIR, os.pardir, "buff_март_2026.db")
)

TOP_THRESHOLD = 37       # g_index >= this goes into TOP_PLAYERS (all mode)
TOP_THRESHOLD_OFL = 33   # g_index >= this goes into TOP_PLAYERS (offline mode)
PRIORITY_G = 6       # g >= this goes into primary data.js
COPLAY_MIN_G = 2     # store co-player details for g >= this

WHERE_ALL = "AND t.tournament_type != 'Общий зачёт'"
WHERE_OFFLINE = """AND t.tournament_type != 'Общий зачёт'
    AND t.tournament_type != 'Асинхрон'
    AND NOT (t.tournament_type = 'Обычный' AND LOWER(t.name) LIKE '%онлайн%')"""


def load_results(cursor, where_clause):
    """Load tournament results matching the given filter."""
    query = f"""
        SELECT tr.id, tr.team_members
        FROM tournament_results tr
        JOIN tournaments t ON tr.id = t.id
        WHERE length(tr.team_members) > 2
          {where_clause}
    """
    cursor.execute(query)
    return cursor.fetchall()


def compute_coplay_and_gindex(rows):
    """Count co-play pairs, total games, compute G-index and contributing co-players."""
    coplay = defaultdict(Counter)
    all_players_seen = set()
    total_games = Counter()

    for i, (tournament_id, members_json) in enumerate(rows):
        try:
            members = json.loads(members_json)
        except (json.JSONDecodeError, TypeError):
            continue

        members = list(set(members))
        all_players_seen.update(members)
        for m in members:
            total_games[m] += 1

        for a, b in combinations(members, 2):
            coplay[a][b] += 1
            coplay[b][a] += 1

        if (i + 1) % 200000 == 0:
            print(f"    Processed {i + 1}/{len(rows)} entries...")

    # Compute G-index
    g_indices = {}
    contributing = {}

    for player_id, partners in coplay.items():
        counts = sorted(partners.items(), key=lambda x: -x[1])
        g = 0
        for idx, (co_id, count) in enumerate(counts):
            if count >= idx + 1:
                g = idx + 1
            else:
                break
        g_indices[player_id] = g

        if g >= COPLAY_MIN_G:
            contributing[player_id] = [[co_id, cnt] for co_id, cnt in counts[:g]]

    for pid in all_players_seen:
        if pid not in g_indices:
            g_indices[pid] = 0

    return g_indices, contributing, total_games, all_players_seen


def build_data_structures(all_players_seen, g_indices, contributing, total_games, players, top_threshold=TOP_THRESHOLD):
    """Build TOP_PLAYERS, DISTRIBUTION, and split PLAYER_INDEX/COPLAY by priority."""
    # TOP_PLAYERS
    top_players = []
    for pid in all_players_seen:
        g = g_indices.get(pid, 0)
        if g >= top_threshold:
            top_players.append([pid, players.get(pid, "Unknown"), g])
    top_players.sort(key=lambda x: (-x[2], x[1]))

    # DISTRIBUTION
    dist = defaultdict(int)
    for pid in all_players_seen:
        dist[g_indices.get(pid, 0)] += 1
    dist_arr = sorted(dist.items())

    # Split by priority
    pi_high, pi_low = {}, {}
    cp_high, cp_low = {}, {}

    for pid in all_players_seen:
        name = players.get(pid, "Unknown")
        g = g_indices.get(pid, 0)
        tg = total_games.get(pid, 0)
        entry = [name, g, tg]

        if g >= PRIORITY_G:
            pi_high[pid] = entry
            if pid in contributing:
                cp_high[pid] = contributing[pid]
        else:
            pi_low[pid] = entry
            if pid in contributing:
                cp_low[pid] = contributing[pid]

    return top_players, dist_arr, pi_high, pi_low, cp_high, cp_low


def write_data_js(path, pi, cp, var_pi="PLAYER_INDEX", var_cp="COPLAY", comment=""):
    """Write a data JS file with PLAYER_INDEX and COPLAY."""
    print(f"Writing {path}...")
    with open(path, "w", encoding="utf-8") as f:
        if comment:
            f.write(f"// {comment}\n")
        f.write(f"const {var_pi} = ")
        f.write(json.dumps(pi, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")
        f.write(f"const {var_cp} = ")
        f.write(json.dumps(cp, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")


def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Load player names (shared across modes)
    print("Loading player names...")
    cursor.execute("SELECT id, name, patronymic, surname FROM players")
    players = {}
    for pid, name, patronymic, surname in cursor.fetchall():
        parts = [p for p in [surname, name, patronymic] if p]
        players[pid] = " ".join(parts)

    # ── Mode 1: All tournaments ──
    print("\n=== Mode: ALL TOURNAMENTS ===")
    print("Loading tournament results...")
    rows_all = load_results(cursor, WHERE_ALL)
    print(f"  Loaded {len(rows_all)} team entries")

    print("Computing G-index...")
    g_all, cont_all, tg_all, seen_all = compute_coplay_and_gindex(rows_all)
    print(f"  {len(seen_all)} total players")

    top_all, dist_all, pi_hi_all, pi_lo_all, cp_hi_all, cp_lo_all = \
        build_data_structures(seen_all, g_all, cont_all, tg_all, players)

    # ── Mode 2: Offline only ──
    print("\n=== Mode: OFFLINE ONLY ===")
    print("Loading tournament results...")
    rows_ofl = load_results(cursor, WHERE_OFFLINE)
    print(f"  Loaded {len(rows_ofl)} team entries")

    print("Computing G-index...")
    g_ofl, cont_ofl, tg_ofl, seen_ofl = compute_coplay_and_gindex(rows_ofl)
    print(f"  {len(seen_ofl)} total players")

    top_ofl, dist_ofl, pi_hi_ofl, pi_lo_ofl, cp_hi_ofl, cp_lo_ofl = \
        build_data_structures(seen_ofl, g_ofl, cont_ofl, tg_ofl, players, top_threshold=TOP_THRESHOLD_OFL)

    conn.close()

    # ── Write files ──
    print("\n=== Writing files ===")

    # Inline data (both modes in one file)
    inline_path = os.path.join(OUTPUT_DIR, "inline_data.js")
    print(f"Writing {inline_path}...")
    with open(inline_path, "w", encoding="utf-8") as f:
        for var_name, data in [("TOP_PLAYERS", top_all), ("DISTRIBUTION", dist_all),
                                ("TOP_PLAYERS_OFL", top_ofl), ("DISTRIBUTION_OFL", dist_ofl)]:
            f.write(f"const {var_name} = ")
            f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
            f.write(";\n")

    # All-mode data files
    write_data_js(
        os.path.join(OUTPUT_DIR, "data.js"),
        pi_hi_all, cp_hi_all,
        "PLAYER_INDEX", "COPLAY",
        f"Auto-generated — all tournaments, g >= {PRIORITY_G}")
    write_data_js(
        os.path.join(OUTPUT_DIR, "data_extra.js"),
        pi_lo_all, cp_lo_all,
        "PLAYER_INDEX_EXTRA", "COPLAY_EXTRA",
        f"Auto-generated — all tournaments, g < {PRIORITY_G}")

    # Offline-mode data files
    write_data_js(
        os.path.join(OUTPUT_DIR, "data_offline.js"),
        pi_hi_ofl, cp_hi_ofl,
        "PLAYER_INDEX_OFL", "COPLAY_OFL",
        f"Auto-generated — offline only, g >= {PRIORITY_G}")
    write_data_js(
        os.path.join(OUTPUT_DIR, "data_extra_offline.js"),
        pi_lo_ofl, cp_lo_ofl,
        "PLAYER_INDEX_EXTRA_OFL", "COPLAY_EXTRA_OFL",
        f"Auto-generated — offline only, g < {PRIORITY_G}")

    # ── Report ──
    print("\n=== File sizes ===")
    for name in ["inline_data.js", "data.js", "data_extra.js", "data_offline.js", "data_extra_offline.js"]:
        path = os.path.join(OUTPUT_DIR, name)
        mb = os.path.getsize(path) / (1024 * 1024)
        print(f"  {name}: {mb:.1f} MB")

    print(f"\n=== All tournaments ===")
    print(f"  {len(pi_hi_all)} priority (g >= {PRIORITY_G}), {len(pi_lo_all)} extra")
    print(f"  {len(top_all)} top players (g >= {TOP_THRESHOLD})")

    print(f"\n=== Offline only ===")
    print(f"  {len(pi_hi_ofl)} priority (g >= {PRIORITY_G}), {len(pi_lo_ofl)} extra")
    print(f"  {len(top_ofl)} top players (g >= {TOP_THRESHOLD_OFL})")


if __name__ == "__main__":
    main()
