"""A minimal UCI engine for tests: plays random legal moves (via python-chess).

It declares the Stockfish strength options so StockfishBot can configure it.
"""
import random
import sys

import chess


def main():
    board = chess.Board()
    rng = random.Random(0)
    for line in sys.stdin:
        cmd = line.strip()
        if cmd == 'uci':
            print('id name FakeEngine')
            print('option name UCI_LimitStrength type check default false')
            print('option name UCI_Elo type spin default 1500 min 1320 max 3190')
            print('option name Skill Level type spin default 20 min 0 max 20')
            print('uciok')
        elif cmd == 'isready':
            print('readyok')
        elif cmd.startswith('position'):
            parts = cmd.split()
            if parts[1] == 'startpos':
                board = chess.Board()
                rest = parts[2:]
            else:
                idx = parts.index('moves') if 'moves' in parts else len(parts)
                board = chess.Board(' '.join(parts[2:idx]))
                rest = parts[idx:]
            if rest and rest[0] == 'moves':
                for uci in rest[1:]:
                    board.push_uci(uci)
        elif cmd.startswith('go'):
            moves = list(board.legal_moves)
            if moves:
                print('info depth 1 score cp 0')
                print(f'bestmove {rng.choice(moves).uci()}')
            else:
                print('bestmove 0000')
        elif cmd == 'quit':
            break
        sys.stdout.flush()


if __name__ == '__main__':
    main()
