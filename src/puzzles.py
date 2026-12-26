"""Puzzle library and training progress (no pygame here).

Two SQLite files:
- puzzles/puzzles.sqlite    read-only library, built by tools/import_puzzles.py
- progress/training.sqlite  the player's own attempts, rating and review queue
"""
import datetime
import hashlib
import os
import sqlite3
from collections import namedtuple

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
PUZZLE_DB = os.path.join(ROOT, 'puzzles', 'puzzles.sqlite')
PROGRESS_DB = os.path.join(ROOT, 'progress', 'training.sqlite')

# Lichess theme tag -> label, grouped as on the puzzle menu
THEME_GROUPS = [
    ('Checkmates', [
        ('mateIn1', 'Mate in 1'), ('mateIn2', 'Mate in 2'), ('mateIn3', 'Mate in 3'),
        ('backRankMate', 'Back rank'), ('smotheredMate', 'Smothered'), ('mateIn4', 'Mate in 4')]),
    ('Tactics', [
        ('fork', 'Fork'), ('pin', 'Pin'), ('skewer', 'Skewer'),
        ('discoveredAttack', 'Discovered'), ('doubleCheck', 'Double check'), ('hangingPiece', 'Hanging piece'),
        ('capturingDefender', 'Take defender'), ('deflection', 'Deflection'), ('attraction', 'Attraction'),
        ('trappedPiece', 'Trapped piece'), ('intermezzo', 'In-between'), ('sacrifice', 'Sacrifice')]),
    ('Attack and defence', [
        ('kingsideAttack', 'Kingside'), ('exposedKing', 'Exposed king'), ('advancedPawn', 'Advanced pawn'),
        ('defensiveMove', 'Defence'), ('quietMove', 'Quiet move'), ('middlegame', 'Middlegame')]),
    ('Endgames', [
        ('pawnEndgame', 'Pawn'), ('rookEndgame', 'Rook'), ('queenEndgame', 'Queen'),
        ('bishopEndgame', 'Bishop'), ('knightEndgame', 'Knight'), ('zugzwang', 'Zugzwang')]),
]
THEMES = {key: label for _, group in THEME_GROUPS for key, label in group}

START_RATING = 1000
MIN_RATING, MAX_RATING = 400, 3000
REVIEW_DAYS = [1, 3, 7, 21]     # days until a missed puzzle comes back, per success

Puzzle = namedtuple('Puzzle', 'id fen moves rating themes url accept', defaults=[()])

LIBRARY_SCHEMA = """
CREATE TABLE puzzles (id TEXT PRIMARY KEY, fen TEXT, moves TEXT, rating INTEGER,
                      themes TEXT, url TEXT) WITHOUT ROWID;
CREATE TABLE puzzle_themes (theme TEXT, rating INTEGER, id TEXT,
                            PRIMARY KEY (theme, rating, id)) WITHOUT ROWID;
CREATE INDEX puzzles_rating ON puzzles (rating);
"""
PROGRESS_SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (n INTEGER PRIMARY KEY, puzzle_id TEXT, time TEXT,
    solved INTEGER, review INTEGER, themes TEXT, puzzle_rating INTEGER, rating_after REAL);
CREATE INDEX IF NOT EXISTS attempts_puzzle ON attempts (puzzle_id);
CREATE TABLE IF NOT EXISTS review (puzzle_id TEXT PRIMARY KEY, box INTEGER, due TEXT);
CREATE TABLE IF NOT EXISTS own_puzzles (id TEXT PRIMARY KEY, fen TEXT, moves TEXT, accept TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value REAL);
"""


class PuzzleStore:

    def __init__(self, library=None, progress=None, today=datetime.date.today):
        library = os.path.abspath(library or PUZZLE_DB)
        progress = os.path.abspath(progress or PROGRESS_DB)
        if not os.path.exists(library):
            raise FileNotFoundError(library)
        os.makedirs(os.path.dirname(progress), exist_ok=True)
        self.today = today
        self.db = sqlite3.connect(progress)
        self.db.executescript(PROGRESS_SCHEMA)
        self.db.execute('ATTACH ? AS lib', (library,))
        self.db.execute('CREATE TEMP VIEW known AS SELECT id FROM lib.puzzles '
                        'UNION ALL SELECT id FROM main.own_puzzles')

    def close(self):
        self.db.close()

    def _one(self, sql, args=()):
        return self.db.execute(sql, args).fetchone()

    # ---- rating -------------------------------------------------------

    @property
    def rated_count(self):
        return self._one('SELECT COUNT(*) FROM attempts WHERE review = 0')[0]

    @property
    def rating(self):
        row = (self._one('SELECT rating_after FROM attempts ORDER BY n DESC LIMIT 1')
               or self._one("SELECT value FROM settings WHERE key = 'start_rating'"))
        return row[0] if row else START_RATING

    def set_start_rating(self, value):
        """Only has an effect until the first attempt."""
        value = max(MIN_RATING, min(MAX_RATING, value))
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES ('start_rating', ?)", (value,))

    # ---- choosing puzzles ----------------------------------------------

    def next_puzzle(self, theme=None, offset=0):
        """A random unseen puzzle near the player's rating + offset. Once every
        puzzle of a theme has been seen, the one seen longest ago returns."""
        target = self.rating + offset
        source = 'lib.puzzle_themes' if theme else 'lib.puzzles'
        where = 'theme = ? AND ' if theme else ''
        args = [theme] if theme else []
        unseen = 'id NOT IN (SELECT puzzle_id FROM attempts)'
        for width in (75, 150, 300):
            row = self._one(f'SELECT id FROM {source} WHERE {where} rating BETWEEN ? AND ? '
                            f'AND {unseen} ORDER BY RANDOM() LIMIT 1',
                            args + [target - width, target + width])
            if row:
                return self.get(row[0])
        row = (self._one(f'SELECT id FROM {source} WHERE {where} {unseen} '
                         'ORDER BY ABS(rating - ?) LIMIT 1', args + [target])
               or self._one(f'SELECT id FROM {source} WHERE {where} 1 ORDER BY '
                            '(SELECT MAX(n) FROM attempts WHERE puzzle_id = id) LIMIT 1', args))
        return self.get(row[0]) if row else None

    def get(self, puzzle_id):
        row = self._one('SELECT id, fen, moves, rating, themes, url FROM lib.puzzles WHERE id = ?',
                        (puzzle_id,))
        if row:
            return Puzzle(row[0], row[1], row[2].split(), row[3], row[4].split(), row[5])
        row = self._one('SELECT id, fen, moves, accept, source FROM own_puzzles WHERE id = ?', (puzzle_id,))
        return Puzzle(row[0], row[1], row[2].split(), 0, [], row[4], tuple(row[3].split())) if row else None

    def add_own(self, fen, moves, accept, source):
        """A mistake from the player's own game: `fen` and the opponent's move before
        it, then the best move. `accept`: every good enough move. Joins the review
        queue at once. Returns False if it was already there."""
        puzzle_id = 'own-' + hashlib.sha1((fen + ' '.join(moves)).encode()).hexdigest()[:12]
        with self.db:
            new = self.db.execute('INSERT OR IGNORE INTO own_puzzles VALUES (?, ?, ?, ?, ?)',
                                  (puzzle_id, fen, ' '.join(moves), ' '.join(accept), source)).rowcount
            if new:
                self.db.execute('INSERT INTO review VALUES (?, 0, ?)', (puzzle_id, self.today().isoformat()))
        return bool(new)

    def due_count(self):
        return self._one('SELECT COUNT(*) FROM review JOIN known ON id = puzzle_id '
                         'WHERE due <= ?', (self.today().isoformat(),))[0]

    def next_review(self):
        row = self._one('SELECT puzzle_id FROM review JOIN known ON id = puzzle_id '
                        'WHERE due <= ? ORDER BY due, RANDOM() LIMIT 1', (self.today().isoformat(),))
        return self.get(row[0]) if row else None

    # ---- results --------------------------------------------------------

    def record(self, puzzle, solved, review=False):
        """Store a first try. Reviews move the puzzle through the queue but
        leave the rating alone. Returns the rating change."""
        before = after = self.rating
        if not review:
            expected = 1 / (1 + 10 ** ((puzzle.rating - before) / 400))
            k = max(20, 100 - 4 * self.rated_count)     # settles quickly, then steadies
            after = max(MIN_RATING, min(MAX_RATING, before + k * (solved - expected)))
        with self.db:
            self.db.execute('INSERT INTO attempts (puzzle_id, time, solved, review, themes, '
                            'puzzle_rating, rating_after) VALUES (?, ?, ?, ?, ?, ?, ?)',
                            (puzzle.id, datetime.datetime.now().isoformat(timespec='seconds'),
                             int(solved), int(review), ' '.join(puzzle.themes), puzzle.rating, after))
            box = -1
            if solved:
                row = self._one('SELECT box FROM review WHERE puzzle_id = ?', (puzzle.id,))
                if row is None:
                    return after - before       # solved and not in the queue
                box = row[0]
            box += 1
            if box >= len(REVIEW_DAYS):
                self.db.execute('DELETE FROM review WHERE puzzle_id = ?', (puzzle.id,))
            else:
                due = self.today() + datetime.timedelta(days=REVIEW_DAYS[box])
                self.db.execute('INSERT OR REPLACE INTO review VALUES (?, ?, ?)',
                                (puzzle.id, box, due.isoformat()))
        return after - before

    def theme_stats(self):
        """{theme: (solved, tried)} over first tries, reviews excluded."""
        stats = {}
        for themes, solved in self.db.execute('SELECT themes, solved FROM attempts WHERE review = 0'):
            for t in themes.split():
                if t in THEMES:
                    s, n = stats.get(t, (0, 0))
                    stats[t] = (s + solved, n + 1)
        return stats
