"""Run an engine on an EPD test suite and count the solved positions.

A position is solved when the engine's move is one of the `bm` moves.

Usage (from the repo root):
    python tools/epd_test.py [--engine v8] [--time 1.0] [--suite openings/tactics.epd]
        [--limit N] [--workers 8]
"""
import argparse
import importlib
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
sys.path.insert(0, SRC)
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

import chess  # noqa: E402


def load_suite(path):
    items = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            board, ops = chess.Board.from_epd(line)
            best = {m.uci() for m in ops.get('bm', [])}
            if best:
                items.append((ops.get('id', ''), board.fen(), best))
    return items


def solve(job):
    engine, fen, seconds, eval_params = job
    sys.path.insert(0, SRC)
    from board import Board
    module = importlib.import_module(engine)
    board = Board()
    board.load_fen(fen)
    kwargs = {'eval_params': eval_params} if eval_params else {}
    bot = module.IntelligentBot(board, depth=64, time_limit=seconds, use_book=False, **kwargs)
    piece, move = bot.select_move(board.next_player)
    return move.uci() if move else None, bot.last_info.get('depth', 0)


def run(engine='v8', seconds=1.0, suite=None, limit=None, workers=8, verbose=True, eval_params=None):
    items = load_suite(suite or os.path.join(ROOT, 'openings', 'tactics.epd'))
    if limit:
        items = items[:limit]
    start = time.time()
    jobs = [(engine, fen, seconds, eval_params) for _, fen, _ in items]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(solve, jobs))
    solved = 0
    depths = []
    for (pid, fen, best), (move, depth) in zip(items, results):
        ok = move in best
        solved += ok
        depths.append(depth)
        if verbose and not ok:
            print(f'  miss {pid:<10} played {move}, expected {"/".join(sorted(best))}')
    avg_depth = sum(depths) / max(len(depths), 1)
    print(f'{engine}: solved {solved}/{len(items)} ({solved / max(len(items), 1):.1%}) at {seconds}s '
          f'per position, average depth {avg_depth:.1f}, {time.time() - start:.0f}s')
    return solved, len(items)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--engine', default='v8')
    p.add_argument('--time', type=float, default=1.0)
    p.add_argument('--suite')
    p.add_argument('--limit', type=int)
    p.add_argument('--workers', type=int, default=8)
    p.add_argument('--quiet', action='store_true')
    args = p.parse_args()
    run(args.engine, args.time, args.suite, args.limit, args.workers, not args.quiet)


if __name__ == '__main__':
    main()
