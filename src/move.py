
class Move:
    """A move between two squares.

    `promotion` is None, or one of 'queen', 'rook', 'bishop', 'knight' for a
    pawn reaching the last rank. Two moves are equal when they have the same
    squares and the same promotion piece.
    """

    def __init__(self, initial, final, promotion=None):
        # initial and final are squares
        self.initial = initial
        self.final = final
        self.promotion = promotion

    def __str__(self):
        s = f'({self.initial.col}, {self.initial.row}) -> ({self.final.col}, {self.final.row})'
        if self.promotion:
            s += f'={self.promotion}'
        return s

    def __repr__(self):
        return f'Move({self.uci()})'

    def __eq__(self, other):
        return (isinstance(other, Move) and self.initial == other.initial
                and self.final == other.final and self.promotion == other.promotion)

    def __hash__(self):
        return hash((self.initial.row, self.initial.col, self.final.row,
                     self.final.col, self.promotion))

    def uci(self):
        """Long algebraic / UCI notation, e.g. e2e4, e7e8q."""
        s = (f"{chr(self.initial.col + 97)}{8 - self.initial.row}"
             f"{chr(self.final.col + 97)}{8 - self.final.row}")
        if self.promotion:
            s += {'queen': 'q', 'rook': 'r', 'bishop': 'b', 'knight': 'n'}[self.promotion]
        return s
