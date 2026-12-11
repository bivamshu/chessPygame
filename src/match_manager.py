"""Bot-vs-bot match runner.

Usage (from the repo root):
    python src/match_manager.py            # v6 vs v4, 20 games
or from code:
    MatchManager(BotA, BotB, depth=2).run_series(games=20)
"""
import random
import time
import traceback

from board import Board


class MatchManager:
    def __init__(self, bot_a_cls, bot_b_cls, depth=2, name_a=None, name_b=None,
                 max_moves=200, opening_plies=4, seed=0, verbose=False):
        self.bot_a_cls = bot_a_cls
        self.bot_b_cls = bot_b_cls
        self.depth = depth
        self.name_a = name_a or f"{bot_a_cls.__module__}.{bot_a_cls.__name__}"
        self.name_b = name_b or f"{bot_b_cls.__module__}.{bot_b_cls.__name__}"
        self.max_moves = max_moves          # plies
        self.opening_plies = opening_plies  # random plies to diversify games
        self.rng = random.Random(seed)
        self.verbose = verbose

    # ------------------------------------------------------------------

    def random_opening(self):
        """Return a list of random legal plies as ((fr, fc), (tr, tc)) tuples."""
        board = Board()
        plies = []
        for _ in range(self.opening_plies):
            moves = board.get_all_valid_moves(board.next_player)
            if not moves:
                break
            piece, move = self.rng.choice(moves)
            plies.append(((move.initial.row, move.initial.col), (move.final.row, move.final.col)))
            board.make_move(piece, move)
            board.next_turn()
        return plies

    @staticmethod
    def apply_opening(board, plies):
        for (fr, fc), (tr, tc) in plies:
            piece = board.squares[fr][fc].piece
            board.calc_moves(piece, fr, fc)
            move = next(m for m in piece.moves if (m.final.row, m.final.col) == (tr, tc))
            board.make_move(piece, move)
            board.next_turn()

    @staticmethod
    def position_key(board):
        # placement + side to move + castling rights + en passant square
        return ' '.join(board.fen().split()[:4])

    def play_game(self, white_cls, black_cls, opening):
        """Play one game. Returns (winner, reason) - winner is 'white', 'black',
        'draw' or 'error'."""
        board = Board()
        self.apply_opening(board, opening)
        bots = {'white': white_cls(board, depth=self.depth),
                'black': black_cls(board, depth=self.depth)}
        seen = {}
        plies = 0

        while True:
            color = board.next_player  # side to move comes from the board

            result = board.game_result(color)
            if result:
                reason, winner = result
                return (winner or 'draw'), reason

            key = self.position_key(board)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3:
                return 'draw', 'threefold repetition'
            if board.halfmove_clock >= 100:
                return 'draw', '50-move rule'
            if plies >= self.max_moves:
                return 'draw', 'move cap'

            try:
                piece, move = bots[color].select_move(color)[:2]
            except Exception:
                traceback.print_exc()
                return 'error', f'{color} bot raised an exception'
            if piece is None or move is None:
                return 'error', f'{color} bot returned no move'

            if self.verbose:
                print(f"  {plies + 1}. {color} {piece.name} {move}")
            board.make_move(piece, move)
            board.next_turn()
            plies += 1

    # ------------------------------------------------------------------

    def run_series(self, games=10):
        score = {self.name_a: 0, self.name_b: 0, 'draws': 0, 'errors': 0}
        reasons = {}
        start = time.time()
        print(f"{self.name_a} vs {self.name_b} - {games} games, depth {self.depth}")
        print('-' * 60)

        opening = None
        for g in range(games):
            # each opening is played twice, once with each colour assignment
            if g % 2 == 0:
                opening = self.random_opening()
            a_is_white = g % 2 == 0
            white_cls, black_cls = ((self.bot_a_cls, self.bot_b_cls) if a_is_white
                                    else (self.bot_b_cls, self.bot_a_cls))
            white_name, black_name = ((self.name_a, self.name_b) if a_is_white
                                      else (self.name_b, self.name_a))

            t0 = time.time()
            winner, reason = self.play_game(white_cls, black_cls, opening)
            reasons[reason] = reasons.get(reason, 0) + 1

            if winner == 'white':
                score[white_name] += 1
                text = f'{white_name} wins'
            elif winner == 'black':
                score[black_name] += 1
                text = f'{black_name} wins'
            elif winner == 'draw':
                score['draws'] += 1
                text = 'draw'
            else:
                score['errors'] += 1
                text = 'ERROR'
            print(f"Game {g + 1}/{games}: {white_name} (W) vs {black_name} (B): "
                  f"{text} by {reason} [{time.time() - t0:.1f}s, total {time.time() - start:.0f}s]")

        played = games - score['errors']
        print('\n' + '=' * 60)
        print('FINAL RESULTS')
        print('=' * 60)
        for key in (self.name_a, self.name_b, 'draws', 'errors'):
            pct = (score[key] / played * 100) if played and key != 'errors' else 0
            print(f"{key:30} {score[key]:4}" + (f"  ({pct:.1f}%)" if key != 'errors' else ''))
        print('Terminations:', ', '.join(f'{r}: {n}' for r, n in reasons.items()))
        return score


if __name__ == '__main__':
    from v4 import IntelligentBot as BotV4
    from v6 import IntelligentBot as BotV6
    MatchManager(BotV6, BotV4, depth=2, name_a='v6', name_b='v4').run_series(games=20)
