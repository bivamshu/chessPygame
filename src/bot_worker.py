"""Runs bot searches in a separate process so the GUI never stutters.

A single worker process is kept alive (ProcessPoolExecutor with one worker);
its bot object - and therefore its transposition table - is reused between
moves. Cancelling (new game / undo) terminates the worker and starts a new one.
"""
import os
import time
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

_bot = None  # lives inside the worker process


def search(board, color, settings):
    """Worker-side entry point. Returns a plain, picklable result dict."""
    global _bot
    from v8 import IntelligentBot
    if _bot is None:
        _bot = IntelligentBot(board)
    _bot.board = board
    _bot.depth = settings.get('depth', 4)
    _bot.time_limit = settings.get('time_limit')
    _bot.max_time = settings.get('max_time')
    _bot.randomness = settings.get('randomness', 0)
    _bot.use_book = settings.get('use_book', True)
    piece, move, score = _bot.select_move(color, return_eval=True)
    if move is None:
        return {'move': None, 'info': _bot.last_info}
    return {
        'move': ((move.initial.row, move.initial.col),
                 (move.final.row, move.final.col), move.promotion),
        'score': score,
        'info': _bot.last_info,
    }


class BotProcess:
    """GUI-side handle: start a search, poll for the result, cancel."""

    def __init__(self):
        self.executor = None
        self.future = None
        self.started = 0.0

    def _ensure_executor(self):
        if self.executor is None:
            self.executor = ProcessPoolExecutor(max_workers=1)

    @property
    def thinking(self):
        return self.future is not None and not self.future.done()

    def start(self, board, color, settings):
        self._ensure_executor()
        self.started = time.time()
        self.future = self.executor.submit(search, board, color, settings)

    def poll(self):
        """None while thinking (or idle); the result dict once, when done."""
        if self.future is None or not self.future.done():
            return None
        future, self.future = self.future, None
        try:
            return future.result()
        except Exception as exc:  # worker crashed
            return {'move': None, 'error': repr(exc)}

    def cancel(self):
        """Drop the current search. A running search is killed with its process."""
        if self.future is not None and not self.future.done():
            self.shutdown()
        self.future = None

    def shutdown(self):
        if self.executor is not None:
            # ProcessPoolExecutor cannot interrupt a running task; terminate it.
            for proc in list(getattr(self.executor, '_processes', {}).values()):
                proc.terminate()
            self.executor.shutdown(wait=False, cancel_futures=True)
            self.executor = None
