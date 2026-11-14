# G-index

**An h-index for quiz players.** A player's G-index is the largest number *g*
such that they have at least *g* teammates with each of whom they have played at
least *g* tournaments.

Live: **https://gom00n.github.io/G_index/** (in Russian)

It is the [h-index](https://en.wikipedia.org/wiki/H-index) idea moved from
papers and citations to teammates and shared games. A high G-index needs both
breadth and depth: one permanent team of six caps you at 5, and a hundred
one-off line-ups cap you at 1.

## What the page shows

- **Leaderboard** of the highest G-indices.
- **Distribution** of the index over all players.
- **Search by player ID** (the ID from [rating.chgk.info](https://rating.chgk.info)):
  the player's G-index and the teammates who make it up, with the number of
  shared tournaments for each.
- **Two modes.** *All tournaments*, or *offline only*, which drops asynchronous
  and online tournaments.

| Mode | Players | Highest G-index |
|---|---|---|
| All tournaments | 304,136 | 48 |
| Offline only | 236,779 | 41 |

Roughly half of all players have a G-index of 1.

## Data

The source is a SQLite dump of [rating.chgk.info](https://rating.chgk.info), the
community rating site for *What? Where? When?*-style team quizzes (March 2026
snapshot, kindly provided by Sasha Pecheny). The dump itself is not in the repo;
only the derived data files the page needs are.

Every tournament result with a recorded line-up counts as one shared game for
each pair of players in that line-up. Aggregate "overall standings" entries
(`Общий зачёт`) are excluded.

## Files

| Path | What it is |
|---|---|
| `docs/index.html` | The page, served by GitHub Pages |
| `docs/inline_data.js` | Leaderboards and distributions for both modes |
| `docs/data.js`, `docs/data_offline.js` | Per-player index and teammates for players with *g* ≥ 6 |
| `docs/data_extra.js`, `docs/data_extra_offline.js` | The same for *g* < 6, loaded lazily after the main file |
| `docs/generate_data.py` | Builds all the `docs/*.js` data files from the dump |
| `docs/serve.py` | Local static server with caching disabled |
| `compute_g_index.py` | Standalone script: dump → `g_index.csv` (id, name, G-index) |
| `G_index_calculation.ipynb`, `g_index_results (1).csv` | The original notebook prototype and its output, kept for reference |

## Rebuilding

Python 3, standard library only.

```bash
# put the dump in the repo root as buff_март_2026.db, or:
export G_INDEX_DB=/path/to/dump.db

python3 compute_g_index.py        # writes g_index.csv
python3 docs/generate_data.py     # rewrites docs/*.js
python3 docs/serve.py 8080        # http://localhost:8080
```

After regenerating, bump the `?v=` suffix of `DATA_URL` / `DATA_EXTRA_URL` in
`docs/index.html` so browsers refetch the data.

## Author

[Moti Gomon](https://github.com/gom00n). Player names and results belong to
[rating.chgk.info](https://rating.chgk.info) and its community.
