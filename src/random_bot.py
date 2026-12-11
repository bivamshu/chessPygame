import random
from move import Move

class RandomBot:
    def __init__(self, board, depth=None, **kwargs):
        # depth is accepted (and ignored) so MatchManager can build any bot the same way
        self.board = board

    def select_move(self, color, return_eval=False):
        valid_moves = self.board.get_all_valid_moves(color)
        if not valid_moves:
            return (None, None, 0) if return_eval else (None, None)
        piece, move = random.choice(valid_moves)
        return (piece, move, 0) if return_eval else (piece, move)