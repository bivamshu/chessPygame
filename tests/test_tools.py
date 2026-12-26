"""Tests for the engine (v7), opening book, statistics, notation/PGN and match tools."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from board import Board  # noqa: E402
from notation import pgn, find_move  # noqa: E402
from stats import elo_difference, sprt, opening_diversity  # noqa: E402

chess = pytest.importorskip("chess")
import chess.pgn  # noqa: E402
FAKE_ENGINE = [sys.executable, os.path.join(os.path.dirname(__file__), 'fake_uci_engine.py')]


def board_from(fen):
    b = Board()
    b.load_fen(fen)
    return b


# ----------------------------------------------------------------- engine v7

@pytest.mark.parametrize('fen,best', [
    ('6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1', 'a1a8'),                       # back-rank mate
    ('7k/8/5K2/8/8/8/8/6Q1 w - - 0 1', 'g1g7'),                          # mate, not stalemate
    ('r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4', 'h5f7'),  # scholar's mate
    ('rnb1kbnr/pppp1ppp/8/4p3/4q3/3P4/PPP1PPPP/RNBQKBNR w KQkq - 0 1', 'd3e4'),       # free queen
])
def test_v7_tactics(fen, best):
    from v7 import IntelligentBot
    b = board_from(fen)
    before = b.fen()
    piece, move = IntelligentBot(b, depth=3, use_book=False).select_move(b.next_player)
    assert move.uci() == best
    assert b.fen() == before  # search must leave the board untouched


def test_v7_time_limit_respected():
    import time
    from v7 import IntelligentBot
    b = board_from('r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4')
    bot = IntelligentBot(b, depth=20, time_limit=1.0, use_book=False)
    t = time.time()
    piece, move = bot.select_move('white')
    assert move is not None and time.time() - t < 2.0


def test_v7_eval_symmetric():
    from v7 import IntelligentBot
    fen = 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4'
    mirrored = chess.Board(fen).mirror().fen()
    a = IntelligentBot(board_from(fen)).evaluate('white')
    b = IntelligentBot(board_from(mirrored)).evaluate('black')
    assert a == b


def test_book_lines_are_legal_and_used():
    from book import get_book, book_move
    import random
    book = get_book()
    assert len(book) > 100
    piece, move = book_move(Board(), random.Random(1))
    assert move.uci() in ('e2e4', 'd2d4', 'c2c4', 'g1f3')


# ----------------------------------------------------------------- stats

def test_elo_difference():
    elo, margin = elo_difference(50, 0, 50)
    assert elo == pytest.approx(0) and margin > 0
    elo, _ = elo_difference(75, 0, 25)
    assert elo == pytest.approx(190.8, abs=0.5)
    assert elo_difference(10, 0, 0)[0] == float('inf')


def test_sprt_decisions():
    assert sprt(600, 200, 200)[3] == 'H1 accepted'
    assert sprt(200, 200, 600)[3] == 'H0 accepted'
    assert sprt(5, 5, 5)[3] == 'continue'


def test_opening_diversity():
    frac, distinct = opening_diversity([['e2e4'], ['e2e4'], ['d2d4']], plies=1)
    assert distinct == 2 and frac == pytest.approx(2 / 3)


# ----------------------------------------------------------------- notation / PGN

def test_pgn_roundtrip_with_python_chess():
    import io
    from notation import san
    b = Board()
    sans = []
    for uci in ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5']:
        piece, move = find_move(b, uci)
        sans.append(san(b, piece, move))
        b.make_move(piece, move)
        b.next_turn()
    text = pgn(sans, {'White': 'A', 'Black': 'B'}, '*')
    game = chess.pgn.read_game(io.StringIO(text))
    assert [m.uci() for m in game.mainline_moves()] == ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5']


# ----------------------------------------------------------------- match tools

def test_match_manager_with_fake_engine(tmp_path):
    import chess.pgn
    from match_manager import MatchManager, resolve_bot
    from stockfish_bot import StockfishBot
    mm = MatchManager(resolve_bot('v7'), StockfishBot, depth=1, name_a='v7', name_b='fake',
                      a_kwargs={'time_limit': 0.2, 'use_book': False},
                      b_kwargs={'path': FAKE_ENGINE, 'elo': 1500, 'skill': 3},
                      max_moves=40, log_eval=True)
    pgn_path, csv_path, json_path = tmp_path / 'g.pgn', tmp_path / 'g.csv', tmp_path / 'g.json'
    score = mm.run_series(2, pgn_path=pgn_path, csv_path=csv_path, json_path=json_path)
    assert score['errors'] == 0
    with open(pgn_path, encoding='utf-8') as f:
        games = [chess.pgn.read_game(f), chess.pgn.read_game(f)]
    assert all(g is not None and not g.errors for g in games)
    assert csv_path.exists() and json_path.exists()


def test_match_manager_openings_file_and_parallel(tmp_path):
    from match_manager import MatchManager, resolve_bot
    suite = tmp_path / 'suite.txt'
    suite.write_text('# test\nr1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3\n')
    mm = MatchManager(resolve_bot('random'), resolve_bot('random'), depth=1, name_a='r1', name_b='r2',
                      openings_file=str(suite), max_moves=30)
    score = mm.run_series(4, workers=2)
    assert score['errors'] == 0
    assert all(r['start_fen'].startswith('r1bqkbnr/pppp1ppp/2n5') for r in mm.results)


def test_match_gui_runs_series_against_engine(tmp_path, monkeypatch):
    """Headless run of the match GUI: worker process, live moves, W/D/L tally, saved files."""
    import time
    os.environ['SDL_VIDEODRIVER'] = 'dummy'
    import match_gui
    from match_manager import resolve_bot
    monkeypatch.setattr(match_gui, 'GAMES_DIR', str(tmp_path))
    monkeypatch.setattr(match_gui, 'SETTINGS_FILE', str(tmp_path / 'settings.json'))
    g = match_gui.MatchGUI()
    g.settings.update(games=2, bot_depth=1, openings='suite')
    g.start_with(resolve_bot('v7'), resolve_bot('stockfish'), 'v7', 'Stockfish 1350',
                 {'time_limit': 0.2, 'use_book': False}, {'path': FAKE_ENGINE, 'movetime': 0.01})
    start = time.time()
    while g.state == 'running' and time.time() - start < 120:
        g.frame()
        time.sleep(0.02)
    assert g.state == 'finished'
    w, d, l, e = g.tally()
    assert w + d + l == 2 and e == 0
    assert len(list(tmp_path.glob('*.pgn'))) == 1 and len(list(tmp_path.glob('*.csv'))) == 1
    import pygame
    pygame.quit()


def test_v7_forced_move_is_instant():
    import time
    from v7 import IntelligentBot
    b = board_from('7k/8/8/8/8/8/6r1/7K w - - 0 1')   # only legal move: Kxg2
    moves = b.get_all_valid_moves('white')
    assert len(moves) == 1
    bot = IntelligentBot(b, depth=10, time_limit=5.0, use_book=False)
    t = time.time()
    piece, move = bot.select_move('white')
    assert move == moves[0][1] and time.time() - t < 0.5 and bot.last_info.get('forced')


def test_v7_time_management_and_hard_limit():
    import time
    from v7 import IntelligentBot
    b = board_from('r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R1BQKB1R w KQ - 0 8')
    bot = IntelligentBot(b, depth=30, time_limit=0.6, max_time=1.5, use_book=False)
    t = time.time()
    piece, move = bot.select_move('white')
    elapsed = time.time() - t
    assert move is not None and elapsed < 1.5 + 0.4
    assert {'best_move_changes', 'partial_iteration_used'} <= set(bot.last_info)


def test_v7_eval_params_override():
    from v7 import IntelligentBot
    fen = 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4'
    base = IntelligentBot(board_from(fen)).evaluate('white')
    more_mobility = IntelligentBot(board_from(fen), eval_params={'mobility_scale': 3.0}).evaluate('white')
    assert base != more_mobility
    with pytest.raises(ValueError):
        IntelligentBot(Board(), eval_params={'no_such_weight': 1})


def test_gui_undo_restores_clocks():
    os.environ['SDL_VIDEODRIVER'] = 'dummy'
    import main
    from notation import find_move
    m = main.Main()
    m.settings.update(mode='pvp', time='3+2')
    m.start_game()
    board = m.game.board
    for uci, think in (('e2e4', 10), ('e7e5', 20)):
        m.clocks[board.next_player] -= think       # pretend the player thought
        piece, move = find_move(board, uci)
        m.do_move(piece, move)
    assert m.clocks == {'white': 172, 'black': 162}
    m.clocks['white'] -= 30                        # white thinks, then takes back black's move
    m.undo()
    assert m.clocks == {'white': 172, 'black': 180}   # back to the start of black's turn
    m.undo()
    assert m.clocks == {'white': 180, 'black': 180}
    m.bot.shutdown()
    import pygame
    pygame.quit()


def test_match_cli_eval_overrides():
    from match_manager import _parse_kwargs
    assert _parse_kwargs(['eval.passed_pawn_scale=1.5', 'time_limit=0.5', 'use_book=false']) == {
        'eval_params': {'passed_pawn_scale': 1.5}, 'time_limit': 0.5, 'use_book': False}
