"""A small hand-written opening book.

Each line is a sequence of UCI moves from the starting position. The book maps
position keys (Board.position_key) to the list of book moves played there, so
transpositions are recognised.
"""
import random

from board import Board
from notation import find_move

BOOK_LINES = [
    # 1.e4 e5 - Ruy Lopez, Italian, Scotch
    "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6 c2c3 e8g8",
    "e2e4 e7e5 g1f3 b8c6 f1b5 g8f6 e1g1 f6e4 d2d4 e4d6 b5c6 d7c6 d4e5 d6f5",
    "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 c2c3 g8f6 d2d3 d7d6 e1g1 e8g8",
    "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8e7 e1g1 e8g8",
    "e2e4 e7e5 g1f3 b8c6 d2d4 e5d4 f3d4 g8f6 d4c6 b7c6",
    "e2e4 e7e5 g1f3 g8f6 f3e5 d7d6 e5f3 f6e4 d2d4 d6d5",
    # Sicilian
    "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6",
    "e2e4 c7c5 g1f3 b8c6 d2d4 c5d4 f3d4 g8f6 b1c3 e7e5",
    "e2e4 c7c5 g1f3 e7e6 d2d4 c5d4 f3d4 b8c6 b1c3",
    # French, Caro-Kann
    "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6 c1g5 f8e7 e4e5 f6d7",
    "e2e4 e7e6 d2d4 d7d5 b1d2 c7c5 g1f3 b8c6",
    "e2e4 c7c6 d2d4 d7d5 b1c3 d5e4 c3e4 c8f5 e4g3 f5g6",
    "e2e4 c7c6 d2d4 d7d5 e4e5 c8f5 g1f3 e7e6",
    # 1.d4 d5 - Queen's Gambit
    "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6 c1g5 f8e7 e2e3 e8g8 g1f3",
    "d2d4 d7d5 c2c4 c7c6 g1f3 g8f6 b1c3 d5c4 a2a4",
    "d2d4 d7d5 c2c4 d5c4 g1f3 g8f6 e2e3 e7e6 f1c4 c7c5",
    "d2d4 d7d5 g1f3 g8f6 c1f4 e7e6 e2e3 c7c5",
    # 1.d4 Nf6 - Indian defences
    "d2d4 g8f6 c2c4 e7e6 b1c3 f8b4 e2e3 e8g8 f1d3 d7d5",
    "d2d4 g8f6 c2c4 e7e6 g1f3 b7b6 g2g3 c8b7 f1g2 f8e7",
    "d2d4 g8f6 c2c4 g7g6 b1c3 f8g7 e2e4 d7d6 g1f3 e8g8 f1e2 e7e5",
    "d2d4 g8f6 c2c4 g7g6 b1c3 d7d5 c4d5 f6d5 e2e4 d5c3 b2c3 f8g7",
    # Flank openings
    "c2c4 e7e5 b1c3 g8f6 g1f3 b8c6 g2g3",
    "c2c4 g8f6 b1c3 e7e6 e2e4 d7d5",
    "g1f3 d7d5 g2g3 g8f6 f1g2 e7e6 e1g1 f8e7",
    "g1f3 g8f6 c2c4 c7c5 b1c3 b8c6",
]

_book = None


def build_book():
    book = {}
    for line in BOOK_LINES:
        board = Board()
        for uci in line.split():
            piece, move = find_move(board, uci)
            if move is None:
                raise ValueError(f"Illegal book move {uci} in line: {line}")
            moves = book.setdefault(board.position_key(), [])
            if uci not in moves:
                moves.append(uci)
            board.make_move(piece, move)
            board.next_turn()
    return book


def get_book():
    global _book
    if _book is None:
        _book = build_book()
    return _book


def book_move(board, rng=random):
    """Return (piece, move) from the book for the current position, or (None, None)."""
    choices = get_book().get(board.position_key())
    if not choices:
        return None, None
    return find_move(board, rng.choice(choices))
