"""Stockfish (or any UCI engine) wrapped in the same interface as our bots, so it
can be used in MatchManager series and in bot_vs_stockfish.py.

The engine path comes from the `path` argument or the STOCKFISH_PATH
environment variable. Strength can be limited with `elo` (UCI_LimitStrength /
UCI_Elo, typically 1320-3190) or `skill` (Skill Level 0-20).
"""
import os

import chess
import chess.engine

from notation import find_move


class StockfishBot:
    def __init__(self, board, depth=None, path=None, elo=None, skill=None,
                 movetime=0.1, engine_depth=None, **kwargs):
        """
        board         our Board (read via FEN before every move)
        depth         ignored (MatchManager passes it to every bot); use engine_depth
        path          engine executable, or a command list
        elo           limit strength to this Elo (UCI_LimitStrength + UCI_Elo)
        skill         Stockfish 'Skill Level' 0..20
        movetime      seconds per move
        engine_depth  fixed search depth instead of movetime
        """
        self.board = board
        path = path or os.environ.get('STOCKFISH_PATH')
        if not path:
            raise ValueError('Stockfish path missing: pass path=... or set STOCKFISH_PATH')
        self.engine = chess.engine.SimpleEngine.popen_uci(path)
        options = {}
        if elo is not None:
            options['UCI_LimitStrength'] = True
            options['UCI_Elo'] = int(elo)
        if skill is not None:
            options['Skill Level'] = int(skill)
        if options:
            self.engine.configure(options)
        self.limit = (chess.engine.Limit(depth=engine_depth) if engine_depth
                      else chess.engine.Limit(time=movetime))

    def select_move(self, color, return_eval=False):
        cboard = chess.Board(self.board.fen())
        result = self.engine.play(cboard, self.limit, info=chess.engine.INFO_SCORE)
        if result.move is None:
            return (None, None, 0) if return_eval else (None, None)
        piece, move = find_move(self.board, result.move.uci())
        if move is None:
            raise RuntimeError(f'engine move {result.move.uci()} not legal on our board: '
                               f'{self.board.fen()}')
        if return_eval:
            score = result.info.get('score')
            cp = score.pov(chess.WHITE if color == 'white' else chess.BLACK).score(mate_score=100000) \
                if score else 0
            return piece, move, cp
        return piece, move

    def close(self):
        try:
            self.engine.quit()
        except Exception:
            pass

    def __del__(self):
        self.close()
