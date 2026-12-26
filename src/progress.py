"""Progress in the opening, endgame and guess-the-move trainers.

Shares progress/training.sqlite with the puzzle trainer (puzzles.py).
"""
import datetime
import os
import sqlite3

OPENING_DAYS = [1, 3, 7, 14, 30, 60]     # days until a known line is asked again

SCHEMA = """
CREATE TABLE IF NOT EXISTS opening_lines (side TEXT, line TEXT, box INTEGER, due TEXT,
                                          PRIMARY KEY (side, line));
CREATE TABLE IF NOT EXISTS endgames (id TEXT PRIMARY KEY, tries INTEGER, passed INTEGER);
CREATE TABLE IF NOT EXISTS guesses (n INTEGER PRIMARY KEY, game TEXT, time TEXT,
                                    points INTEGER, possible INTEGER);
"""


class Progress:

    def __init__(self, path, today=datetime.date.today):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.today = today
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    # ---- openings ----

    def opening_boxes(self, side):
        """{line: (box, is due)} for every line practised with `side`."""
        today = self.today().isoformat()
        return {line: (box, due <= today) for line, box, due in self.db.execute(
            'SELECT line, box, due FROM opening_lines WHERE side = ?', (side,))}

    def record_opening(self, side, line, ok):
        """A line recalled without a mistake waits longer; a mistake starts it over."""
        row = self.db.execute('SELECT box FROM opening_lines WHERE side = ? AND line = ?',
                              (side, line)).fetchone()
        box = min(row[0] + 1, len(OPENING_DAYS) - 1) if ok and row else 0
        due = self.today() + datetime.timedelta(days=OPENING_DAYS[box] if ok else 0)
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO opening_lines VALUES (?, ?, ?, ?)',
                            (side, line, box, due.isoformat()))

    # ---- endgames ----

    def endgame_results(self):
        """{id: (tries, times passed)}"""
        return {i: (t, p) for i, t, p in self.db.execute('SELECT id, tries, passed FROM endgames')}

    def record_endgame(self, endgame_id, passed):
        with self.db:
            self.db.execute('INSERT INTO endgames VALUES (?, 1, ?) ON CONFLICT (id) DO UPDATE '
                            'SET tries = tries + 1, passed = passed + excluded.passed',
                            (endgame_id, int(passed)))

    # ---- guess the move ----

    def guessed_games(self):
        return {g for g, in self.db.execute('SELECT DISTINCT game FROM guesses')}

    def record_guess(self, game, points, possible):
        with self.db:
            self.db.execute('INSERT INTO guesses (game, time, points, possible) VALUES (?, ?, ?, ?)',
                            (game, datetime.datetime.now().isoformat(timespec='seconds'), points, possible))

    def guess_average(self):
        """(percent over the last 10 games, games played)"""
        rows = self.db.execute('SELECT points, possible FROM guesses ORDER BY n DESC').fetchall()
        possible = sum(p for _, p in rows[:10])
        return (100 * sum(p for p, _ in rows[:10]) // possible if possible else 0), len(rows)
