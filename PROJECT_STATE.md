# chessPygame: Project State

This file describes what is implemented and what remains. Keep it current: update it whenever something changes.

- Detailed task list: [`TODO.md`](TODO.md)
- Log of every change: [`CHANGELOG.md`](CHANGELOG.md)

_Last updated: 2026-12-12, after the P1 pass. Bug-fix pass #1 is commit `84cd134`; the P1 pass is the commit after it._

---

## 1. Overview

This is a chess game written in Python with **pygame**. It includes a series of home-grown chess bots (`v1` to `v7`), each version adding engine ideas. There are also tools to make the bots play each other or Stockfish, measure the results (Elo, SPRT), and replay the games.

- **Environment:** Python 3.11, pygame 2.6, python-chess, pytest.

### How to run

Run everything from the repo root:

| What | Command |
|---|---|
| The game | `python src/main.py` |
| Tests | `python -m pytest tests` (43 tests, about 10 s) |
| Perft | `python src/perft_test.py` |
| Bot vs bot | `python src/match_manager.py --a v7 --b v6 --games 20 --depth 3 [--workers 4] [--openings openings/openings.txt] [--pgn out.pgn --csv out.csv --json out.json] [--show]` |
| Quick v7 vs v6 | `python src/test_match.py` |
| Bot vs Stockfish | `python src/bot_vs_stockfish.py --path <stockfish.exe> --games 10 --elo 1500` (or set `STOCKFISH_PATH`) |
| Replay games | `python src/replay.py games/<file>.pgn` |

### GUI controls

| Input | Action |
|---|---|
| Drag a piece, or click it and then click the target | Move |
| `U`, `Ctrl+Z` or the Undo button | Take back a move |
| `F` or the Flip button | Flip the board |
| `T` | Change the theme |
| `S` or the Save button | Save the game as PGN to `games/` |
| `R` | Restart the game |
| `Esc` | Cancel a selection or promotion |
| Resign / Menu buttons | Resign, or go back to the menu |

## 2. Module map

| File | Role |
|---|---|
| `src/main.py` | Window, setup menu, game flow, side panel, clocks, input |
| `src/game.py` | Board rendering (flipping, highlights, check marker, promotion picker, captured pieces) |
| `src/bot_worker.py` | Runs the bot in a separate process (`BotProcess`) |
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
| `src/replay.py` | PGN replay viewer |
| `src/perft_test.py`, `src/test_match.py` | Perft and quick-match scripts |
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
- **Setup menu:** PvP or vs bot, colour (White, Black or Random), difficulty (Easy, Medium or Hard), time control (none, 3+2, 5+0 or 10+5).
- **Moving:** drag or click-to-move, legal-move highlights, last move, check marker, hover, board flipping, promotion picker.
- **Side panel:** clocks, captured pieces and material lead, status line, SAN move list, and the Undo / Flip / Save / Resign / Menu buttons.
- **Game end:** checkmate, stalemate, draws, resignation and time-outs, each with a result overlay.
- **Bot:** runs in a separate process, so the window never stutters.

### Engine (v7)
- **Search:** iterative deepening with a time limit, principal variation search, a transposition table, check extension, null-move pruning, late move reductions, and repetition and fifty-move draw detection.
- **Quiescence:** captures and promotions; every evasion when in check.
- **Move ordering:** TT move, MVV-LVA, promotions, killer moves, history heuristic.
- **Evaluation** (tapered between middlegame and endgame): material, piece-square tables, pawn structure (doubled, isolated, passed), bishop pair, mobility, rooks on open files, king safety.
- **Extras:** opening book, optional randomness.
- **Speed:** about 4 000 positions per second in pure Python; the Medium preset reaches depth 4 in about 2 s.
- **Strength:** **5–1 against v6** at equal depth 3 (a small sample).

### Tooling
- **Match manager:** paired random openings or an opening-suite file, parallel workers, live view, progress and ETA, PGN/CSV/JSON output, per-move timing and eval logging, Elo ± margin, SPRT, opening diversity, a termination reason for every game.
- **Stockfish:** an adapter with Elo and skill limits, a series script and an Elo estimate. It's tested only with a fake UCI engine, because Stockfish isn't installed.
- **Replay viewer** for PGN files.
- **43 automated tests.**

## 4. Known issues and limitations

- The P1 GUI was only tested headless; it hasn't been play-tested by hand yet.
- Nothing has been run against a real Stockfish binary yet.
- Undo doesn't give back clock time.
- v7's strength is measured on only 6 games.
- The engine is pure Python: about 4 000 positions per second, and perft depth 5 takes 63 s.
- v1–v5 still contain their original evaluation bugs; they're frozen baselines on purpose.

## 5. What remains

Summary only; see `TODO.md` for the details.

- **P1:**
  - play-test the GUI;
  - test with a real Stockfish;
  - measure and tune v7 over 100+ games;
  - better time management.
- **P2:**
  - **Rules:** move generation without side effects.
  - **GUI:** PGN/FEN loading, an eval bar, warming up the worker process.
  - **Engine:** aspiration windows, SEE, futility pruning, refactoring into modules, endgame knowledge.
  - **Match manager:** SPRT early stop.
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
