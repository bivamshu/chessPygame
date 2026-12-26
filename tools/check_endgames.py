"""Check every endgame of src/endgames.py: is the goal really the result with best play?

    python tools/check_endgames.py [--stockfish PATH]

Asks the Lichess tablebase (needs internet; only these fixed positions are sent), and
Stockfish for positions with more than 7 pieces. Also prints Stockfish's short-search
score, which the trainer compares with its thresholds.

    python tools/check_endgames.py --play --stockfish PATH

instead lets Stockfish play the player's side of every position in the real trainer
(4 at a time), which shows that each one can be passed without a false "slip".
"""
import argparse
import json
import os
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor

import chess
import chess.engine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from endgames import ENDGAMES  # noqa: E402


def tablebase(fen):
    url = 'https://tablebase.lichess.ovh/standard?fen=' + urllib.parse.quote(fen.replace(' ', '_'))
    request = urllib.request.Request(url, headers={'User-Agent': 'endgame-check'})
    with urllib.request.urlopen(request, timeout=20) as r:
        return json.load(r)['category']


def play(job):
    """Pass one endgame in a headless trainer. Returns (id, outcome, moves, message)."""
    endgame, path, folder = job
    os.environ.update(SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', STOCKFISH_PATH=path)
    import endgame_mode
    import main as app_module
    import puzzles
    from notation import find_move
    puzzles.PROGRESS_DB = os.path.join(folder, endgame.id + '.sqlite')
    endgame_mode.REPLY_DELAY, endgame_mode.THINK, app_module.ANIM_SECONDS = 0, 0.1, 0
    app = app_module.Main()
    app.open_mode('endgames')
    mode = app.mode
    mode.start(endgame)
    while mode.outcome is None:
        app.anim = None
        if mode.can_move():
            mode.best.result()
            uci = mode.best_move()
            mode.play(*find_move(app.board, uci), False)
        else:
            mode.update()
            time.sleep(0.005)
    result = endgame.id, mode.outcome, mode.moves, mode.message[0]
    for m in app.modes.values():
        m.close()
    return result


def play_all(path):
    bad = 0
    with tempfile.TemporaryDirectory() as folder, ProcessPoolExecutor(4) as pool:
        for id_, outcome, moves, message in pool.map(play, [(e, path, folder) for e in ENDGAMES]):
            bad += outcome != 'passed'
            print(f'{outcome:7} {id_:14} {moves:3} moves  {message}', flush=True)
    return bad


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--play', action='store_true')
    p.add_argument('--stockfish', default=os.environ.get('STOCKFISH_PATH'))
    args = p.parse_args()
    if args.play:
        sys.exit(1 if play_all(args.stockfish) else 0)
    engine = chess.engine.SimpleEngine.popen_uci(args.stockfish) if args.stockfish else None
    bad = 0
    for e in ENDGAMES:
        board = chess.Board(e.fen)
        mine = board.turn == (e.side == 'white')
        result = cp = None
        if board.is_valid():
            if engine:
                info = engine.analyse(board, chess.engine.Limit(time=0.4))
                cp = info['score'].pov(chess.WHITE if e.side == 'white' else chess.BLACK).score(mate_score=100000)
            if len(board.piece_map()) <= 7:
                category = tablebase(e.fen)
                result = {'win': 'win', 'loss': 'loss'}.get(category, category)
                if not mine:
                    result = {'win': 'loss', 'loss': 'win'}.get(result, result)
                time.sleep(0.3)
            elif cp is not None:
                result = 'win' if cp > 500 else 'draw' if abs(cp) < 100 else '?'
        ok = result == e.goal
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {e.id:14} goal {e.goal:5} result {result} cp {cp} {e.fen}")
    if engine:
        engine.quit()
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
