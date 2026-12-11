"""Play our bot against Stockfish.

Usage (from the repo root):
    python src/bot_vs_stockfish.py [path/to/stockfish.exe] [white|black] [depth]
The Stockfish path can also be given with the STOCKFISH_PATH environment variable.
"""
import os
import random
import sys

import chess
import chess.engine

from board import Board
from v6 import IntelligentBot


def to_chess_move(cboard, move):
    from_square = chess.square(move.initial.col, 7 - move.initial.row)
    to_square = chess.square(move.final.col, 7 - move.final.row)
    promotion = None
    if cboard.piece_type_at(from_square) == chess.PAWN and chess.square_rank(to_square) in (0, 7):
        promotion = chess.QUEEN  # our engine only promotes to a queen
    return chess.Move(from_square, to_square, promotion=promotion)


def select_legal_move(bot, board, cboard, color):
    """Ask the bot for a move. Never loops: an illegal move falls back to a random legal one."""
    board.load_fen(cboard.fen())
    piece, move = bot.select_move(color)
    if move is not None:
        chess_move = to_chess_move(cboard, move)
        if chess_move in cboard.legal_moves:
            return chess_move
        print(f"WARNING: bot proposed illegal move {chess_move.uci()} in {cboard.fen()} - "
              f"playing a random legal move instead (please report as a rules bug)")
    else:
        print("WARNING: bot produced no move - playing a random legal move")
    return random.choice(list(cboard.legal_moves))


def main():
    path = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get('STOCKFISH_PATH'))
    if not path:
        sys.exit("Give the Stockfish executable as the first argument or set STOCKFISH_PATH.")
    bot_color = sys.argv[2] if len(sys.argv) > 2 else 'white'
    depth = int(sys.argv[3]) if len(sys.argv) > 3 else 2

    engine = chess.engine.SimpleEngine.popen_uci(path)
    cboard = chess.Board()
    board = Board()
    bot = IntelligentBot(board, depth=depth)
    bot_turn = chess.WHITE if bot_color == 'white' else chess.BLACK

    try:
        while not cboard.is_game_over():
            print(cboard, end='\n\n')
            if cboard.turn == bot_turn:
                cboard.push(select_legal_move(bot, board, cboard, bot_color))
            else:
                cboard.push(engine.play(cboard, chess.engine.Limit(time=0.1)).move)
    finally:
        engine.quit()

    print("Game Over.", cboard.result(), cboard.outcome().termination.name)


if __name__ == '__main__':
    main()
