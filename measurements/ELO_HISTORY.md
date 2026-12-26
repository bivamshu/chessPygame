# Elo history

One line per tested engine change, **kept or rejected**. How to test a change is described in `TODO.md` §3b:
- play it against the current best with `match_manager.py --sprt-stop`;
- keep it only if the SPRT accepts H1, or the 95% interval is above 0.

Elo values are from the first-named bot's point of view, with 95% margins.
Logs, PGNs and CSVs are next to this file.

| Date | Change | Match | Games | Result | Elo | Decision |
|---|---|---|---|---|---|---|
| 2026-12-12 | v7 (search + eval rewrite of v6) | v7 vs v6, depth 3, random 6-ply openings | 100 | +82 =15 −3 | +372 ± 86 (SPRT H1) | kept |
| 2026-12-12 | v7 passed_pawn_scale 1.5 | v7-passed vs v7, depth 3 | 100 | +42 =10 −48 | −21 ± 65 | rejected |
| 2026-12-12 | v7 mobility_scale 1.5 | v7-mobility vs v7, depth 3 | 100 | +38 =18 −44 | −21 ± 62 | rejected |
| 2026-12-12 | **v8**: speed (captures-only quiescence, incremental material/PST, lazy eval, eval and pawn caches, TT move first) + search (SEE, delta pruning, aspiration windows, RFP, futility, LMP, log LMR, mate distance pruning) + eval terms (passer king distance / free path / rook behind, weighted king attack) | v8 vs v7, 0.5 s/move, random 6-ply openings | 52 (SPRT stop) | +45 =2 −5 | **+354 ± 141** (SPRT H1) | kept, v8 is the new best |
| 2026-12-12 | Texel-tuned weights (all 18 of v8's weights, about 30k quiet positions from the measurement games) | v8-texel vs v8, 0.3 s/move | 300 | +123 =35 −142 | −22 ± 37 | rejected |

## Stockfish gauntlets (absolute strength)

Stockfish 19 is limited with `UCI_Elo` and plays at 0.1 s per move; the openings come from the 25-position suite, with colours swapped.
That Elo scale isn't calibrated for such short engine times, so read these as rough numbers.

| Date | Bot | 1320 | 1600 | 1900 | Rough estimate |
|---|---|---|---|---|---|
| 2026-12-12 | v7, 1 s/move | 34/40 (+301 ± 143) | 18/40 (−35 ± 97) | 15/40 (−89 ± 99) | 1600–1800 |

## Tactics suite and bench

- **Tactics suite:** `openings/tactics.epd`, 200 positions, solved at 1 s per position (`tools/epd_test.py`).
- **Bench:** `tools/bench.py`, 16 positions at depth 4. The node count is the search signature.

| Date | Engine | Tactics solved | Bench nodes (depth 4) | Bench time |
|---|---|---|---|---|
| 2026-12-12 | v7 | 154/200 (77.0%), average depth 3.2 | 224 796 | 24.5 s (9 160 nps) |
| 2026-12-12 | v8 | 167/200 (83.5%), average depth 4.7 | 48 614 | 3.9 s (12 400 nps) |
