#!/usr/bin/env python3
"""
Compute G-index for quiz players.

G-index for a player is the largest number g such that the player has at least g
co-players with whom they played at least g games together (h-index style).
"""

import sqlite3
import json
import csv
import os
from collections import defaultdict, Counter
from itertools import combinations

# The SQLite dump of rating.chgk.info is not part of the repo (see README).
# Put it next to this script, or point G_INDEX_DB at it.
HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("G_INDEX_DB", os.path.join(HERE, "buff_март_2026.db"))
OUTPUT_PATH = os.path.join(HERE, "g_index.csv")


def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Step 1: Load all tournament results with non-empty team_members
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

    # Step 2: Count co-play frequencies for each pair of players
    # For each player, track how many times they played with each other player
    print("Counting co-play pairs...")
    # player -> Counter of {co_player: count}
    coplay = defaultdict(Counter)
    all_players_seen = set()  # every player who appeared in at least one game

    for i, (tournament_id, members_json) in enumerate(rows):
        try:
            members = json.loads(members_json)
        except (json.JSONDecodeError, TypeError):
            continue

        # Deduplicate members within a single team entry
        members = list(set(members))
        all_players_seen.update(members)

        # For each pair of teammates, increment their co-play count
        for a, b in combinations(members, 2):
            coplay[a][b] += 1
            coplay[b][a] += 1

        if (i + 1) % 200000 == 0:
            print(f"  Processed {i + 1}/{len(rows)} entries...")

    print(f"  Found {len(coplay)} unique players with co-play data")

    # Step 3: Compute G-index for each player
    print("Computing G-index...")
    g_indices = {}
    for player_id, partners in coplay.items():
        # Get sorted list of co-play counts in descending order
        counts = sorted(partners.values(), reverse=True)
        # H-index style: largest g where counts[g-1] >= g
        g = 0
        for idx, count in enumerate(counts):
            if count >= idx + 1:
                g = idx + 1
            else:
                break
        g_indices[player_id] = g

    # Step 4: Load player names
    print("Loading player names...")
    cursor.execute("SELECT id, name, patronymic, surname FROM players")
    players = {}
    for pid, name, patronymic, surname in cursor.fetchall():
        parts = [p for p in [surname, name, patronymic] if p]
        players[pid] = " ".join(parts)

    conn.close()

    # Step 5: Write CSV sorted by G-index descending
    # Include only players who actually played at least one game
    print(f"  {len(all_players_seen)} players appeared in at least one game")
    print(f"  {len(all_players_seen) - len(coplay)} of them only ever played solo (g_index=0)")
    print(f"Writing results to {OUTPUT_PATH}...")
    results = []
    for player_id in all_players_seen:
        player_name = players.get(player_id, "Unknown")
        g_idx = g_indices.get(player_id, 0)
        results.append((player_id, player_name, g_idx))

    results.sort(key=lambda x: (-x[2], x[1]))

    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["player_id", "player_name", "g_index"])
        writer.writerows(results)

    print(f"Done! Wrote {len(results)} players.")
    # Print top 20
    print("\nTop 20 by G-index:")
    print(f"{'Rank':<6}{'ID':<10}{'Name':<40}{'G-index':<8}")
    print("-" * 64)
    for i, (pid, name, g) in enumerate(results[:20], 1):
        print(f"{i:<6}{pid:<10}{name:<40}{g:<8}")


if __name__ == "__main__":
    main()
