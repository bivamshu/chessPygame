"""Texel tuning of v8's evaluation weights.

Collects quiet positions from finished games (PGN files and match-manager CSV
files) together with the game result, then adjusts the weights in
v8.DEFAULT_EVAL_PARAMS to minimise

    mean( (result - sigmoid(K * eval / 400)) ** 2 )

where result is 1 / 0.5 / 0 from white's point of view and eval is v8's
static evaluation (white's point of view). K is fitted first.
Local search: each weight is moved up and down by its step; kept if the error
drops; steps halve when a full pass finds nothing.

Usage (from the repo root):
    python tools/texel_tune.py [--workers 12] [--passes 6] [--out measurements/texel_params.json]
        [files...]          default: measurements/*.pgn and measurements/*.csv
"""
import argparse
import csv
import glob
import json
import math
import multiprocessing as mp
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
sys.path.insert(0, SRC)
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

import chess  # noqa: E402
import chess.pgn  # noqa: E402

RESULT = {'1-0': 1.0, '0-1': 0.0, '1/2-1/2': 0.5}


def positions_from_moves(start_fen, moves, result, out, skip=8):
    """Quiet positions of one game: after the opening, side to move not in
    check, and the move played next is not a capture or promotion."""
    board = chess.Board(start_fen) if start_fen else chess.Board()
    for i, mv in enumerate(moves):
        move = mv if isinstance(mv, chess.Move) else chess.Move.from_uci(mv)
        if (i >= skip and not board.is_check() and not board.is_capture(move)
                and not move.promotion):
            out.append((board.fen(), result))
        if move not in board.legal_moves:
            return
        board.push(move)


def collect(files):
    out = []
    for path in files:
        if path.endswith('.pgn'):
            with open(path, encoding='utf-8') as f:
                while True:
                    game = chess.pgn.read_game(f)
                    if game is None:
                        break
                    res = RESULT.get(game.headers.get('Result'))
                    if res is None:
                        continue
                    fen = game.headers.get('FEN')
                    positions_from_moves(fen, list(game.mainline_moves()), res, out)
        elif path.endswith('.csv'):
            with open(path, encoding='utf-8', newline='') as f:
                for row in csv.DictReader(f):
                    res = RESULT.get(row.get('result'))
                    if res is None or not row.get('moves'):
                        continue
                    positions_from_moves(row.get('start_fen') or None, row['moves'].split(), res, out)
    # one copy of each position/result pair
    return list(dict.fromkeys(out))


# ----------------------------------------------------------------------
# worker processes: each keeps its share of the positions as Board objects
# ----------------------------------------------------------------------

def worker(conn, fens):
    sys.path.insert(0, SRC)
    from board import Board
    from v8 import IntelligentBot
    boards = []
    for fen, res in fens:
        b = Board()
        b.load_fen(fen)
        boards.append((b, res))
    bot = IntelligentBot(Board(), use_book=False, features={'eval_cache': False})
    evals = None
    while True:
        msg = conn.recv()
        if msg is None:
            return
        kind, payload = msg
        if kind == 'eval':
            bot.set_eval_params(payload)
            evals = []
            for b, res in boards:
                bot.board = b
                bot._init_material()
                evals.append(bot._eval_white())
            conn.send(len(evals))
        elif kind == 'error':
            k = payload
            err = 0.0
            for (b, res), e in zip(boards, evals):
                p = 1.0 / (1.0 + 10 ** (-k * e / 400.0))
                err += (res - p) ** 2
            conn.send(err)


class Pool:
    def __init__(self, positions, workers):
        ctx = mp.get_context('spawn')
        self.conns = []
        self.procs = []
        chunks = [positions[i::workers] for i in range(workers)]
        for chunk in chunks:
            a, b = ctx.Pipe()
            p = ctx.Process(target=worker, args=(b, chunk), daemon=True)
            p.start()
            self.conns.append(a)
            self.procs.append(p)
        self.n = len(positions)

    def evaluate(self, params):
        for c in self.conns:
            c.send(('eval', params))
        for c in self.conns:
            c.recv()

    def error(self, k):
        for c in self.conns:
            c.send(('error', k))
        return sum(c.recv() for c in self.conns) / self.n

    def close(self):
        for c in self.conns:
            c.send(None)
        for p in self.procs:
            p.join(timeout=5)


def fit_k(pool):
    best_k, best = 1.0, pool.error(1.0)
    step = 0.5
    while step > 0.01:
        improved = False
        for k in (best_k - step, best_k + step):
            if k <= 0:
                continue
            e = pool.error(k)
            if e < best:
                best_k, best, improved = k, e, True
        if not improved:
            step /= 2
    return best_k, best


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--workers', type=int, default=12)
    p.add_argument('--passes', type=int, default=6)
    p.add_argument('--max-positions', type=int, default=0)
    p.add_argument('--out', default=os.path.join(ROOT, 'measurements', 'texel_params.json'))
    p.add_argument('--params', help='comma-separated subset of weights to tune')
    p.add_argument('files', nargs='*')
    args = p.parse_args()

    files = args.files or sorted(glob.glob(os.path.join(ROOT, 'measurements', '*.pgn'))
                                 + glob.glob(os.path.join(ROOT, 'measurements', '*.csv')))
    # a game is often in both a .pgn and a .csv file: keep the pgn only
    pgn_stems = {os.path.splitext(f)[0] for f in files if f.endswith('.pgn')}
    files = [f for f in files if f.endswith('.pgn') or os.path.splitext(f)[0] not in pgn_stems]
    t = time.time()
    positions = collect(files)
    random.Random(0).shuffle(positions)
    if args.max_positions:
        positions = positions[:args.max_positions]
    print(f'{len(positions)} quiet positions from {len(files)} files ({time.time() - t:.0f}s)')

    from v8 import DEFAULT_EVAL_PARAMS
    params = dict(DEFAULT_EVAL_PARAMS)
    names = args.params.split(',') if args.params else list(params)
    steps = {n: (0.1 if isinstance(params[n], float) else max(2, abs(params[n]) // 4)) for n in names}

    pool = Pool(positions, args.workers)
    try:
        pool.evaluate(params)
        k, best = fit_k(pool)
        print(f'K = {k:.3f}, start error {best:.6f}')
        start_error = best
        for npass in range(1, args.passes + 1):
            improved_any = False
            for n in names:
                for direction in (1, -1):
                    trial = dict(params)
                    value = params[n] + direction * steps[n]
                    if isinstance(params[n], float):
                        value = round(max(0.0, value), 3)
                    else:
                        value = max(0, value)
                    if value == params[n]:
                        continue
                    trial[n] = value
                    pool.evaluate(trial)
                    e = pool.error(k)
                    if e < best - 1e-7:
                        best, params = e, trial
                        improved_any = True
                        print(f'  pass {npass}: {n} = {value}  error {best:.6f}')
                        break
            if not improved_any:
                for n in names:
                    if isinstance(steps[n], float):
                        steps[n] = round(steps[n] / 2, 3)
                    else:
                        steps[n] = max(1, steps[n] // 2)
                print(f'  pass {npass}: no change, halving the steps')
        pool.evaluate(params)
        k2, final = fit_k(pool)
    finally:
        pool.close()

    changed = {n: params[n] for n in params if params[n] != DEFAULT_EVAL_PARAMS[n]}
    print(f'error {start_error:.6f} -> {final:.6f} (K {k2:.3f}); changed weights:')
    print(json.dumps(changed, indent=2))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump({'positions': len(positions), 'k': k2, 'start_error': start_error,
                   'error': final, 'params': params, 'changed': changed}, f, indent=2)
    print(f'saved {args.out}')


if __name__ == '__main__':
    main()
