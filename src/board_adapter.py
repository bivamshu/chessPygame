# board_adapter.py

from board import Board  # Your existing custom Board class
from piece import Pawn, Knight, Bishop, Rook, Queen, King

piece_map = {
    'p': Pawn,
    'n': Knight,
    'b': Bishop,
    'r': Rook,
    'q': Queen,
    'k': King,
}

class BoardAdapter(Board):
    def __init__(self):
        super().__init__()

    def set_fen(self, fen_str):
        self.set_board_from_fen(fen_str)

    def set_board_from_fen(self, fen_str):
        self.reset_board()  # Optional: Clear the board first

        fen_parts = fen_str.split()
        piece_placement = fen_parts[0]
        active_color = fen_parts[1]

        self.turn = 'white' if active_color == 'w' else 'black'

        rows = piece_placement.split('/')
        for row_idx, row in enumerate(rows):
            col_idx = 0
            for char in row:
                if char.isdigit():
                    col_idx += int(char)
                else:
                    color = 'white' if char.isupper() else 'black'
                    piece_type = piece_map[char.lower()]
                    piece = piece_type(color)
                    self.squares[row_idx][col_idx].piece = piece
                    piece.set_position(row_idx, col_idx)
                    col_idx += 1
