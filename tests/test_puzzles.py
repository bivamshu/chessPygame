"""Tests for the puzzle library, rating, review queue and solving logic."""
import datetime
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

import puzzles  # noqa: E402
from board import Board  # noqa: E402
from notation import find_move  # noqa: E402

FORK = ('q3k1nr/1pp1nQpp/3p4/1P2p3/4P3/B1PP1b2/B5PP/5K2 b k - 0 17', 'e8d7 a2e6 d7d8 f7f8')
# two different mates in one (a1a8 is the listed one)
TWO_MATES = ('7k/5ppp/8/8/8/8/8/RR4K1 b - - 0 1', 'h8g8 a1a8')


class Clock:
    def __init__(self):
        self.day = datetime.date(2026, 1, 1)

    def __call__(self):
        return self.day


@pytest.fixture
def paths(tmp_path):
    lib = str(tmp_path / 'lib.sqlite')
    db = sqlite3.connect(lib)
    db.executescript(puzzles.LIBRARY_SCHEMA)
    rows = [('fork', *FORK, 1000, 'fork mateIn2', ''), ('mate', *TWO_MATES, 1020, 'mateIn1', ''),
            ('hard', *FORK, 2500, 'fork', '')]
    db.executemany('INSERT INTO puzzles VALUES (?, ?, ?, ?, ?, ?)', rows)
    db.executemany('INSERT INTO puzzle_themes VALUES (?, ?, ?)',
                   [(t, r[3], r[0]) for r in rows for t in r[4].split()])
    db.commit()
    db.close()
    return lib, str(tmp_path / 'progress' / 'p.sqlite')


@pytest.fixture
def store(paths):
    s = puzzles.PuzzleStore(*paths, today=Clock())
    yield s
    s.close()


def test_rating_moves_with_results_and_is_saved(paths, store):
    p = store.get('fork')
    assert store.record(p, True) > 0
    high = store.rating
    assert store.record(p, False) < 0
    assert store.rating < high
    again = puzzles.PuzzleStore(*paths)
    assert again.rating == store.rating
    again.close()


def test_start_rating_until_first_attempt(store):
    store.set_start_rating(1500)
    assert store.rating == 1500


def test_choice_prefers_level_then_unseen_then_oldest(store):
    assert store.next_puzzle('fork').id == 'fork'           # near 1000, not the 2500 one
    store.record(store.get('fork'), True)
    assert store.next_puzzle('fork').id == 'hard'           # only unseen one left
    store.record(store.get('hard'), True)
    assert store.next_puzzle('fork').id == 'fork'           # all seen: longest ago
    assert store.next_puzzle('zugzwang') is None


def test_review_queue(store):
    p = store.get('fork')
    store.record(p, False)
    rating = store.rating
    assert store.due_count() == 0                           # not on the same day
    for days in puzzles.REVIEW_DAYS:
        store.today.day += datetime.timedelta(days=days - 1)
        assert store.due_count() == 0
        store.today.day += datetime.timedelta(days=1)
        assert store.next_review().id == 'fork'
        store.record(p, True, review=True)
    store.today.day += datetime.timedelta(days=365)
    assert store.due_count() == 0                           # learned
    assert store.rating == rating                           # reviews are unrated
    assert store.theme_stats()['fork'] == (0, 1)


def test_failed_review_starts_over(store):
    p = store.get('fork')
    store.record(p, False)
    store.today.day += datetime.timedelta(days=1)
    store.record(p, True, review=True)
    store.today.day += datetime.timedelta(days=3)
    store.record(p, False, review=True)
    store.today.day += datetime.timedelta(days=1)
    assert store.due_count() == 1


# ----------------------------------------------------------------- solving

@pytest.fixture
def app(paths, monkeypatch):
    main = pytest.importorskip('main')
    monkeypatch.setattr(puzzles, 'PUZZLE_DB', paths[0])
    monkeypatch.setattr(puzzles, 'PROGRESS_DB', paths[1])
    a = main.Main()
    a.run_action(('open', 'puzzles'))
    yield a
    [m.close() for m in a.modes.values()]
    a.bot.shutdown()
    a.analysis.shutdown()


def settle(app):
    """Run pending automatic moves without waiting."""
    pm = app.mode
    while pm.auto_at is not None:
        pm.auto_at = 0
        app.anim = None
        pm.update()
    app.anim = None


def play(app, uci):
    frm, to = [(8 - int(uci[i + 1]), ord(uci[i]) - 97) for i in (0, 2)]
    assert app.human_can_move()
    app.try_move(frm, to)


def test_solving_a_puzzle(app):
    pm = app.mode
    pm.load(pm.store.get('fork'))
    assert not app.human_can_move()                         # opponent moves first
    settle(app)
    play(app, 'a2e6')
    assert pm.outcome is None
    settle(app)
    play(app, 'f7f8')
    assert pm.finished and pm.outcome is True and pm.store.rating > 1000


def test_wrong_move_counts_once_and_can_be_corrected(app):
    pm = app.mode
    pm.load(pm.store.get('fork'))
    settle(app)
    fen = app.board.fen()
    play(app, 'f7f3')
    assert pm.outcome is False and app.board.fen() == fen   # the move is not made
    rating = pm.store.rating
    for uci in ('a2e6', 'f7f8'):
        play(app, uci)
        settle(app)
    assert pm.finished and pm.outcome is False
    assert pm.store.rating == rating and pm.store.rated_count == 1
    pm.action('retry')
    settle(app)
    play(app, 'f7f3')
    assert pm.store.rated_count == 1                        # retries are not recorded


def test_any_mate_is_accepted(app):
    pm = app.mode
    pm.load(pm.store.get('mate'))
    settle(app)
    play(app, 'b1b8')
    assert pm.finished and pm.outcome is True


def test_hint_and_solution_count_as_a_miss(app):
    pm = app.mode
    pm.load(pm.store.get('fork'))
    settle(app)
    pm.hint()
    assert app.game.marks == {(6, 0)} and pm.outcome is False
    pm.show_solution()
    settle(app)
    assert pm.finished and app.san_moves[-1] == 'Qf8#' and pm.store.rated_count == 1


# ----------------------------------------------------------------- shipped library

@pytest.mark.skipif(not os.path.exists(puzzles.PUZZLE_DB), reason='puzzle library not built')
def test_shipped_library(tmp_path):
    s = puzzles.PuzzleStore(progress=str(tmp_path / 'p.sqlite'))
    for theme in puzzles.THEMES:
        assert theme in s.next_puzzle(theme).themes
    ids = [r[0] for r in s.db.execute('SELECT id FROM lib.puzzles ORDER BY id LIMIT 300')]
    for pid in ids:                                         # our rules engine agrees with Lichess
        p = s.get(pid)
        board = Board()
        board.load_fen(p.fen)
        for uci in p.moves:
            piece, move = find_move(board, uci)
            assert move is not None, (pid, uci)
            board.move(piece, move)
            board.next_turn()
        if any(t.startswith('mateIn') for t in p.themes):
            assert board.is_checkmate(board.next_player), pid
    s.close()
