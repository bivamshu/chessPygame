"""Engine benchmark: search a fixed set of positions to a fixed depth.

Prints nodes, time and nodes per second for every position and in total. The
total node count is a *signature*: it changes whenever the search behaviour
changes, and stays the same for pure speed-ups. Note it in commit messages /
CHANGELOG entries for engine changes.

Usage (from the repo root):
    python tools/bench.py [--engine v8] [--depth 4] [--quiet]
"""
import argparse
import importlib
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

from board import Board  # noqa: E402

# Openings, middlegames (quiet and tactical) and endgames.
POSITIONS = [
    'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1',
    'r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3',
    'rnbqkb1r/pp2pppp/3p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R b KQkq - 2 5',
    'r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R w KQ - 0 9',
    'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1',
    'r2q1rk1/ppp2ppp/2np1n2/2b1p1B1/2B1P1b1/2NP1N2/PPP2PPP/R2Q1RK1 w - - 4 8',
    '2rq1rk1/pp1bppbp/3p1np1/4n3/3NP3/1BN1BP2/PPPQ2PP/2KR3R w - - 9 13',
    'r1b2rk1/2q1bppp/p2p1n2/np2p3/3PP3/5N1P/PPBN1PP1/R1BQR1K1 w - - 0 13',
    '2kr3r/ppp2ppp/2n5/2b1q3/4P1b1/2NB1N2/PPP2PPP/R2Q1RK1 b - - 0 11',
    '6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1',
    '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1',
    '8/8/4k3/8/2p5/8/B2K4/8 w - - 0 1',
    '8/5pk1/6p1/3P4/5P1P/6K1/8/8 w - - 0 1',
    '4r1k1/1p3ppp/p1p5/8/2P5/1P2R3/P4PPP/6K1 w - - 0 1',
    'r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10',
    '3r1rk1/p4ppp/1p2p3/2q5/2P1n3/P3PN2/1Q3PPP/R3KB1R w KQ - 0 18',
]


def run(engine='v8', depth=4, quiet=False):
    module = importlib.import_module(engine)
    total_nodes = 0
    total_time = 0.0
    for i, fen in enumerate(POSITIONS, 1):
        board = Board()
        board.load_fen(fen)
        bot = module.IntelligentBot(board, depth=depth, use_book=False)
        t = time.perf_counter()
        piece, move = bot.select_move(board.next_player)
        dt = time.perf_counter() - t
        nodes = bot.nodes
        total_nodes += nodes
        total_time += dt
        if not quiet:
            print(f'{i:>2}. {move.uci() if move else "-":<6} score {bot.last_info.get("score"):>7} '
                  f'nodes {nodes:>8}  {dt:6.2f}s  {nodes / max(dt, 1e-9):7.0f} nps')
    nps = total_nodes / max(total_time, 1e-9)
    print(f'{engine} depth {depth}: {total_nodes} nodes, {total_time:.1f}s, {nps:.0f} nps')
    return total_nodes, total_time, nps


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--engine', default='v8')
    p.add_argument('--depth', type=int, default=4)
    p.add_argument('--quiet', action='store_true')
    args = p.parse_args()
    run(args.engine, args.depth, args.quiet)


if __name__ == '__main__':
    main()
