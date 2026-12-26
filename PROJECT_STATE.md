# chessPygame: Project State

This file describes what is implemented and what remains. Keep it current: update it whenever something changes.

- Detailed task list: [`TODO.md`](TODO.md)
- Log of every change: [`CHANGELOG.md`](CHANGELOG.md)

_Last updated: 2026-12-27, after the training modes (uncommitted, like the P1 completion pass, the new chess-site-style UI and v8). Bug-fix pass #1 is commit `84cd134`; the P1 pass is commit `be94eba`._

---

## 1. Overview

This is a chess game written in Python with **pygame**. It includes a series of home-grown chess bots (`v1` to `v7`), each version adding engine ideas. There are also tools to make the bots play each other or Stockfish, measure the results (Elo, SPRT), and replay the games.

- **Environment:** Python 3.11, pygame 2.6, python-chess, pytest.

### How to run

Run everything from the repo root:

| What | Command |
|---|---|
| The game | `python src/main.py` |
| Tests | `python -m pytest tests` (104 tests) |
| GUI play-test (scripted, with screenshots) | `python tools/gui_playtest.py [--stockfish <exe>] [--headless] [--out DIR]` |
| Perft | `python src/perft_test.py` |
| Rebuild the puzzle library | `python tools/import_puzzles.py <lichess_db_puzzle.csv.zst>` (needs `zstandard`) |
| Bot vs bot | `python src/match_manager.py --a v7 --b v6 --games 20 --depth 3 [--workers 4] [--openings openings/openings.txt] [--pgn out.pgn --csv out.csv --json out.json] [--show]` |
| Eval-weight A/B test | `python src/match_manager.py --a v7 --b v7 --a-name v7-test --a-arg eval.mobility_scale=1.5 --games 200 --workers 12` |
| Quick v7 vs v6 | `python src/test_match.py` |
| **Bot vs Stockfish (GUI)** | `python src/match_gui.py`: pick the bot (v7 by default), the Stockfish exe and its strength, and the number of games; watch live and get the W/D/L tally and an Elo estimate |
| Bot vs Stockfish (command line) | `python src/bot_vs_stockfish.py --path <stockfish.exe> --games 10 --elo 1500` (or set `STOCKFISH_PATH`) |
| Replay games | `python src/replay.py games/<file>.pgn` |

### GUI controls

| Input | Action |
|---|---|
| Drag a piece, or click it and then click the target | Move |
| Right-click a square / right-drag | Mark the square / draw an arrow (do it again to remove it) |
| Click a move in the list, `←` `→` `Home` `End`, or the \|< < > >\| buttons | Review earlier positions (click the board to return) |
| `U`, `Ctrl+Z` or the Undo button | Take back a move (also gives back the clock time) |
| `F` or the Flip button | Flip the board |
| `E` | Show or hide the evaluation bar |
| `T` | Change the theme |
| `S` or the Save button | Save the game as PGN to `games/` |
| `R` | Restart the game |
| `Esc` | Cancel a selection or promotion; close the result card |
| Resign / New buttons | Resign, or go back to the home screen |

## 2. Module map

| File | Role |
|---|---|
| `src/main.py` | Window (chess-site-style layout), home screen, game flow, player bars, eval bar, move list and review, result card, clocks, input |
| `src/game.py` | Board renderer at any position and size: flipping, legal-move dots, highlights, check glow, marks and arrows, promotion picker, captured pieces |
| `src/bot_worker.py` | Runs the bot in a separate process (`BotProcess`) |
| `src/training.py` | Training hub and the `Mode` base class |
| `src/opening_mode.py`, `src/openings.py` | Opening trainer and its lines |
| `src/endgame_mode.py`, `src/endgames.py` | Endgame trainer and its positions |
| `src/strategy_mode.py`, `src/structures.py` | Guess the move, pawn structures |
| `src/review_mode.py` | Game review; mistakes become puzzles |
| `src/engine.py`, `src/progress.py` | Background Stockfish; opening, endgame and guess-the-move progress |
| `tools/import_*.py`, `tools/check_endgames.py` | Build the puzzle, opening and master-game data; check the endgames |
| `src/puzzle_mode.py` | Puzzle trainer screens: theme menu, solving, hints |
| `src/puzzles.py` | Puzzle library access, puzzle rating, review queue (`progress/training.sqlite`, user data) |
| `src/board.py` | Rules engine: move generation (pin-aware), attack tables, make/unmake, Zobrist keys, draw rules, FEN |
| `src/notation.py` | SAN, UCI helpers, PGN export |
| `src/piece.py`, `src/square.py`, `src/move.py` | Pieces, squares, moves (with promotion) |
| `src/dragger.py`, `src/textures.py`, `src/config.py`, `src/theme.py`, `src/color.py`, `src/sound.py`, `src/const.py` | Drag state, image cache, themes, sounds, constants |
| `src/v7.py` | **Current bot** (see section 3) |
| `src/book.py` | Opening book (25 lines, 161 positions) |
| `src/v6.py` | Previous bot (negamax + quiescence), kept as a baseline |
| `src/v1.py` to `src/v5_quiesence.py`, `src/random_bot.py` | Historical baselines and a random mover |
| `src/match_manager.py` | Bot-vs-bot series runner and its command line |
| `src/stats.py` | Elo and margin, SPRT, opening diversity |
| `src/stockfish_bot.py`, `src/bot_vs_stockfish.py` | UCI engine adapter and Stockfish series script |
| `src/match_gui.py` | GUI: bot vs Stockfish series with a live board, W/D/L tally and Elo estimate |
| `src/replay.py` | PGN replay viewer |
| `src/perft_test.py`, `src/test_match.py` | Perft and quick-match scripts |
| `tools/gui_playtest.py` | Scripted play-test of both GUIs (real input events, checks, screenshots) |
| `measurements/` | Logs, PGNs and CSVs of the strength measurements |
| `openings/openings.txt` | 25-position opening suite |
| `tests/test_rules.py`, `tests/test_tools.py`, `tests/fake_uci_engine.py` | Test suite and fake UCI engine |

## 3. What is implemented

### Rules: complete
- All the rules: castling (with every condition), en passant, promotion to any piece, checkmate, stalemate.
- Draws by insufficient material, the fifty-move rule and threefold repetition.
- Zobrist position keys and repetition history; FEN in and out.
- **Validated** by:
  - perft against published counts: the start position to depth 5 (4 865 609), Kiwipete, and positions 3, 4 and 5;
  - move-by-move comparison with python-chess in random games;
  - SAN compared against python-chess.

### GUI
- **Look:** in the style of modern chess sites, but with the project's own pieces and no other site's branding. A dark UI, the board with a player bar above and below, an eval bar on the left, and the sidebar on the right.
- **Home screen:** vs Computer or vs Friend, level cards (Easy / Medium / Hard / Max), colour (White / Random / Black), 6 time controls, the eval-bar toggle.
- **Player bars:** avatar, name and level, a "thinking…" indicator, captured pieces and the material lead, and a clock (lit for the side to move, red under 20 s).
- **Moving:** drag or click-to-move, legal-move dots and capture rings, last-move and selection tints, check glow, slide animation, promotion picker, right-click marks and arrows.
- **Sidebar:** status line, a clickable SAN move list, review navigation, and the Undo / Flip / Resign / Save / New buttons.
- **Evaluation bar:** a short background search in its own process after every move.
- **Game end:** checkmate, stalemate, draws, resignation and time-outs, shown on a result card (Rematch, New Game, Review, Save PGN).
- **Bot:** runs in a separate process, so the window never stutters. Undo gives back the clock time used.
- **Puzzle trainer:** 71,235 Lichess puzzles (CC0) in 30 themes at the player's level, a puzzle rating, success rate per theme, hints, and spaced review of missed puzzles.
- **Opening trainer:** 3,865 named lines, learn then recall, spaced repetition.
- **Endgame trainer:** 33 checked positions in 6 stages against Stockfish, with slips caught at once.
- **Middlegame:** guess the move (112 master games, or PGN files in `books/`), 12 pawn structures to play out.
- **Game review:** accuracy, graph, mistakes, and mistakes turned into puzzles.
- **Play-tested** by a script that sends real input events (`tools/gui_playtest.py`), but not yet by a person.

### Engine (v7)
- **Search:** iterative deepening with a time limit, principal variation search, a transposition table, check extension, null-move pruning, late move reductions, and repetition and fifty-move draw detection.
- **Quiescence:** captures and promotions; every evasion when in check.
- **Move ordering:** TT move, MVV-LVA, promotions, killer moves, history heuristic.
- **Evaluation** (tapered between middlegame and endgame): material, piece-square tables, pawn structure (doubled, isolated, passed), bishop pair, mobility, rooks on open files, king safety.
- **Time management:** a target time with stability-based early stopping, a hard limit (`max_time`), the best move of an unfinished iteration is used, forced moves are instant.
- **Tunable:** the eval weights can be changed through `eval_params` / `--a-arg eval.<name>=value`.
- **Extras:** opening book, optional randomness.
- **Speed:** about 4 000 positions per second in pure Python; the Medium preset reaches depth 4 in about 2 s.
- **Strength:** **+372 ± 86 Elo against v6** (100 games at depth 3: 82 wins, 15 draws, 3 losses). Stockfish 19 gauntlet (v7 at 1 s per move, Stockfish limited by `UCI_Elo` at 0.1 s per move, 40 games per level from the opening suite): 34/40 against 1320, 18/40 against 1600, 15/40 against 1900. That puts v7 at **roughly 1600–1800 on Stockfish's UCI_Elo scale**. The scale isn't calibrated for such short engine times, and the three estimates don't agree within their margins, so treat this as a rough figure.

### Tooling
- **Match manager:** paired random openings or an opening-suite file, parallel workers, live view, progress and ETA, PGN/CSV/JSON output, per-move timing and eval logging, Elo ± margin, SPRT, opening diversity, a termination reason for every game.
- **Stockfish:** an adapter with Elo and skill limits, a series script, and a **match GUI** (`match_gui.py`) that pits the best bot (v7) against Stockfish and tallies wins, draws and losses, with an Elo estimate. Tested with a real Stockfish 19, installed outside the repo at `D:\stockfish\stockfish-19\`.
- **Replay viewer** for PGN files.
- **104 automated tests**, plus the scripted GUI play-test.

## 4. Known issues and limitations

- No person has played on the new UI yet; it's only been through the scripted play-test.
- The first hand-tuning A/B tests (passed-pawn and mobility scale ×1.5) were not significant. Weight tuning needs Texel tuning (TODO §3b) rather than guesses.
- The eval bar's analysis process uses a second CPU core during the game.
- The engine is pure Python: about 4 000 positions per second, and perft depth 5 takes 63 s.
- v1–v5 still contain their original evaluation bugs; they're frozen baselines on purpose.

## 5. What remains

Summary only; see `TODO.md` for the details.

- **P1:**
  - play-test the new UI by hand (the user);
  - **making the bot stronger (TODO §3b):** testing tools (bench, tactics suite, SPRT early stop, Elo history), then speed (incremental eval, captures-only quiescence generation), then search (SEE, delta pruning, aspiration windows, futility, late move pruning, log LMR), then Texel tuning, passed pawns and king safety.
- **Training (TODO §5b):** a try-out by hand, repertoire marking, more endgames, exercises from the user's books.
- **P2:**
  - **Rules:** move generation without side effects.
  - **GUI:** PGN/FEN loading, warming up the worker process, hint button, settings screen, resizable window.
  - **Engine:** countermoves, a bounded TT, endgame knowledge, Syzygy, a polyglot book, refactoring into modules.
  - **Engine interface:** a UCI front-end.
- **Repo:**
  - write a README and `requirements.txt`;
  - remove the Godot `.import` files;
  - a package layout.

## 6. History

| Date | Milestone |
|---|---|
| (earlier) | `97cb689` move ordering, `ba76675` piece-square tables, `73c4ded` before king safety, `a50f9c9` match manager, `dd8309b` latest before the review |
| 2026-12-12 | Code review (`TODO.md`); bug-fix pass #1, commit `84cd134` |
| 2026-12-12 | P1 pass: underpromotion and draw rules, Zobrist hashing, faster move generation, v7 engine and book, new GUI, match tooling, Stockfish adapter (see `CHANGELOG.md`) |
| 2026-12-12 | Match GUI for bot vs Stockfish (`match_gui.py`) |
| 2026-12-12 | P1 completion pass: time management, clock-correct undo, scripted GUI play-test, real Stockfish 19, 100-game measurement |
| 2026-12-12 | New UI in the style of modern chess sites; bot-strength roadmap (TODO §3b) |
| 2026-12-26 | Puzzle trainer |
| 2026-12-27 | Training hub: openings, endgames, middlegame, game review |
