# Changelog

Every change to the project is recorded here, newest first. Each entry says what was wrong, why, what was changed, which files were touched, and how the change was checked.

Related documents: [`PROJECT_STATE.md`](PROJECT_STATE.md) (what exists and what remains) and [`TODO.md`](TODO.md) (task list).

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
