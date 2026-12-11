# chessPygame: TODO

This is the task list. Add new tasks as they come up and tick them off when done. Every completed item must also get an entry in [`CHANGELOG.md`](CHANGELOG.md). [`PROJECT_STATE.md`](PROJECT_STATE.md) gives the overall picture.

**Priority:** **P0** = broken or wrong, **P1** = important, **P2** = nice to have.
**IDs** in brackets, such as `[B1]`, refer to entries in `CHANGELOG.md`.

_Last updated: 2026-12-12, after bug-fix pass #1. All known P0 bugs are fixed._

---

## 1. Rules engine (`board.py`)

### Bugs (done)
- [x] Castling in the GUI didn't move the rook `[B1]`
- [x] Castling out of check or through attacked squares; colour and home-square checks `[B2]`
- [x] En passant not tracked in make/unmake, so search and perft ignored it `[B3]`
- [x] Two turn trackers (Game and Board) `[B4]`
- [x] `fen()`: crash before the first move, halfmove and fullmove fields, side to move, castling rights `[B5]`
- [x] `load_fen()`: pawns double-pushing from any rank, false castling rights, counters ignored `[B6]`
- [x] `unmake_move()` after a promotion created a new Pawn object `[B7]`
- [x] Merged `Board.move()` and `make_move()` into one implementation `[B1]`
- [x] `in_check()` side effects and slowness; added `square_attacked()` `[B8]`
- [x] Added perft and python-chess comparison tests (`tests/test_rules.py`) `[T1]`
- [x] Merged `BoardAdapter` into `Board.load_fen` `[S2]`

### P1: missing rules
- [ ] Underpromotion: let the player choose N, B or R, and generate all four promotions in search. `make_move` would need a `move.promotion` field.
- [ ] Draw by the 50-move rule in the GUI. `halfmove_clock` is tracked now; only the match manager checks it so far.
- [ ] Draw by threefold repetition in the GUI. Needs a position key or Zobrist hash; the match manager uses the first four FEN fields.
- [ ] Draw by insufficient material (K v K, K+B v K, K+N v K, ...), both in `game_result()` and in the match manager.
- [ ] Extend `game_result()` to return these draw reasons.

### P2: performance and structure
- [ ] Move generation still fills each piece's `moves` list as a side effect. Return lists instead.
- [ ] Track the king squares so `find_king` doesn't scan the board.
- [ ] Legality check: instead of make → `in_check` → unmake for every move, use pin and check detection.
- [ ] Long term: a 0x88 or bitboard representation.
- [ ] `Move` and `Square` define `__eq__` but not `__hash__`.

---

## 2. GUI (`main.py`, `game.py`, `dragger.py`)

### Bugs (done)
- [x] The bot froze the window; it now runs on a background thread `[G1]`
- [x] The game ended silently; there's now a result overlay `[G2]`
- [x] Game over wasn't checked after the bot's move `[G3]`
- [x] Releases or clicks outside the board `[G4]`
- [x] The bot was re-imported and re-created every frame `[G5]`
- [x] Images were loaded every frame; added a texture cache `[G6]`
- [x] Asset paths depended on the working directory `[G7]`
- [x] `main.py` had no `__main__` guard `[G8]`
- [x] Misleading `'random_bot'` state name `[G9]`

### P1
- [ ] Let the player pick a colour against the bot, and flip the board when they play black (`BOT_COLOR` is a constant for now).
- [ ] Let the player pick the bot's difficulty (depth or time) on the home screen (`BOT_DEPTH` is a constant for now).
- [ ] A promotion picker dialog (needs underpromotion, section 1).
- [ ] A check indicator (highlight the king).
- [ ] Undo or take-back with `Ctrl+Z`, using `unmake_move` (the GUI moves now go into `move_history`).
- [ ] Click-to-move as well as drag.
- [ ] A move list panel (SAN) and a captured-pieces display.
- [ ] Clocks and time control.
- [ ] The bot thread shares Python's GIL with the UI, which still runs at about 49 fps during a search. If that drops with deeper searches, move the bot to a `multiprocessing` process.
- [ ] If the bot ever returns "no move" while the game isn't over, `update_bot` restarts the search every frame. Show an error instead.

### P2
- [ ] Save and load PGN, and copy or paste FEN.
- [ ] Show the eval bar or the bot's eval score.
- [ ] Remove the `print('FEN: ...')` debug output, or put it behind a debug flag.

---

## 3. Bot / engine

### Bugs (done, in `v6.py`)
- [x] Mate and stalemate weren't scored `[E1]`
- [x] Quiescence wasn't wired in and its logic was wrong; rewrote the search as negamax `[E2]`
- [x] King exposure used the wrong back rank `[E3]`
- [x] Attackers near the king were counted with the wrong colour `[E4]`
- [x] The root alpha wasn't narrowed `[E5]`
- [x] v5 and v6 were identical. v6 is now the fixed engine and v5 is the record of the old one. `[E2]`

### P1: strength
- [ ] Iterative deepening with a time limit.
- [ ] A transposition table with Zobrist hashing.
- [ ] Move ordering: the PV/TT move first, then killer moves and the history heuristic; add promotions to `score_move`.
- [ ] Quiescence: when the side to move is in check, search all moves instead of standing pat; include promotions.
- [ ] A check extension; null-move pruning; late move reductions.
- [ ] An endgame king PST and a tapered middlegame/endgame eval. King-safety terms should fade out in the endgame.
- [ ] Pawn structure terms (doubled, isolated and passed pawns), mobility, and a bishop pair bonus.
- [ ] An opening book.
- [ ] Some randomness or a variety option, so the bot doesn't always play the same game.
- [ ] Make `evaluate()` cheaper. The king-safety attacker count scans the whole board for each of the 9 squares around each king.

### P2: housekeeping
- [ ] Pull the shared PST and eval code into modules (`engine/eval.py`, `engine/search.py`, `engine/pst.py`); make each version a small subclass or a config.
- [ ] Decide what to do with v1–v5. They're kept unchanged as baselines and still have the old eval bugs (see `CHANGELOG.md`, Engine note).
- [ ] Rename the files to something consistent (`v5_quiesence.py` is misspelled).
- [ ] `v1.py` deep-copies the board for every move. It's very slow, but it is only a baseline.

---

## 4. Match manager (`match_manager.py`)

### Bugs (done)
- [x] `test_match.py` ImportError; added the `MatchManager` class `[M1]`
- [x] Hard-coded bots and labels `[M2]`
- [x] Side to move came from move parity `[M3]`
- [x] Exceptions counted as draws `[M4]`
- [x] Weak repetition key `[M5]`
- [x] Identical games; random paired openings `[M6]`
- [x] Termination reasons and per-game timing `[M7]`

### P1: from the original `tasks.txt`
- [ ] A progress bar or percentage display (per-game lines with elapsed time exist).
- [ ] Store each game's moves as PGN.
- [ ] An opening suite from a FEN file (random openings exist now), or Chess960.
- [ ] Optional live board visualisation.
- [ ] Save the results to CSV/JSON.
- [ ] Time each move.
- [ ] Log the eval for each move (optional toggle).
- [ ] An Elo difference with an error margin, or SPRT.
- [ ] An opening diversity metric.
- [ ] A replay viewer for saved games.
- [ ] Run games in parallel with `multiprocessing`.

---

## 5. Stockfish bridge (`bot_vs_stockfish.py`)

### Bugs (done)
- [x] Infinite loop on an illegal move `[S1]`
- [x] Adapter ignored state; deleted it and use `load_fen` `[S2]`
- [x] Promotions never legal `[S3]`
- [x] Hard-coded path and bot version `[S4]`

### P1
- [ ] Limit Stockfish's strength (`UCI_LimitStrength` / `UCI_Elo`, `Skill Level`) to estimate the bot's Elo.
- [ ] Play a multi-game series with alternating colours, saved as PGN (reuse `MatchManager`).
- [ ] Test it with a real Stockfish binary (not installed on this machine; it was only smoke-tested against a random mover).

### P2
- [ ] Turn the engine into a UCI engine (`uci.py`) so it works with cutechess or lichess-bot.

---

## 6. Repo hygiene

- [x] Untracked `__pycache__` and fixed `.gitignore` `[R1]`
- [ ] Commit bug-fix pass #1. It's uncommitted for now; review it with `git status`.
- [ ] Delete the Godot `*.png.import` / `*.wav.import` files.
- [ ] Add `requirements.txt` (`pygame`, `python-chess`, `pytest`).
- [ ] Add a `README.md` covering how to run, the controls, the bots, tests, perft, the match manager and Stockfish.
- [ ] Rename `miscellenous/` to `docs/` and fold `tasks.txt` into this file (its items are already in section 4).
- [ ] A package layout (`src/chess_game/{engine,gui,bots,tools}`) with proper imports.
- [ ] Turn `perft_test.py` into a tool with a CLI (FEN and depth arguments); the tests live in `tests/` now.
- [ ] Small cleanups: `Square` defines `ALPHACOLS` twice.
- [ ] Use descriptive commit messages.

---

## Suggested next steps
1. Commit bug-fix pass #1.
2. Repo hygiene: README, `requirements.txt`, the `.import` files.
3. Draw rules (50-move, repetition, insufficient material) in `game_result()`.
4. Engine strength: iterative deepening, a TT, better ordering, measured with `MatchManager`.
5. GUI features: colour and difficulty choice, promotion picker, undo, move list.
