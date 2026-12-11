# chessPygame: Project State

This file describes what is implemented and what remains. Keep it current: update it whenever something changes.

- Detailed task list: [`TODO.md`](TODO.md)
- Log of every change: [`CHANGELOG.md`](CHANGELOG.md)

_Last updated: 2026-12-12, after bug-fix pass #1 (not yet committed)._

---

## 1. Overview

This is a chess game written in Python with **pygame**. It includes a series of home-grown chess bots (`v1` to `v6`), each version adding one engine idea. There are also tools to make the bots play each other (the match manager) or Stockfish (via **python-chess**).

- **Environment:** Python 3.11, pygame 2.6, python-chess, pytest.
- **Controls:** drag pieces with the mouse. `T` cycles the theme, `R` restarts the game. After the game ends, click to return to the menu.

### How to run

Run everything from the repo root:

| What | Command |
|---|---|
| The game | `python src/main.py` (asset paths are absolute, so any working directory works) |
| Tests | `python -m pytest tests` (19 tests, about 6 s) |
| Perft | `python src/perft_test.py` |
| Bot vs bot | `python src/test_match.py` (v6 vs v4, 20 games) |
| Bot vs Stockfish | `python src/bot_vs_stockfish.py <stockfish.exe> [white\|black] [depth]` |

## 2. Module map

| File | Role |
|---|---|
| `src/main.py` | pygame window and main loop. Home screen (PvP / vs bot), input handling, `BotWorker` (bot on a background thread), result overlay |
| `src/game.py` | Rendering: board, pieces, last move, legal-move highlights, hover. Sounds and theme. `next_player` delegates to the board |
| `src/board.py` | Rules engine: move generation, `square_attacked`, legality, make/unmake with full state history, `game_result`, FEN in and out |
| `src/piece.py` | Piece classes with value and texture path |
| `src/square.py`, `src/move.py` | Square and Move value objects |
| `src/dragger.py` | Drag-and-drop state |
| `src/textures.py` | Cached image loading |
| `src/config.py`, `src/theme.py`, `src/color.py` | Four colour themes, font, sounds |
| `src/const.py` | Screen and board sizes, `ASSETS_DIR` |
| `src/sound.py` | Wrapper around `pygame.mixer.Sound` |
| `src/random_bot.py` | Plays a random legal move |
| `src/v1.py` to `src/v5_quiesence.py` | Historical bot versions, kept unchanged as baselines (they contain known eval bugs) |
| `src/v6.py` | **Current bot:** negamax alpha-beta plus quiescence; material, PSTs and king safety |
| `src/match_manager.py` | `MatchManager`: bot-vs-bot series runner |
| `src/test_match.py` | Runs v6 vs v4 |
| `src/perft_test.py` | Perft node counter (start position, depths 1–5) |
| `src/bot_vs_stockfish.py` | v6 vs Stockfish |
| `tests/test_rules.py` | pytest suite for the rules engine |

## 3. What is implemented

### Rules: complete except for underpromotion and three draw rules
- All piece moves and captures, with a full legality check.
- Castling with all the conditions: not in check, the path not attacked, king and rook unmoved and on their home squares.
- En passant, tracked on the board, so it works in search too.
- Promotion, always to a queen.
- Checkmate and stalemate (`game_result()`).
- Make/unmake that restores everything: pieces, castling flags, en passant square, clocks, last move.
- FEN export and import, including the halfmove and fullmove counters.
- **Validation:**
  - perft is correct to depth 4 from the start position (197 281 nodes);
  - Kiwipete and test positions 3–5 match (positions 4–5 and Kiwipete depth 3 are compared against python-chess, counting queen promotions only);
  - in 15 random games, the legal moves match python-chess at every position.

### GUI
- Home screen: PvP, or vs bot (the human plays white; v6 plays black at depth 3).
- Drag and drop with legal-move highlights, last-move highlight, hover outline, coordinates, 4 themes, and move and capture sounds.
- The bot thinks on a background thread; the window keeps drawing at about 49 fps and shows "Bot is thinking...".
- A result overlay for checkmate and stalemate.

### Engine (v6)
- Negamax alpha-beta search; quiescence on captures, up to 4 plies deep.
- Scores for checkmate (preferring the fastest mate) and stalemate.
- MVV-LVA capture ordering.
- Evaluation: material, piece-square tables, and king safety (pawn shield, open files, attackers near the king, exposure).
- Speed: depth 3 from the start position in about 0.2 s, depth 4 in about 1.2 s.
- Results: beat v4 4–0 and the random bot 2–0.

### Tooling
- **`MatchManager`:** any two bots; random 4-ply openings, each played once with each colour assignment; draws by threefold repetition, the 50-move rule and a move cap; errors counted separately from draws; a termination reason for every game; timing; a summary table.
- **Stockfish bridge:** path from an argument or environment variable; never loops; promotions are handled. It has not yet been tested with a real Stockfish binary.
- **pytest:** a suite of 19 tests.

## 4. Known issues

- Underpromotion isn't supported.
- The GUI doesn't detect draws by the 50-move rule, repetition or insufficient material. The match manager handles the first two; nothing handles insufficient material yet.
- The bot always plays the same move in the same position; there's no randomness.
- v1–v5 still contain their original evaluation bugs; they are frozen baselines on purpose.
- Bug-fix pass #1 hasn't been committed yet.

## 5. What remains

Summary only; see `TODO.md` for the details.

- **Rules:** underpromotion; draws by the 50-move rule, repetition and insufficient material in `game_result()`; move generation without side effects.
- **GUI:** colour and difficulty choice, promotion picker, check highlight, undo, click-to-move, move list, clocks, PGN/FEN, eval bar.
- **Engine:** iterative deepening, transposition table, killer and history ordering, check handling in quiescence, pruning, tapered eval, pawn structure, mobility, opening book, refactor into shared modules.
- **Match manager:** PGN, results file, Elo/SPRT, per-move timing and eval logging, parallel games.
- **Stockfish:** strength limiting, series mode, test with a real binary, UCI front-end.
- **Repo:** commit, README, `requirements.txt`, remove the `.import` files, package layout.

## 6. History

| Date | Milestone |
|---|---|
| (earlier) | Commits `97cb689` move ordering, `ba76675` piece-square tables, `73c4ded` before king safety, `a50f9c9` match manager, `dd8309b` latest |
| 2026-12-12 | Code review (`TODO.md`); bug-fix pass #1 (see `CHANGELOG.md`) |
