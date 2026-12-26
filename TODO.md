# chessPygame: TODO

This is the task list. Add new tasks as they come up and tick them off when done. Every completed item must also get an entry in [`CHANGELOG.md`](CHANGELOG.md). [`PROJECT_STATE.md`](PROJECT_STATE.md) gives the overall picture.

**Priority:** **P0** = broken or wrong, **P1** = important, **P2** = nice to have.
**IDs** in brackets, such as `[B1]` or `[P1-R1]`, refer to entries in `CHANGELOG.md`.

_Last updated: 2026-12-12, after the P1 completion pass and the new chess-site-style UI. All P0 and P1 items are done, apart from by-hand play-testing (only scripted so far). Section 3b is the new roadmap for making the bot stronger._

---

## 1. Rules engine (`board.py`)

### Done
- [x] P0 bug-fix pass: castling, en passant, turn tracking, FEN, promotion undo, single move implementation `[B1]–[B10]`
- [x] Perft and python-chess tests `[T1]`, `[P1-T1]`
- [x] Underpromotion (generation, `make_move`, GUI picker) `[P1-R1]`, `[P1-G3]`
- [x] Draws by the fifty-move rule, threefold repetition and insufficient material in `game_result()` `[P1-R2]`
- [x] Zobrist hashing and repetition history `[P1-R3]`
- [x] Track the king squares `[P1-R5]` (was P2)
- [x] Pin and check detection instead of make/unmake for every move `[P1-R5]` (was P2)

### P2
- [ ] Move generation still fills each piece's `moves` list as a side effect. Return lists instead.
- [ ] Long term: a 0x88 or bitboard representation (perft depth 5 takes 63 s).
- [ ] `position_key()` recomputes the castling rights on every `next_turn()`. Make that incremental if it shows up in profiles.

---

## 2. GUI (`main.py`, `game.py`)

### Done
- [x] P0 pass: bot off the main thread, result screen, bounds checks, texture cache, asset paths `[G1]–[G9]`
- [x] Colour choice and board flip `[P1-G1]`, `[P1-G2]`
- [x] Difficulty choice (easy, medium, hard) `[P1-G1]`
- [x] Promotion picker `[P1-G3]`
- [x] Check indicator `[P1-G4]`
- [x] Undo / take-back `[P1-G5]`
- [x] Click-to-move `[P1-G6]`
- [x] SAN move list and captured-pieces display `[P1-G7]`
- [x] Clocks and time control `[P1-G8]`
- [x] Bot in a separate process (no GIL contention) `[P1-G9]`
- [x] Show an error instead of restarting the bot every frame `[P1-G10]`
- [x] FEN debug output behind `const.DEBUG` `[P1-G7]` (was P2)
- [x] Save PGN `[P1-G7]` (was P2)
- [x] Undo gives back the clock time used `[C5]`
- [x] Scripted play-test of both GUIs with screenshots (`tools/gui_playtest.py`) `[C6]`
- [x] New UI in the style of modern chess sites: player bars, eval bar, move list with review, legal-move dots, right-click marks and arrows, move animation, result card, new home screen `[UI1]–[UI6]`
- [x] Eval bar `[UI3]` (was P2); animations `[UI2]` (was P2)

### P1
- [ ] **Play-test by hand** (the user). Everything has been clicked through by `tools/gui_playtest.py`, but no person has played on the new UI yet.

### P2
- [ ] Load a PGN or FEN, and copy or paste FEN.
- [ ] The first bot move of a session waits about 1–2 s while the worker process starts and builds the book. Start the worker when a game begins.
- [ ] Premoves; separate sounds for check, castling and game end.
- [ ] Optional pawn auto-queen setting.
- [ ] Hint button (the analysis process already has the best move).
- [x] Game review after the game `[TR5]`
- [ ] Settings screen: board and piece themes, sounds on/off, coordinates on/off.
- [ ] Resizable window (the board renderer already takes an origin and a square size).

---

## 3. Bot / engine

### Done
- [x] v6 fixes: mate scores, quiescence, king safety, root alpha `[E1]–[E6]`
- [x] v7: iterative deepening plus a time limit `[P1-E1]`
- [x] Transposition table with Zobrist keys `[P1-E1]`, `[P1-R3]`
- [x] Ordering: TT move, MVV-LVA, promotions, killers, history `[P1-E1]`
- [x] Quiescence: evasions when in check, promotions `[P1-E1]`
- [x] Check extension, null-move pruning, LMR, PVS `[P1-E1]`
- [x] Tapered eval with an endgame king table `[P1-E1]`
- [x] Pawn structure, mobility, bishop pair, rooks on open files `[P1-E1]`
- [x] Opening book `[P1-E1]`
- [x] Randomness option `[P1-E1]`
- [x] Cheaper king safety (attack counts come from the mobility loop) `[P1-E1]`

- [x] Measured v7: 100 games against v6 gave +372 ± 86 Elo (82 wins, 15 draws, 3 losses); a gauntlet against Stockfish 19 at limited Elo levels `[C7]`
- [x] First tuning A/B runs: passed-pawn scale 1.5 and mobility scale 1.5 each scored 47/100, not significant, so the defaults stay `[C7]`
- [x] Better time management: stability-based stopping, a hard limit, partial iterations, instant forced moves `[C3]`
- [x] Eval weights can be overridden (`eval_params`, `--a-arg eval.<name>=value`) `[C4]`

### P2 (code organisation)
- [ ] Pull the shared PST and eval code into modules (`engine/eval.py`, `engine/search.py`).
- [ ] Decide what to do with v1–v5. They're kept unchanged as baselines and still have the old eval bugs.
- [ ] Rename the files to something consistent (`v5_quiesence.py` is misspelled).

---

## 3b. Making the bot stronger (roadmap)

**Rule for every item:** make the change in a copy (`v8.py`, or behind an option), then play it against the current best with
`match_manager.py --a v8 --b v7 --games 200+ --workers 12 --openings ../openings/openings.txt`.
Adopt the change only if the SPRT accepts H1, or the Elo is positive with a 95% interval above 0.
Write the result in `measurements/ELO_HISTORY.md`, including failures. The bot runs in pure Python at about 4 000 nodes per second, so speed-ups are worth as much as search tricks: twice the speed is roughly +50 to +70 Elo.

### Testing tools first (P1)
- [ ] `tools/bench.py`: a fixed set of about 30 positions searched to a fixed depth. It prints nodes, time and nodes per second, plus a node-count signature, so any change to the search behaviour is noticed.
- [ ] `tools/epd_test.py`: a tactics suite (for example Win At Chess, 300 positions) at a fixed time per position. It reports the number solved and is a quick check before running long matches.
- [ ] SPRT early stop in the match manager: end the series as soon as H0 or H1 is accepted (saves hours per test). This was in §4 P2 and moves up.
- [ ] `measurements/ELO_HISTORY.md`: one line per tested change (date, change, games, Elo ± margin, kept or rejected). Repeat the Stockfish gauntlet after every kept change.

### Speed (P1, biggest lever in Python)
- [ ] Incremental evaluation: update the material and PST sums in `make_move` / `unmake_move` instead of rescanning 64 squares at every leaf.
- [ ] Profile `calc_moves` / `get_all_valid_moves` again. Generate captures only in quiescence instead of all moves followed by a filter.
- [ ] Staged move generation: try the TT move first and generate the other moves only if it doesn't cause a cutoff.
- [ ] Find out whether the engine runs under PyPy (likely 3 to 5 times faster). If so, document it and make the match tools use it.
- [ ] Long term: a bitboard board for the engine only (Python ints), keeping `board.py` for the GUI.

### Search (P1)
- [ ] Static exchange evaluation (SEE): order captures by it, and in quiescence skip captures that lose material.
- [ ] Delta pruning in quiescence: skip captures that can't bring the score back to alpha.
- [ ] Aspiration windows around the previous iteration's score (re-search on fail).
- [ ] Reverse futility pruning (static null move) at depth 3 and below, and futility pruning of quiet moves at frontier nodes.
- [ ] Late move pruning: at low depth, skip late quiet moves after a fixed number has been tried.
- [ ] A logarithmic LMR table (`r = 0.75 + ln(depth) * ln(move_no) / 2.25`) instead of a fixed reduction, with less reduction for killers and checks.

### Search (P2)
- [ ] Countermove heuristic, continuation history.
- [ ] Mate distance pruning; internal iterative reductions when there's no TT move.
- [ ] TT with a size limit and a replacement scheme that prefers depth (the table is an unbounded dict today).
- [ ] Singular extensions (only once the TT is reliable).
- [ ] Pondering in the GUI: think on the human's time.
- [ ] Lazy SMP over several processes (limited gain in Python, but 16 cores are available).

### Evaluation (P1)
- [ ] **Texel tuning:** collect about 100k quiet positions from self-play PGNs (`measurements/*.pgn`), then tune `eval_params` and the PST values to predict the game results (`tools/texel_tune.py`). This replaces guessing weights one at a time; the hand A/B tests above found nothing significant.
- [ ] Passed pawns: bonus by rank that grows in the endgame, a free path to promotion, distance of each king to the pawn, a rook behind the passer.
- [ ] King safety: weight attackers by piece type (queen > rook > minor), count safe checks, and score the pawn storm.

### Evaluation (P2)
- [ ] Knight outposts, bad bishops, trapped pieces (bishop on a7/h7, rook boxed in by the king), rook on the 7th rank, tempo bonus.
- [ ] Endgame scaling: opposite-coloured bishops, no pawns left (KR v KB and similar), drawish material.
- [ ] Mop-up evaluation (drive the lone king to the edge, bring your own king closer) for K+R v K, K+Q v K and K+B+N v K.
- [ ] KPK knowledge (a small bitbase or rules).
- [ ] Optional Syzygy tablebase probing through `chess.syzygy` for positions with 5 or fewer pieces, if the tables are present.

### Opening (P2)
- [ ] A polyglot `.bin` book through `chess.polyglot`, as an option alongside the built-in book.
- [ ] Book learning: drop book lines that keep losing in the match results.

---

## 4. Match manager (`match_manager.py`)

### Done
- [x] P0 pass `[M1]–[M7]`
- [x] Progress display with ETA `[P1-M2]`
- [x] PGN for each game `[P1-M3]`
- [x] Opening suite file (`openings/openings.txt`) `[P1-M4]`
- [x] Live board view (`--show`) `[P1-M5]`
- [x] CSV and JSON results `[P1-M6]`
- [x] Timing for every move `[P1-M7]`
- [x] Eval logging (`--log-eval`) `[P1-M8]`
- [x] Elo with error margin, and SPRT `[P1-M9]`
- [x] Opening diversity metric `[P1-M9]`
- [x] Replay viewer (`replay.py`) `[P1-M10]`
- [x] Parallel games (`--workers`) `[P1-M11]`

### P2
- [ ] (moved to §3b) SPRT early stop.
- [ ] `_ask()` treats any `TypeError` from `select_move(return_eval=True)` as "this bot doesn't support evals". A real `TypeError` bug inside a bot would be hidden. Check the method's signature instead.
- [ ] A pentanomial (game-pair) model for SPRT, which is more accurate with paired openings.

---

## 5. Stockfish (`stockfish_bot.py`, `bot_vs_stockfish.py`)

### Done
- [x] P0 pass `[S1]–[S4]`
- [x] Strength limiting (`--elo`, `--skill`) `[P1-S1]`
- [x] Series mode, PGN, Elo estimate `[P1-S2]`
- [x] GUI for bot vs Stockfish with a W/D/L tally and Elo estimate (`match_gui.py`) `[MG1]`

- [x] Tested with a real Stockfish 19 binary (`D:\stockfish\stockfish-19\`, outside the repo) through `match_manager.py` and `match_gui.py` `[C1]`, `[C2]`
- [x] Scripted play-test of `match_gui.py` against the real engine `[C6]`

### P1
- [ ] Play-test `match_gui.py` by hand (the user).

### P2
- [ ] Match GUI: an SPRT stop condition; play several games at once (parallel workers) with a grid of small boards.
- [ ] Match GUI: show the engine eval and depth for the current game.
- [ ] Turn the engine into a UCI engine (`uci.py`) so it works with cutechess or lichess-bot.

---

## 5b. Training features (getting better at chess)

- [x] Puzzle trainer: themes, rating, review of missed puzzles `[PZ1]–[PZ5]`
- [x] Opening trainer `[TR2]`; endgame trainer `[TR3]`; middlegame trainer with book PGNs `[TR4]`; game review `[TR5]`
- [ ] Try all the training modes by hand (the user).
- [ ] Openings: mark lines as "my repertoire", and explanations for the rarer openings.
- [ ] Endgames: more positions per stage.
- [ ] Exercises made from the user's books, once they have them.

---

## 6. Repo hygiene

- [x] Untracked `__pycache__` and fixed `.gitignore` `[R1]`; ignore `games/` `[P1-X1]`
- [x] Committed bug-fix pass #1 (`84cd134`)
- [x] Committed the P1 pass
- [ ] Delete the Godot `*.png.import` / `*.wav.import` files.
- [ ] Add `requirements.txt` (`pygame`, `python-chess`, `pytest`).
- [ ] Add a `README.md` (the "How to run" section of `PROJECT_STATE.md` can be the starting point).
- [ ] Rename `miscellenous/` to `docs/`. `tasks.txt` is now fully covered by section 4.
- [ ] A package layout (`src/chess_game/{engine,gui,bots,tools}`) with proper imports.
- [ ] Turn `perft_test.py` into a CLI tool (FEN and depth arguments).

---

## Suggested next steps
0. Try the training modes by hand (§5b).
1. Play a few games on the new UI by hand and report anything that feels wrong.
2. Bot testing tools (§3b): `bench.py`, the tactics suite, SPRT early stop.
3. Speed: incremental eval and captures-only generation in quiescence. Then SEE, delta pruning and aspiration windows, each measured as described in §3b.
4. Texel tuning of the eval weights.
5. Repo hygiene: README, `requirements.txt`, the `.import` files.
