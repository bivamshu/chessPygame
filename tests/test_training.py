"""Tests for the opening, endgame, strategy and review trainers (no engine needed)."""
import datetime
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

chess = pytest.importorskip('chess')
import chess.pgn  # noqa: E402

import endgame_mode  # noqa: E402
import main  # noqa: E402
import puzzles  # noqa: E402
import strategy_mode  # noqa: E402
from board import Board  # noqa: E402
from endgames import ENDGAMES  # noqa: E402
from engine import Line  # noqa: E402
from notation import find_move  # noqa: E402
from openings import IDEAS, Openings  # noqa: E402
from progress import OPENING_DAYS, Progress  # noqa: E402
from review_mode import accuracy, label_for, win_chance  # noqa: E402
from structures import STRUCTURES, position  # noqa: E402


class Done:
    """A finished future."""
    def __init__(self, value):
        self.value = value

    def done(self):
        return True

    def result(self):
        return self.value

    def cancel(self):
        pass


class FakeEngine:
    """Answers with `cp` for the side to move and the first legal move."""
    available = True
    cp = 0

    def analyse(self, fen, seconds=0, multipv=1, only=None):
        moves = only or [m.uci() for m in chess.Board(fen).legal_moves][:multipv]
        return Done([Line(self.cp - 100 * i, [m]) for i, m in enumerate(moves)])

    def close(self):
        pass


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(puzzles, 'PROGRESS_DB', str(tmp_path / 'p.sqlite'))
    monkeypatch.setattr(strategy_mode, 'BOOKS_DIR', str(tmp_path / 'books'))
    monkeypatch.setattr(main, 'ANIM_SECONDS', 0)
    a = main.Main()
    a.modes['hub']._engine = FakeEngine()
    yield a
    for m in a.modes.values():
        m.close()
    a.bot.shutdown()
    a.analysis.shutdown()


def settle(app):
    """Run automatic moves until the player can move or nothing is left to do."""
    m = app.mode
    for _ in range(200):
        app.anim = None
        if m.can_move():
            return
        m.auto_at = 0.001 if m.auto_at else m.auto_at
        if getattr(m, 'restart_at', None):
            m.restart_at = 0.001
        m.update()


def play(app, uci):
    assert app.human_can_move()
    app.do_move(*find_move(app.board, uci))


# ----------------------------------------------------------------- data

def test_every_opening_line_is_legal_on_our_board():
    book = Openings()
    assert len(book.lines) > 3000 and not [f for f in IDEAS if f not in book.families]
    for line in list(book.lines.values())[::40]:
        board = Board()
        for uci in line.moves:
            piece, move = find_move(board, uci)
            assert move is not None, line
            board.move(piece, move)
            board.next_turn()


def test_opening_sides_and_search():
    book = Openings()
    assert book.side_of('Italian Game') == 'white' and book.side_of('Sicilian Defense') == 'black'
    assert 'Sicilian Defense' in book.search('najdorf')


def test_endgames_and_structures_are_valid():
    assert len({e.id for e in ENDGAMES}) == len(ENDGAMES)
    for e in ENDGAMES:
        assert chess.Board(e.fen).is_valid(), e.id
    for s in STRUCTURES:
        assert chess.Board(position(s)).is_valid(), s.id


# ----------------------------------------------------------------- openings

def test_opening_schedule(tmp_path):
    day = [datetime.date(2026, 1, 1)]
    p = Progress(str(tmp_path / 'p.sqlite'), today=lambda: day[0])
    p.record_opening('white', 'x', True)
    for days in OPENING_DAYS:
        assert not p.opening_boxes('white')['x'][1]
        day[0] += datetime.timedelta(days=days)
        assert p.opening_boxes('white')['x'][1]
        p.record_opening('white', 'x', True)
    p.record_opening('white', 'x', False)
    assert p.opening_boxes('white')['x'] == (0, True) and not p.opening_boxes('black')
    p.close()


def test_learn_then_recall_as_black(app):
    app.open_mode('openings')
    m = app.mode
    m.action('family', 'Caro-Kann Defense')
    m.action('drill')
    assert m.side == 'black' and m.learning and m.line.id == 'e2e4 c7c6'
    settle(app)
    play(app, 'c7c6')
    settle(app)
    assert not m.learning
    play(app, 'c7c6')
    assert m.done and not m.missed
    assert m.app.modes['hub'].progress.opening_boxes('black')['e2e4 c7c6'] == (0, False)
    m.action('next')
    assert m.line.id != 'e2e4 c7c6'


# ----------------------------------------------------------------- endgames

def start_endgame(app, endgame_id, cp):
    app.modes['hub'].engine.cp = cp
    app.open_mode('endgames')
    app.mode.action('start', endgame_id)
    settle(app)
    return app.mode


def test_slip_take_back_and_no_pass(app):
    m = start_endgame(app, 'kp_sixth', 0)           # after the move the engine says 0.00
    fen = app.board.fen()
    play(app, 'e6d6')
    m.auto_at = 0
    m.update()
    assert m.outcome == 'slip' and not app.human_can_move()
    m.action('takeback')
    assert app.board.fen() == fen and app.human_can_move() and app.san_moves == []
    assert m.app.modes['hub'].progress.endgame_results() == {'kp_sixth': (1, 0)}


def test_mate_passes(app):
    m = start_endgame(app, 'krrk', -5000)
    app.board.load_fen('3k4/R7/8/8/8/8/8/4K2R w - - 0 1')
    play(app, 'h1h8')
    assert m.outcome == 'passed'
    assert m.app.modes['hub'].progress.endgame_results()['krrk'] == (1, 1)


def test_holding_long_enough_passes(app, monkeypatch):
    monkeypatch.setattr(endgame_mode, 'HOLD_MOVES', 2)
    m = start_endgame(app, 'philidor', 0)
    for _ in range(2):
        play(app, next(iter(chess.Board(app.board.fen()).legal_moves)).uci())
        if not m.outcome:
            settle(app)
    assert m.outcome == 'passed'


# ----------------------------------------------------------------- guess the move

def test_guessing_from_a_book_with_comments(app, tmp_path):
    app.open_mode('strategy')
    book = tmp_path / 'books' / 'mine.pgn'
    book.write_text('[White "A"]\n[Black "B"]\n[Result "1-0"]\n[SetUp "1"]\n'
                    '[FEN "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"]\n\n1. Kg2 {A quiet [%clk 1] move} Kf8 2. Ra8+ Ke7 1-0\n')
    app.mode.open()
    m = app.mode
    assert m.files == [str(book)]
    m.action('file', str(book))
    m.action('game', m.index(str(book))[0][0])
    settle(app)
    play(app, 'g1g2')
    assert m.points == 3 and m.comment == 'A quiet move'
    settle(app)
    play(app, 'g2g3')                               # fake engine: 100 better than the game move
    m.update()
    settle(app)
    assert m.finished and (m.points, m.possible) == (6, 6)
    assert app.modes['hub'].progress.guess_average() == (100, 1)
    assert [strategy_mode.points_for(x) for x in (-50, 20, 50, 100, 300)] == [3, 3, 2, 1, 0]


# ----------------------------------------------------------------- review and own puzzles

def test_review_formulas():
    assert win_chance(0) == 50 and win_chance(100000) > 97
    assert label_for(35)[0] == 'Blunder' and label_for(5) is None
    assert accuracy([0, 0]) > 99 and accuracy([50]) < 15


@pytest.mark.skipif(not os.path.exists(puzzles.PUZZLE_DB), reason='puzzle library not built')
def test_review_to_puzzle(app):
    engine = app.modes['hub'].engine
    # after 2...Qh4# the reviewer must see 2. g4 as a blunder
    scores = {2: 0, 3: 900}

    def analyse(fen, seconds=0, multipv=1, only=None):
        ply = 2 * (int(fen.split()[5]) - 1) + (fen.split()[1] == 'b')
        moves = {2: ['b1c3', 'd2d4', 'a2a3'], 3: ['d8h4']}.get(ply) or \
            [next(iter(chess.Board(fen).legal_moves)).uci()]
        return Done([Line(scores.get(ply, 0) - 10 * i ** 6, [u]) for i, u in enumerate(moves[:multipv])])
    engine.analyse = analyse
    app.open_mode('review', '[White "Human"]\n[Black "Bot"]\n[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1\n')
    m = app.mode
    for _ in range(3):
        m.update()
    assert m.screen == 'result' and m.me == 'white'
    assert [(e['ply'], e['best'], e['accept']) for e in m.errors] == [(2, 'b1c3', ['b1c3', 'd2d4'])]
    assert app.view_ply == 2 and app.view_board().fen().startswith('rnbqkbnr/pppp1ppp')
    m.action('add')
    assert m.added == 1
    m.add_puzzles()
    assert m.added == 0                             # not twice

    app.open_mode('puzzles')
    p = app.mode
    assert p.due == 1
    p.action('review')
    settle(app)
    rating = p.store.rating
    play(app, 'd2d4')                               # the other good move is accepted
    assert p.outcome is True and p.store.rating == rating and p.store.due_count() == 0


def test_game_from_a_position(app):
    fen = position(STRUCTURES[0])
    app.start_game(fen, 'black')
    assert app.board.fen() == fen and app.human_color == 'black' and app.game.flipped
    app.do_move(*find_move(app.board, 'f1e1'))
    game = chess.pgn.read_game(__import__('io').StringIO(app.game_pgn()))
    assert not game.errors and game.end().board().fen().split()[0] == app.board.fen().split()[0]
    app.run_action(('menu', None))
    app.start_game()
    assert app.board.fen().startswith('rnbqkbnr/pppppppp') and app.start_fen is None
