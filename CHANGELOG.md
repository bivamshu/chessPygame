# Changelog

Every change to the project is recorded here, newest first. Each entry says what was wrong, why, what was changed, which files were touched, and how the change was checked.

Related documents: [`PROJECT_STATE.md`](PROJECT_STATE.md) (what exists and what remains) and [`TODO.md`](TODO.md) (task list).

---

## 2026-12-27: Training hub: openings, endgames, middlegame, game review

The puzzle trainer covered tactics only. The home screen's Puzzles button is now **Training**, with five modes.

**How to verify:**
- `python -m pytest tests` (104 tests).
- `python tools/gui_playtest.py --headless --stockfish <exe>`; `--part main|training|match` runs one part, so the parts can run side by side.
- `python tools/check_endgames.py --stockfish <exe>` (tablebase check, needs internet) and the same with `--play`.

- **TR1. Shared base** (`src/training.py`, `src/engine.py`, `src/progress.py`): a `Mode` class with board, automatic moves, scrolling lists and text; the hub; Stockfish in a background thread (found through `STOCKFISH_PATH`, the match GUI's saved path, or PATH); progress in `progress/training.sqlite`.
- **TR2. Opening trainer** (`src/opening_mode.py`, `src/openings.py`, `openings/openings.tsv`): 3,865 named lines in 149 openings from the Lichess opening set (CC0), searchable, for either side. A new line is shown with arrows, then asked from memory; it returns after 1, 3, 7, 14, 30 and 60 days. Short explanations for the main openings.
- **TR3. Endgame trainer** (`src/endgame_mode.py`, `src/endgames.py`): 33 positions in 6 stages, each with a goal and a lesson. Stockfish defends and spots the move that throws the result away. In drawn positions it picks lines that avoid repeating and keep material. Without Stockfish the built-in bot defends and slips are not spotted.
- **TR4. Middlegame** (`src/strategy_mode.py`, `src/structures.py`, `strategy/master_games.pgn`): guess the move in 112 master games (Lichess broadcasts, CC BY-SA 4.0), scored by comparing with the game move; PGN files in `books/` (ignored by git) work too, with their comments; 12 pawn structures with plans for both sides, played out against the computer.
- **TR5. Game review** (`src/review_mode.py`): accuracy, a graph of winning chances, mistakes with the better move, from a saved game or "Find mistakes" on the result card. The player's mistakes and blunders can be added to the puzzle review queue; any nearly equal move is accepted there.
- **TR6. `main.py`:** games can start from a position (Rematch and `R` repeat it, and the PGN keeps it); disabled green buttons have readable text.
- **TR7. Checks:** all endgames were checked with the Lichess tablebase, or Stockfish for the one with 8 pieces. This caught several wrong or trivial draft positions. Stockfish also passed every position in the real trainer.

---

## 2026-12-26: Puzzle trainer

First step of turning the app into a training tool. The app could play games but had nothing to practise tactics with.

**How to verify:**
- Run `python src/main.py` and click **Puzzles**.
- `python -m pytest tests` gives 92 passed; `python tools/gui_playtest.py --headless` passes, including the new puzzle steps.

- **PZ1. Puzzle library** (`tools/import_puzzles.py`, `puzzles/puzzles.sqlite`, 18 MB):
  - 71,235 puzzles, rated 399 to 2975, sampled from the 6.2 million in the Lichess puzzle database (CC0, https://database.lichess.org/#puzzles);
  - only puzzles with rating deviation up to 90, popularity of 85 or more and at least 500 plays, sampled over 100-point rating bands and 30 themes;
  - every solution was checked for legality with python-chess.
- **PZ2. Progress** (`src/puzzles.py`): a puzzle rating (Elo, starts at 1000 or a chosen value, changes quickly at first), success rate per theme, and a review queue. A missed puzzle comes back after 1, 3, 7 and 21 days; missing it again starts over. Reviews don't change the rating. Stored in `progress/training.sqlite`, which is user data and ignored by git.
- **PZ3. Puzzle screens** (`src/puzzle_mode.py`): a menu with 30 themes, Mixed and Review, and three difficulty levels; solving on the normal board with hints, show solution and try again. Only the first try counts, a hint or the solution counts as a miss, and any checkmate is accepted. The themes of a puzzle are shown only once it is over.
- **PZ4. `main.py`:** a Puzzles button on the home screen; `apply_move` split from `do_move` and `draw_board` from `draw_board_area`, so puzzles share the board, input and animation code.
- **PZ5. Tests:** `tests/test_puzzles.py` (10 tests) and puzzle steps in `tools/gui_playtest.py`, which use a temporary progress file.

---

## 2026-12-12: New UI in the style of modern chess sites

The layout and interaction follow modern online chess sites in general. It uses no other site's name, logo, piece art or exact colours; the pieces are the project's own.

**How to verify:**
- Run `python src/main.py` to try it.
- Run `python tools/gui_playtest.py` to watch the scripted play-test.
- `python -m pytest tests` gives 49 passed.

- **UI1. New window layout** (`main.py`, 1280×856):
  - the board has 90 px squares;
  - a **player bar** above and below the board shows an avatar (the side's king), the name ("You" / "Computer (level)" / White / Black), a "thinking…" indicator, the captured pieces grouped by type, the material lead, and a clock that lights up for the side to move and turns red under 20 s;
  - a dark sidebar replaces the old 320 px panel.
- **UI2. Board renderer rewritten** (`game.py`):
  - the board can be drawn anywhere at any size (`Game(origin, sq)`; the match GUI and replay viewer keep the old defaults);
  - legal-move **dots** (rings on captures), with promotion squares shown once;
  - a tinted selected square, a translucent last-move highlight, a red radial **check glow**;
  - coordinates inside the edge squares;
  - a white frame on the square under a dragged piece;
  - **right-click marks** and **right-drag arrows**; doing the same again removes them, and a left click or a move clears them;
  - a smooth **slide animation** for bot moves and click-to-move moves (120 ms, ease-out); the bot waits for it to finish;
  - a framed promotion column that dims the board behind it.
- **UI3. Evaluation bar:**
  - a short v7 search (depth 6, 0.5 s) runs in its *own* process after every move, so it never takes CPU time from the bot's search or the board;
  - the bar shows the score in pawns, or M<n> for a forced mate, and the result once the game is over;
  - it can be switched off on the home screen or with **E**.
- **UI4. Move list and review:**
  - the move list is in two columns with alternating row shading and highlights the current move;
  - clicking a move, the |< < > >| buttons, or the arrow keys / Home / End show earlier positions (from a cached copy of the board);
  - the board is locked while reviewing and a banner says so; clicking the board returns to the live game;
  - the clocks don't show as active while reviewing.
- **UI5. Result card:**
  - "You Won!" / "You Lost" / "Draw" / "White Won", with the reason;
  - buttons: Rematch, New Game, Review, Save PGN, and a close (x) button;
  - clicking the card itself does nothing; clicking the board beside it closes it.
- **UI6. Home screen:**
  - vs Computer or vs Friend;
  - level cards with descriptions, including a new **Max** level (up to 10 s per move);
  - "I play as" with king icons (White / Random / Black);
  - 6 time controls (No limit, 1 min, 3|2, 5 min, 10 min, 15|10);
  - the eval-bar checkbox and a large Play button;
  - a preview board that faces the chosen colour.
  - Action buttons are disabled when they can't be used (Undo with no moves, Resign after the game has ended).
- **UI7. Tests and fixes:**
  - `tools/gui_playtest.py` now also checks that clicking the result card doesn't close it, review mode (first/next, board locked, return on click), and arrows and marks;
  - in the match GUI, the "Elo difference" text was shortened so it no longer runs out of the panel.

---

## 2026-12-12: P1 completion pass

**How to verify:**
- Run `python -m pytest tests` from the repo root. All 48 tests pass.
- Run `python tools/gui_playtest.py --stockfish <exe>` to watch the scripted play-test.

### Stockfish installed and tested (TODO §5 P1)
- **C1. Installed Stockfish 19** (official release `sf_19`, `stockfish-windows-x86-64-universal.zip` from github.com/official-stockfish/Stockfish). It's at `D:\stockfish\stockfish-19\stockfish-windows-x86-64-universal.exe`, **outside the repository**, next to its licence (`Copying.txt`, GPLv3). It reports `id name Stockfish 19`, with UCI_Elo from 1320 to 3190.
- **C2. Real-engine tests:**
  - `match_manager.py --a v7 --b stockfish --b-arg elo=1320` played 2 games with no errors (v7 won both).
  - The match GUI played 2 games against Stockfish 19 at Elo 1320 through its real event loop (see C6).
  - Strength measurements are in C7.

### Engine v7: time management (TODO §3 P1)
- **C3. Better time management in `select_move`:**
  - `time_limit` is now a *target*. Before starting each new iteration, `_should_stop` compares the time used with a fraction of the target:
    - 0.5 by default;
    - 0.4 when the best move has been the same for 2 iterations, and 0.3 after 3;
    - 0.75 right after the best move changes, since the position needs a deeper look.
  - New optional **hard limit `max_time`**, which defaults to `time_limit`. The game GUI sets it to `min(2.5 × target, remaining / 10)` when playing with a clock.
  - **Unfinished iterations are used:** if time runs out mid-iteration, the best root move found so far in that iteration is played. That move has been fully searched, and the previous best is always searched first.
  - **Forced moves are instant:** when there's only one legal move, it's played without searching.
  - `last_info` now also reports `best_move_changes`, `partial_iteration_used` and `forced`.
  - `bot_worker.py` passes `max_time` through to the bot.
- **C4. Adjustable evaluation weights:**
  - new `IntelligentBot(..., eval_params={...})` and `DEFAULT_EVAL_PARAMS`, covering 13 weights: the pawn-structure penalties, bishop pair, rook files, mobility and passed-pawn scales, and the king-safety terms;
  - the match manager command line accepts `--a-arg eval.<name>=value`, and new `--a-name` / `--b-name` options let v7 play a v7 variant.

### GUI (TODO §2 P1)
- **C5. Undo gives back clock time:** `main.py` records both clocks at the start of every turn (`clock_history`). Undo restores the clocks to the start of the turn it returns to.
- **C6. Play-tested** with the new `tools/gui_playtest.py`. It feeds real mouse and keyboard events into the *unmodified* main loops of `main.py` and `match_gui.py`, checks the results and saves screenshots.
  - **Game GUI checks:**
    - menu choices: vs bot, black, easy, 3+2;
    - the board flips and the bot opens;
    - click-to-move and drag;
    - Undo takes back 2 plies; Flip; Save; Resign gives 1-0;
    - the overlay can be dismissed;
    - castling by drag;
    - the promotion picker, with underpromotion to a rook giving check (`bxa8=R+`);
    - the check marker; Fool's mate; theme change.
  - **Match GUI checks** (real Stockfish 19): typing the path into the field, Start, live moves, and a 2-game match tallied (+1 −1).
  - **Display problems found from the screenshots and fixed:**
    - captured-piece icons wrapped onto a second row that spilled out of the player box; they're now smaller (22 px) on a single 15 px-pitch row;
    - the match GUI printed "Elo -0"; it now prints +0;
    - saved-file paths were cut off; it now shows the file names only.
  - The play-test writes its screenshots and saved games to its own output folder (default `playtest_screens/`), never to `games/`.

### Measuring v7 (TODO §3 P1)
- **C7. Results.** The logs, PGNs and CSVs are in `measurements/`.

  | Series | Games | Result for v7 | Elo |
  |---|---|---|---|
  | v7 vs v6, depth 3, 12 workers, 6-ply random openings | 100 | +82 =15 −3 (89.5%) | **+372 ± 86**, SPRT H1 accepted |
  | v7 vs Stockfish 19, UCI_Elo 1320 | 40 | +33 =2 −5 (85%) | +301 ± 143 |
  | v7 vs Stockfish 19, UCI_Elo 1600 | 40 | +14 =8 −18 (45%) | −35 ± 97 |
  | v7 vs Stockfish 19, UCI_Elo 1900 | 40 | +11 =8 −21 (37.5%) | −89 ± 99 |
  | v7 with passed_pawn_scale 1.5 vs v7, depth 3 | 100 | +42 =10 −48 (47%) | −21 ± 65, not significant |
  | v7 with mobility_scale 1.5 vs v7, depth 3 | 100 | +38 =18 −44 (47%) | −21 ± 62, not significant |

  - **Stockfish settings:** v7 at 1 s per move; Stockfish at 0.1 s per move; 25-position opening suite with colours swapped; 8 workers.
  - **Estimate:** v7 is roughly 1600–1800 on Stockfish's UCI_Elo scale. That scale isn't calibrated for 0.1 s moves, and the three levels don't agree within their margins, so this is a rough figure.
  - **Tuning:** neither weight change helped, so the defaults stay. Picking weights one at a time is too coarse; Texel tuning is now on the roadmap (TODO §3b).
- **C8. Bot roadmap added to `TODO.md` (§3b):**
  - a measurement rule for every change;
  - testing tools first: bench, tactics suite, SPRT early stop, Elo history;
  - then speed, search, evaluation (Texel tuning first), endgame and opening tasks, split into P1 and P2.

---

## 2026-12-12: Match GUI (bot vs Stockfish)

**How to verify:**
- Run `python -m pytest tests` from the repo root. All 44 tests pass.
- Run `python src/match_gui.py` to start the window.

- **MG1. New `src/match_gui.py`:** a pygame window that plays a bot against Stockfish and counts the bot's wins, draws and losses.
  - **Setup screen:**
    - choose the bot (**v7, the best bot, is the default**; v6, v4 and random are also available) and its search depth and time per move;
    - choose the Stockfish executable by typing the path, pasting it with Ctrl+V, using **Browse...** (a native file dialog), or setting `STOCKFISH_PATH`; a found / not found indicator shows below the field;
    - set Stockfish's strength (full strength, a UCI_Elo limit from 1320 to 3190, or Skill Level 0–20) and its time per move;
    - set the number of games (colours alternate every game);
    - choose the openings: the 25-position suite or random 4-ply openings.
  - **The settings are remembered** in `match_gui_settings.json`, which is git-ignored because it holds a local path.
  - **Match screen:**
    - a live board, flipped so the bot is always at the bottom;
    - a progress bar with elapsed time and ETA;
    - large **WINS / DRAWS / LOSSES** counters from the bot's point of view;
    - the score, the Elo difference against the engine with a 95% margin, and an **estimated bot Elo** when Stockfish's Elo is limited;
    - the current game;
    - a results list showing each game's outcome, the bot's colour, the reason and the number of plies;
    - Stop match, then New match / Run again.
  - **Engine:** games run in a separate process (`match_worker`, using `play_single_game` from the match manager) and send moves and results back through a queue, so the window stays responsive. Stop terminates the process.
  - **Saving:** finished or stopped matches are saved to `games/` as PGN and CSV (`<bot>_vs_stockfish_<timestamp>`).
  - *Verified:*
    - a headless smoke test ran 4 games against the fake UCI engine, streaming 133 live moves, then the result counts, saved files, the missing-path check and Stop;
    - screenshots of both screens checked for layout (long termination reasons were then truncated so they fit the panel);
    - a new pytest, `test_match_gui_runs_series_against_engine`.
  - *Not verified:* a match against a real Stockfish, which isn't installed on this machine.

- **MG2. Fix: saving crashed when the save folder was on a different drive.** `os.path.relpath` raises `ValueError` on Windows when the two paths are on different drives. The new test found it in the match GUI, and the same code was in the game's Save button (`main.py`). Both now fall back to the absolute path.

---

## 2026-12-12: P1 pass (all P1 items from `TODO.md`)

**How to verify:**
- Run `python -m pytest tests` from the repo root. All 43 tests pass in about 10 s.
- Run `python src/perft_test.py` from the repo root. Depth 5 now matches the published count: 4 865 609.

### Rules engine: `src/board.py`, `src/move.py`, `src/square.py`

- **P1-R1. Underpromotion.**
  - `Move` has a new `promotion` field: None, `'queen'`, `'rook'`, `'bishop'` or `'knight'`.
  - Move generation now produces all four promotion moves.
  - `make_move` creates the chosen piece. The default is a queen, so callers that build moves without a promotion still work.
  - `Move` gains `__hash__`, `uci()` and `__repr__`. Equality now also compares the promotion piece.
  - `Square` gains `__hash__` and an `isinstance` check in `__eq__`. The duplicate `ALPHACOLS` was removed.
  - *Verified:* perft matches the published numbers for position 4 (6 / 264 / 9 467, depth 1–3) and position 5 (44 / 1 486, depth 1–2), counting all four promotion pieces. The python-chess comparisons in the tests now include underpromotions.

- **P1-R2. Draw rules.** `game_result(color)` now also returns `'insufficient material'`, `'fifty-move rule'` and `'threefold repetition'`.
  - **Insufficient material:** K v K, K + one minor piece v K, or kings plus bishops that all stand on the same square colour.
  - **Fifty-move rule:** `halfmove_clock >= 100`. Checkmate on the 100th half-move still counts as checkmate.
  - **Repetition:** counted with Zobrist keys (see R3), looking back only since the last capture or pawn move.

- **P1-R3. Zobrist hashing.**
  - `piece_hash` is updated incrementally through a new `_put()` helper, which all of make/unmake now uses.
  - `position_key()` combines the piece placement, the side to move, the castling rights and the en passant file. The en passant file counts only when a capture is actually possible, as FIDE's repetition rule requires.
  - `next_turn()` adds the new position's key to `key_history`, and `prev_turn()` removes it.
  - New `repetition_count()`.
  - Used for: threefold repetition, the engine's transposition table, and draw detection inside the search.

- **P1-R4. Null move for the engine:** new `make_null_move()` / `unmake_null_move()`.

- **P1-R5. Faster move generation.** These were TODO P2 items, done now because the new engine needed the speed.
  - **King squares are tracked** (`king_pos`, kept up to date by `_put`), so `find_king` no longer scans the board.
  - **Precomputed attack tables:** `KNIGHT_TARGETS`, `KING_TARGETS`, `DIAG_RAYS` and `ORTH_RAYS` are built once per square, and `square_attacked` uses them.
  - **Pin detection:** a new `pinned_squares(color)`. When the king isn't in check, `get_all_valid_moves` skips the make → in_check → unmake test for pieces that aren't pinned. King moves, en passant and every move while in check are still fully verified.
  - *Result:* perft depth 5 runs in 63 s, and engine search is about 5× faster.

### Notation: new `src/notation.py`

- **P1-N1.** New functions:
  - `san()`: standard algebraic notation, including disambiguation, castling, promotion, and `+`/`#`;
  - `find_move()` (from UCI) and `move_from_coords()`;
  - `pgn()`: export with FEN set-up support;
  - `result_string()`.
- *Verified:* SAN matches python-chess on 8 random 100-ply games, and the PGN output is read back by `chess.pgn` with no errors.

### Engine: new `src/v7.py`, new `src/book.py`

- **P1-E1. New bot v7.** v6 is kept unchanged as the baseline. v7 adds:
  - **Search:**
    - iterative deepening with a `time_limit`, stopping safely mid-iteration;
    - principal variation search;
    - a transposition table on the Zobrist keys, with mate scores adjusted by ply and a size cap;
    - check extension;
    - null-move pruning (R = 2; not used in check or without pieces);
    - late move reductions (quiet moves from the 5th on, depth ≥ 3);
    - draw scores for repetition and the fifty-move rule inside the search.
  - **Quiescence:** searches captures and queen promotions. When in check it searches every evasion and can detect mate. Capped at 6 plies.
  - **Move ordering:** the transposition-table move first, then MVV-LVA captures, promotions, two killer moves per ply, and the history heuristic.
  - **Evaluation:** tapered by material phase between middlegame and endgame. Terms:
    - separate endgame tables for pawns and the king;
    - doubled and isolated pawns;
    - passed pawns, with a bonus that grows with rank;
    - bishop pair;
    - mobility (pseudo-legal moves of N/B/R/Q);
    - rooks on open and semi-open files;
    - king safety in the middlegame only: pawn shield, open files, and enemy attacks on the king zone. The attacks are counted in the same loop as mobility, which removed 16 `square_attacked` calls from every evaluation.
  - **Opening book:** `book.py` has 25 hand-written lines (Ruy Lopez, Italian, Sicilian, French, Caro-Kann, QGD, Slav, Indian defences, English, Réti) covering 161 positions. Lookups use the position key, so transpositions are found.
  - **Randomness:** an optional `randomness` setting (in centipawns) picks randomly among root moves within that margin of the best.
- *Verified:*
  - Finds mate in 1, scholar's mate and the free queen, and plays the mate instead of stalemating.
  - The evaluation is colour-symmetric (tested on a mirrored position).
  - The time limit holds.
  - In a depth-3 match against v6 (6 games, paired random openings), **v7 won 5–1**, all by checkmate. That's too few games for a reliable Elo figure; it's on the TODO list.

### GUI: `src/main.py` (rewritten), `src/game.py` (rewritten), `src/const.py`, `src/textures.py`, new `src/bot_worker.py`

- **P1-G1. Setup menu:** choose the mode (PvP or vs bot), your colour (White, Black or Random), the difficulty (Easy, Medium or Hard; see the presets in `main.py`) and the time control (none, 3+2, 5+0 or 10+5).
- **P1-G2. Board flipping:** the board flips automatically when you play black, and `F` or the Flip button flips it any time. All drawing and mouse mapping go through `Game.to_screen` / `from_screen`.
- **P1-G3. Promotion picker:** a 4-piece selector at the promotion square; Esc or clicking elsewhere cancels.
- **P1-G4. Check indicator:** a red circle under the king in check, plus "check!" in the status line.
- **P1-G5. Undo:** `U`, `Ctrl+Z` or the Undo button. Against the bot it takes back the bot's reply and your move; while the bot is thinking it takes back your last move. Any running search is cancelled.
- **P1-G6. Click-to-move:** click a piece, then click its target. Dragging still works.
- **P1-G7. Side panel** (the window is now 1120 × 800):
  - player boxes with clocks, captured pieces and the material lead;
  - a status line;
  - a SAN move list;
  - buttons: Undo, Flip, Save (PGN to `games/`), Resign, Menu.
- **P1-G8. Clocks:** the side to move's clock runs, with the increment added after each move. Running out of time loses, or draws if the opponent can't possibly mate. Against a clock, the bot's thinking time is the smaller of its preset limit and `remaining/30 + 0.7·increment`.
- **P1-G9. The bot runs in a separate process** (`bot_worker.BotProcess`, one persistent worker that keeps its transposition table between moves), so Python's GIL no longer slows the window down. Undo and new games terminate a running search.
- **P1-G10. Bot errors are shown instead of looped:** a "no move" or crash shows "Bot error: …" in the status line and doesn't restart the search.
- **Other changes:**
  - draw results are shown, e.g. "Draw - threefold repetition";
  - the overlay can be dismissed to view the final position;
  - the FEN debug prints are now behind `const.DEBUG` (a TODO P2 item);
  - new `textures.load_scaled()` for the small captured-piece icons.
- *Verified:* a headless smoke test (SDL dummy drivers) covered the bot playing white with the board flipped, the clock with increment, click-to-move, undo, castling by drag, underpromotion through the picker, saving a PGN, checkmate, threefold repetition and the home screen.

### Match manager: `src/match_manager.py` (rewritten), new `src/stats.py`, `src/random_bot.py`, `src/test_match.py`

- **P1-M1. Command line:** `--a/--b` (v1–v7, random, stockfish), `--a-arg/--b-arg key=value`, `--games`, `--depth`, `--max-moves`, `--opening-plies`, `--openings`, `--seed`, `--workers`, `--show`, `--log-eval`, `--pgn`, `--csv`, `--json`.
- **P1-M2. Progress:** each finished game prints a line with the percentage done, the running W/D/L, the elapsed time and an ETA.
- **P1-M3. PGN for every game** (SAN, with FEN headers when the game starts from a set-up position).
- **P1-M4. Opening suite:** `--openings FILE` takes one FEN or EPD per line. `openings/openings.txt` holds 25 positions taken from the book lines at 8 plies. Without a file, each pair of games starts from a seeded random opening.
- **P1-M5. Live view:** `--show` opens a pygame window that follows the game being played.
- **P1-M6. Results to CSV** (one row per game) **and JSON** (summary plus full game records).
- **P1-M7. Timing:** each move is timed, and the summary shows the average time per move for each bot.
- **P1-M8. Eval logging:** `--log-eval` stores each bot's eval per move in the JSON. Bots without `return_eval` are handled.
- **P1-M9. Statistics** (`stats.py`):
  - Elo difference with a 95% margin;
  - SPRT log-likelihood ratio with an accept/continue decision (H0 = 0 Elo, H1 = +10 Elo, α = β = 0.05);
  - opening diversity: distinct first-10-ply sequences.
- **P1-M10. Replay viewer:** new `src/replay.py` plays back any PGN (from the GUI or the match manager). Arrow keys step through moves and games, `F` flips the board.
- **P1-M11. Parallel games:** `--workers N` (ProcessPoolExecutor). Each game is a plain task dict handled by the top-level `play_single_game`.
- **Other changes:**
  - `RandomBot` now accepts `depth` / `return_eval`, so it can be used in series;
  - `test_match.py` now runs v7 vs v6.

### Stockfish: new `src/stockfish_bot.py`, `src/bot_vs_stockfish.py` (rewritten), new `tests/fake_uci_engine.py`

- **P1-S1. Strength limiting:** `StockfishBot` wraps any UCI engine with the bot interface. Options are `elo` (UCI_LimitStrength + UCI_Elo), `skill` (Skill Level), `movetime` and `engine_depth`.
- **P1-S2. Series mode:** `bot_vs_stockfish.py` runs a MatchManager series with alternating colours. It accepts `--games`, `--elo`, `--skill`, `--workers`, `--pgn`, `--csv` and `--json`, and prints an Elo estimate when `--elo` is given.
- **Not done:** testing against a real Stockfish binary. Stockfish isn't installed here, so the integration is tested with `tests/fake_uci_engine.py`, a UCI engine that plays random legal moves and declares the same options.

### Tests

- **P1-T1.** `tests/test_rules.py` (+11 tests):
  - perft for positions 4 and 5;
  - full-promotion comparison against python-chess;
  - Zobrist hash consistency;
  - underpromotion;
  - insufficient material, the fifty-move rule and threefold repetition;
  - transposition keys;
  - SAN against python-chess.
- **P1-T2.** New `tests/test_tools.py` (13 tests):
  - v7 tactics, time limit and eval symmetry;
  - the opening book;
  - Elo, SPRT and diversity calculations;
  - a PGN round trip;
  - the match manager with the fake engine (PGN/CSV/JSON output);
  - the match manager with an openings file and 2 workers.

### Repo

- **P1-X1.** `.gitignore` now lists `games/` (saved games). Added the `openings/` folder.

---

## 2026-12-12: Bug-fix pass #1

**How to verify the whole pass:**
- Run `python -m pytest tests` from the repo root. All 19 tests pass in about 6 s.
- Run `python src/perft_test.py` from the repo root. The counts are 20 / 400 / 8902 / 197281.

### Documentation
- **D1. Added `TODO.md`:** the prioritised task list from the first code review.
- **D2. Added `PROJECT_STATE.md`:** a description of what is implemented, the known bugs, and what remains.
- **D3. Added `CHANGELOG.md`** (this file).

### Rules engine: `src/board.py` (rewritten), `src/piece.py`

- **B1. Castling in the GUI didn't move the rook.**
  - *Cause:* `Board.move()` used `King.left_rook` / `right_rook`, which were never set.
  - *Fix:* `Board.move()` is now a thin wrapper around `make_move()`, so the GUI and the bots share one move implementation. `make_move()` moves the rook, and it now also sets `rook.moved` (and restores it on undo).
  - *Also changed:* `King.left_rook` / `right_rook` were removed from `piece.py`.

- **B2. Castling out of check, through check, or with the wrong pieces was allowed.**
  - *Cause:* only the king's destination square was checked.
  - *Fix:* castling now requires all of the following:
    - the king is not in check;
    - the squares the king crosses and lands on (f/g or d/c) are not attacked;
    - the king is on e1/e8, and the rook is the **same colour** and on its corner;
    - neither piece has moved.
  - *Also changed:* the old trick of storing the rook's move with `rook.add_move()` was removed.

- **B3. En passant wasn't tracked by `make_move`/`unmake_move`, so search and perft ignored it.**
  - *Cause:* the state was a per-pawn `en_passant` flag that only the GUI updated (`set_true_en_passant`).
  - *Fix:* there is now one board-level `ep_square`. `make_move` sets it after a double push and clears it otherwise, and it is saved and restored in the move history. `Pawn.en_passant` and `Board.set_true_en_passant()` were removed.

- **B4. Two separate turn trackers.**
  - *Cause:* `Game.next_player` and `Board.next_player` were independent, and the GUI only flipped `Game`'s.
  - *Fix:* `Game.next_player` is now a read-only property that returns `board.next_player`, and `Game.next_turn()` calls `board.next_turn()` (`src/game.py`).

- **B5. `fen()` was wrong.**
  - *Causes:*
    - it crashed before the first move (`last_piece` wasn't set in `__init__`);
    - the halfmove clock was always `0`;
    - the fullmove number came from the count of cached moves;
    - the side to move was worked out from the last piece moved;
    - castling rights didn't check the rook's colour.
  - *Fix:* `fen()` now uses `next_player`, the tracked `halfmove_clock`, the new `fullmove_number`, `ep_square` and the new `castling_rights()`. FEN round-trips are tested on 6 positions.

- **B6. `load_fen()` produced illegal positions.**
  - *Causes:*
    - every loaded pawn had `moved=False`, so it could double-push from any rank;
    - kings and rooks away from their home squares kept castling rights;
    - the halfmove and fullmove fields were ignored.
  - *Fix:*
    - Double pushes are now decided by rank (row 6 for white, row 1 for black), not by the `moved` flag.
    - Every king and rook loaded from a FEN starts as "moved". Only the pairs named in the castling field get their rights back.
    - The halfmove and fullmove fields are parsed, and the en passant field sets `ep_square`.

- **B7. `unmake_move()` after a promotion created a new `Pawn` object.**
  - *Fix:* the history now stores the original pawn and the promoted queen separately. Undo puts the original pawn object back.

- **B8. `in_check()` was slow and had side effects.**
  - *Cause:* it generated every enemy move with `calc_moves`, which overwrote the cached `moves` lists of the enemy pieces.
  - *Fix:* a new `square_attacked(row, col, by_color)` looks outward from the square (pawn, knight, king and sliding-piece rays). `in_check()` uses it and has no side effects.
  - *Result:* perft at depth 3 dropped from 1.3 s to 0.36 s, and depth 4 now takes about 4.7 s.

- **B9. Parameter name `bool` shadowed the built-in.**
  - *Fix:* `calc_moves(..., bool=True)` was renamed `calc_moves(..., check_legal=True)`, and its only caller (`main.py`) was updated.

- **B10. Other `board.py` changes:**
  - **New `game_result(color)`.** It returns `None`, `('checkmate', winner)` or `('stalemate', None)`. Both the GUI and the match manager now use it.
  - **New `is_stalemate(color)`.**
  - **Sound playback moved out of `Board`.** `Board` no longer imports `Sound`, so the rules engine doesn't depend on pygame's audio.
  - **Removed `check_promotion()`.**

### GUI: `src/main.py` (rewritten), `src/game.py`, `src/dragger.py`, `src/const.py`, `src/config.py`, `src/piece.py`, new `src/textures.py`

- **G1. The window froze while the bot was thinking.**
  - *Fix:* a new `BotWorker` runs `select_move` on a background thread, on a `deepcopy` of the board. The board being drawn is never changed mid-search. The result comes back as coordinates and is checked against the real board before it is played.
  - *Also added:* a "Bot is thinking..." label, and human input is blocked while the bot thinks.
  - *Stale results:* a counter (`generation`) is bumped on reset, so a result that arrives after a reset is thrown away.

- **G2. The game ended silently.** Checkmate and stalemate only printed to the console and jumped to the menu.
  - *Fix:* a result overlay now shows "Checkmate - White wins" or "Stalemate - Draw". Clicking returns to the menu, and `R` plays again.

- **G3. Game over wasn't checked after the bot's move.**
  - *Fix:* a shared `after_move()` (sound, turn switch, FEN print, result check) runs after both human and bot moves.

- **G4. Clicking or releasing outside the board could index out of range.**
  - *Fix:* both are now bounds-checked; a drop off the board just cancels the drag.

- **G5. The bot module and bot object were created every frame.**
  - *Fix:* they are now created once per bot move, inside `BotWorker`.

- **G6. Piece images were loaded from disk every frame**, which made the window stutter at about 6 fps while the bot thread was busy.
  - *Fix:* the new `textures.load_texture()` caches each image with `lru_cache`, and `game.py` and `dragger.py` use it.
  - *Result:* the window holds about 49 fps during a search.

- **G7. Asset paths were relative to the working directory**, so the game crashed unless launched from the repo root.
  - *Fix:* the new `const.ASSETS_DIR` is an absolute path, used in `piece.py` and `config.py`.

- **G8. `main.py` started the game at import time.**
  - *Fix:* that code is now inside `if __name__ == '__main__':`.

- **G9. Game states renamed:** `'game'` became `'pvp'`, and `'random_bot'` became `'bot'` (it runs v6, not the random bot). `BOT_COLOR` and `BOT_DEPTH` are now constants at the top of `main.py`.

- **Verified:** a headless smoke test (SDL dummy drivers) covered three cases:
  - the bot replies on its own thread while frames keep rendering;
  - Fool's mate shows the result overlay;
  - castling through `Board.move` puts the rook on f1.

### Engine: `src/v6.py` (search rewritten)

- **E1. Checkmate and stalemate weren't scored.**
  - *Cause:* `minimax` returned the material eval for both.
  - *Fix:* the search returns `-(MATE_SCORE - ply)` when the side to move is mated (so faster mates score higher) and `0` for stalemate. The double `is_checkmate()` call at every node was removed.

- **E2. Quiescence search was never called, and its logic was wrong.**
  - *Cause:* it always generated captures for `self.color` and used an eval from a fixed point of view.
  - *Fix:* the search was rewritten as **negamax** (`negamax(depth, alpha, beta, color, ply)`). It calls `quiescence(alpha, beta, color, qdepth)` at depth 0. Quiescence searches captures for the side to move and is capped at `QUIESCENCE_MAX_DEPTH = 4` plies.
  - *Also changed:* `evaluate(color)` now takes the side's point of view, and `minimax()` remains as a compatibility wrapper.

- **E3. King exposure used the wrong back rank.**
  - *Cause:* `back_rank = 0 if white`, but white starts on row 7 in this board, so the bot was rewarded for walking its king forward.
  - *Fix:* changed to `7 if white else 0`.

- **E4. Attackers near the king were counted with the wrong colour.**
  - *Cause:* `evaluate_attacks_near_king` always used `self._opponent_color()`, so when it scored the opponent's king it counted the opponent's own pieces.
  - *Fix:* it now uses the opponent of the `color` argument.

- **E5. The root search never narrowed alpha.**
  - *Fix:* `select_move` now narrows alpha after each root move, so pruning works at the root.

- **E6. Unused `import copy` removed.**

- **Verified:**
  - Finds the mate in 1 `Ra8#`, and plays `Qg7#` instead of stalemating.
  - Takes a hanging queen.
  - Depth 3 from the start position: 0.16 s. Depth 4: 1.2 s.
  - **v6 beat v4 4–0** and the random bot 2–0 in the new match manager.

- **Note:** `v1`–`v5` are left unchanged as historical baselines, so they still contain their original evaluation bugs. `v5_quiesence.py` is now the record of the pre-fix v6.

### Match manager: `src/match_manager.py` (rewritten), `src/test_match.py`

- **M1. `test_match.py` crashed on import** (`ImportError: MatchManager`).
  - *Fix:* added the `MatchManager(bot_a_cls, bot_b_cls, depth, name_a, name_b, max_moves, opening_plies, seed, verbose)` class with `run_series(games)`. `test_match.py` now runs v6 vs v4.

- **M2. Hard-coded v3 vs v4 with confusing "V1"/"V2" labels.**
  - *Fix:* any two bot classes can be passed in, with optional display names.

- **M3. The side to move came from move parity.**
  - *Fix:* it now comes from `board.next_player`.

- **M4. Exceptions were scored as draws.**
  - *Fix:* exceptions are printed with a traceback and counted as **errors**, which are excluded from the percentages.

- **M5. The repetition key ignored castling and en passant rights.**
  - *Fix:* the key is now the first four FEN fields.

- **M6. All games were identical.**
  - *Fix:* each pair of games starts from a random 4-ply opening (seeded, so runs are reproducible), played once with each colour assignment.

- **M7. Other changes:**
  - a termination reason is printed for every game (checkmate, stalemate, threefold repetition, 50-move rule, move cap, error);
  - per-game time and total time are shown;
  - the series ends with a summary that includes counts of each termination reason;
  - the move cap is now 200 plies.

- **Verified:** ran v6 vs v4, v6 vs random, v2 vs v1, and v3 vs v5. All the old bots still work with the new board API.

### Stockfish bridge: `src/bot_vs_stockfish.py` (rewritten); `src/board_adapter.py` deleted

- **S1. An illegal bot move caused an infinite loop.**
  - *Cause:* the bot is deterministic, so it proposed the same illegal move on every retry.
  - *Fix:* the bot is asked once. If its move is illegal, the script prints a warning and plays a random legal move.

- **S2. `BoardAdapter` ignored castling, en passant and pawn state.** It also set `self.turn`, which nothing reads.
  - *Fix:* the script uses the fixed `Board.load_fen()`, and `board_adapter.py` was deleted.

- **S3. Promotions were always illegal** because the move was sent without a promotion piece.
  - *Fix:* a pawn reaching the last rank now gets `promotion=chess.QUEEN`.

- **S4. Hard-coded Stockfish path and bot version.**
  - *Fix:* the path comes from the first argument or the `STOCKFISH_PATH` environment variable; the colour and depth are optional arguments; the bot is now v6. The script runs under `if __name__ == '__main__'`, and the engine always shuts down, even on an error.

- **Verified:** without Stockfish installed, I played v6 against a random mover through the same `select_legal_move` path. The game ended 1-0 with no illegal-move warnings.

### Tests: new `tests/test_rules.py`

- **T1.** Added 19 pytest tests:
  - perft counts for the start position, Kiwipete and test position 3;
  - perft compared against python-chess (queen promotions only) for positions 4 and 5, and for Kiwipete at depth 3;
  - 15 random 120-ply games where every position's legal move set must match python-chess;
  - unmake restores the FEN;
  - castling through `Board.move` moves the rook;
  - no castling through or out of check;
  - undoing a promotion restores the original pawn;
  - after `load_fen`, a pawn can't double-push from a non-start rank;
  - FEN round-trips;
  - `game_result()` for checkmate and stalemate.

### Repo

- **R1. `src/__pycache__/*.pyc` was committed despite `.gitignore`.**
  - *Fix:* the files were removed from the index with `git rm --cached`; the files on disk are kept. `.gitignore` now lists `__pycache__/`, `*.pyc`, `.pytest_cache/` and `.venv/`.
