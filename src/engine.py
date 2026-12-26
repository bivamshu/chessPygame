"""Stockfish for the training modes: finding the executable and analysing positions
without blocking the window (one engine, used from one background thread)."""
import json
import os
import shutil
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.engine

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
MATE = 100_000

# cp: centipawns for the side to move (mates count as MATE - moves); line: UCI moves
Line = namedtuple('Line', 'cp line')


def find_stockfish():
    """Path from STOCKFISH_PATH, the match GUI's setting, or PATH; None if not found."""
    candidates = [os.environ.get('STOCKFISH_PATH')]
    try:
        with open(os.path.join(ROOT, 'match_gui_settings.json'), encoding='utf-8') as f:
            candidates.append(json.load(f).get('path'))
    except (OSError, ValueError):
        pass
    candidates.append(shutil.which('stockfish'))
    return next((c for c in candidates if c and os.path.isfile(c)), None)


class Engine:

    def __init__(self, path=None):
        self.path = path or find_stockfish()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.process = None

    @property
    def available(self):
        return self.path is not None

    def _analyse(self, fen, seconds, multipv, only):
        if self.process is None:
            self.process = chess.engine.SimpleEngine.popen_uci(self.path)
        board = chess.Board(fen)
        root = [chess.Move.from_uci(u) for u in only] if only else None
        infos = self.process.analyse(board, chess.engine.Limit(time=seconds),
                                     multipv=multipv, root_moves=root)
        return [Line(i['score'].relative.score(mate_score=MATE), [m.uci() for m in i.get('pv', [])])
                for i in infos]

    def analyse(self, fen, seconds=0.3, multipv=1, only=None):
        """Future of a list of Lines, best first. `only` restricts the first move."""
        return self.pool.submit(self._analyse, fen, seconds, multipv, only)

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
        if self.process is not None:
            try:
                self.process.quit()
            except chess.engine.EngineError:
                self.process.close()
            self.process = None
