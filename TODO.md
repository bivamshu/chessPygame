# chessPygame: TODO

This is the task list. Add new tasks as they come up and tick them off when done. Every completed item must also get an entry in [`CHANGELOG.md`](CHANGELOG.md). [`PROJECT_STATE.md`](PROJECT_STATE.md) gives the overall picture.

**Priority:** **P0** = broken or wrong, **P1** = important, **P2** = nice to have.
**IDs** in brackets, such as `[B1]` or `[P1-R1]`, refer to entries in `CHANGELOG.md`.

_Last updated: 2026-12-12, after the P1 pass. All P0 items and all P1 items are done, except the real-Stockfish test, which needs a Stockfish binary._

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

### P1 (new)
- [ ] **Play-test the GUI by hand.** The P1 pass was tested only headless (SDL dummy driver); nobody has looked at the layout or clicked through it.
- [ ] Undo doesn't give back the clock time used.

### P2
- [ ] Load a PGN or FEN, and copy or paste FEN.
- [ ] Show an eval bar or the bot's eval score (`DEBUG` shows depth, score and nodes).
- [ ] The first bot move of a session waits about 1–2 s while the worker process starts and builds the book. Start the worker when a game begins.
- [ ] Premoves, move sounds for check and castling, animations.
- [ ] Optional pawn auto-queen setting.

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

### P1 (new)
- [ ] Measure v7 properly: a 100+ game series against v6 using `--openings` and `--workers`, plus a limited Stockfish once one is available. Tune the eval weights from the results.
- [ ] Better time management: use more time when the best move changes between iterations, and less when it's stable.

### P2
- [ ] Aspiration windows; static exchange evaluation (SEE) for capture ordering and pruning; futility pruning.
- [ ] Pull the shared PST and eval code into modules (`engine/eval.py`, `engine/search.py`).
- [ ] Decide what to do with v1–v5. They're kept unchanged as baselines and still have the old eval bugs.
- [ ] Rename the files to something consistent (`v5_quiesence.py` is misspelled).
- [ ] A bigger opening book, or polyglot `.bin` support.
- [ ] Endgame knowledge: KPK, mop-up evaluation (drive the enemy king to the edge in K+R v K and similar).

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
- [ ] SPRT early stop: end the series as soon as H0 or H1 is accepted.
- [ ] `_ask()` treats any `TypeError` from `select_move(return_eval=True)` as "this bot doesn't support evals". A real `TypeError` bug inside a bot would be hidden. Check the method's signature instead.
- [ ] A pentanomial (game-pair) model for SPRT, which is more accurate with paired openings.

---

## 5. Stockfish (`stockfish_bot.py`, `bot_vs_stockfish.py`)

### Done
- [x] P0 pass `[S1]–[S4]`
- [x] Strength limiting (`--elo`, `--skill`) `[P1-S1]`
- [x] Series mode, PGN, Elo estimate `[P1-S2]`

### P1 (open)
- [ ] **Test with a real Stockfish binary.** None is installed on this machine; it's tested only with `tests/fake_uci_engine.py`. Download Stockfish, set `STOCKFISH_PATH`, then run `python src/bot_vs_stockfish.py --games 2 --elo 1350`.

### P2
- [ ] Turn the engine into a UCI engine (`uci.py`) so it works with cutechess or lichess-bot.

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
1. Play-test the GUI by hand.
2. Install Stockfish and run the real-engine test; measure v7 (section 3, P1).
3. Repo hygiene: README, `requirements.txt`, the `.import` files.
4. Engine tuning, guided by match results.
