#!/usr/bin/env python3
"""
Generate data files for the G-index web landing page.

Outputs:
  - inline_data.js  — TOP_PLAYERS + DISTRIBUTION (tiny, inlined in HTML)
  - data.js          — PLAYER_INDEX + COPLAY for g >= 6 (~5 MB raw, ~1.5 MB gzip)
  - data_extra.js    — PLAYER_INDEX + COPLAY for g 2-5 (lazy background load)

COPLAY stores only [co_id, games_count] — names looked up from PLAYER_INDEX.
"""

import sqlite3
import json
from collections import defaultdict, Counter
from itertools import combinations
import os

DB_PATH = "/Users/moti/Documents/G_index/buff_март_2026.db"
OUTPUT_DIR = "/Users/moti/Documents/G_index/web"

TOP_THRESHOLD = 37   # g_index >= this goes into TOP_PLAYERS
PRIORITY_G = 6       # g >= this goes into primary data.js
COPLAY_MIN_G = 2     # store co-player details for g >= this


def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Step 1: Load tournament results
    print("Loading tournament results...")
    cursor.execute("""
        SELECT tr.id, tr.team_members
        FROM tournament_results tr
        JOIN tournaments t ON tr.id = t.id
        WHERE length(tr.team_members) > 2
          AND t.tournament_type != 'Общий зачёт'
    """)
    rows = cursor.fetchall()
    print(f"  Loaded {len(rows)} team entries")

    # Step 2: Count co-play pairs and total games per player
    print("Counting co-play pairs...")
    coplay = defaultdict(Counter)
    all_players_seen = set()
    total_games = Counter()  # player_id -> number of tournaments played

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
            print(f"  Processed {i + 1}/{len(rows)} entries...")

    print(f"  {len(coplay)} players with co-play data")
    print(f"  {len(all_players_seen)} total players seen")

    # Step 3: Compute G-index and extract contributing co-players
    print("Computing G-index and contributing co-players...")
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

    # Step 4: Load player names
    print("Loading player names...")
    cursor.execute("SELECT id, name, patronymic, surname FROM players")
    players = {}
    for pid, name, patronymic, surname in cursor.fetchall():
        parts = [p for p in [surname, name, patronymic] if p]
        players[pid] = " ".join(parts)

    conn.close()

    # Step 5: Build split data structures
    print("Building data files...")

    # TOP_PLAYERS (tiny)
    top_players = []
    for pid in all_players_seen:
        g = g_indices.get(pid, 0)
        if g >= TOP_THRESHOLD:
            top_players.append([pid, players.get(pid, "Unknown"), g])
    top_players.sort(key=lambda x: (-x[2], x[1]))

    # DISTRIBUTION (tiny)
    dist = defaultdict(int)
    for pid in all_players_seen:
        dist[g_indices.get(pid, 0)] += 1
    dist_arr = sorted(dist.items())

    # Split PLAYER_INDEX and COPLAY by priority
    pi_high = {}   # g >= PRIORITY_G
    pi_low = {}    # g < PRIORITY_G
    cp_high = {}   # g >= PRIORITY_G
    cp_low = {}    # COPLAY_MIN_G <= g < PRIORITY_G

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

    # Step 6: Write inline_data.js (embedded in HTML — tiny)
    inline_path = os.path.join(OUTPUT_DIR, "inline_data.js")
    print(f"Writing {inline_path}...")
    with open(inline_path, "w", encoding="utf-8") as f:
        f.write("const TOP_PLAYERS = ")
        f.write(json.dumps(top_players, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")
        f.write("const DISTRIBUTION = ")
        f.write(json.dumps(dist_arr, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")

    # Step 7: Write data.js (priority players, loaded on page open)
    data_path = os.path.join(OUTPUT_DIR, "data.js")
    print(f"Writing {data_path}...")
    with open(data_path, "w", encoding="utf-8") as f:
        f.write("// Auto-generated — g >= %d players\n" % PRIORITY_G)
        f.write("const PLAYER_INDEX = ")
        f.write(json.dumps(pi_high, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")
        f.write("const COPLAY = ")
        f.write(json.dumps(cp_high, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")

    # Step 8: Write data_extra.js (low-priority, loaded in background)
    extra_path = os.path.join(OUTPUT_DIR, "data_extra.js")
    print(f"Writing {extra_path}...")
    with open(extra_path, "w", encoding="utf-8") as f:
        f.write("// Auto-generated — g < %d players (background load)\n" % PRIORITY_G)
        f.write("const PLAYER_INDEX_EXTRA = ")
        f.write(json.dumps(pi_low, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")
        f.write("const COPLAY_EXTRA = ")
        f.write(json.dumps(cp_low, ensure_ascii=False, separators=(",", ":")))
        f.write(";\n")

    # Report
    for label, path in [("inline_data.js", inline_path),
                         ("data.js", data_path),
                         ("data_extra.js", extra_path)]:
        mb = os.path.getsize(path) / (1024 * 1024)
        print(f"  {label}: {mb:.1f} MB")

    print(f"\n  {len(pi_high)} priority players (g >= {PRIORITY_G})")
    print(f"  {len(pi_low)} extra players (g < {PRIORITY_G})")
    print(f"  {len(cp_high)} priority coplay entries")
    print(f"  {len(cp_low)} extra coplay entries")
    print(f"  {len(top_players)} top players (g >= {TOP_THRESHOLD})")


if __name__ == "__main__":
    main()
