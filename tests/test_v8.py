"""Tests for engine v8 (search features, SEE, capture generation, incremental
evaluation) and the engine tools (bench, tactics suite, SPRT early stop)."""
import os
import random
import sys
import time

import chess
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

from board import Board  # noqa: E402
from v8 import IntelligentBot, FEATURES  # noqa: E402


def board_from(fen):
    b = Board()
    b.load_fen(fen)
    return b


TACTICS = [
    ('6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1', 'a1a8'),                       # back-rank mate
    ('7k/8/5K2/8/8/8/8/6Q1 w - - 0 1', 'g1g7'),                          # mate, not stalemate
    ('r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4', 'h5f7'),  # scholar's mate
    ('rnb1kbnr/pppp1ppp/8/4p3/4q3/3P4/PPP1PPPP/RNBQKBNR w KQkq - 0 1', 'd3e4'),       # free queen
    ('6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1', 'd1d8'),                   # back rank again
]


@pytest.mark.parametrize('fen,best', TACTICS)
def test_v8_tactics(fen, best):
    b = board_from(fen)
    before = b.fen()
    piece, move = IntelligentBot(b, depth=4, use_book=False).select_move(b.next_player)
    assert move.uci() == best
    assert b.fen() == before  # search must leave the board untouched


@pytest.mark.parametrize('off', sorted(FEATURES))
def test_v8_each_feature_can_be_switched_off(off):
    fen, best = TACTICS[2]
    b = board_from(fen)
    bot = IntelligentBot(b, depth=3, use_book=False, features={off: False})
    piece, move = bot.select_move('white')
    assert move.uci() == best
    assert b.fen() == board_from(fen).fen()


def test_v8_unknown_feature_or_param_rejected():
    with pytest.raises(ValueError):
        IntelligentBot(Board(), features={'nope': False})
    with pytest.raises(ValueError):
        IntelligentBot(Board(), eval_params={'nope': 1})
    bot = IntelligentBot(Board(), eval_params={'passer_free_path': 20, 'bishop_pair': 40})
    assert bot.eval_params['passer_free_path'] == 20 and bot.eval_params['bishop_pair'] == 40


def test_v8_time_limit_respected():
    b = board_from('r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4')
    bot = IntelligentBot(b, depth=30, time_limit=0.5, use_book=False)
    t = time.time()
    piece, move = bot.select_move('white')
    assert move is not None and time.time() - t < 1.5


@pytest.mark.parametrize('fen', [
    'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4',
    '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1',
    'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1',
    '6k1/1P3ppp/8/8/8/8/5PPP/6K1 w - - 0 1',
])
def test_v8_eval_symmetric(fen):
    mirrored = chess.Board(fen).mirror().fen()
    a = IntelligentBot(board_from(fen)).evaluate('white')
    b = IntelligentBot(board_from(mirrored)).evaluate('black')
    assert a == b


def test_v8_incremental_sums_and_capture_generation():
    """Over random games: the incremental material/PST sums equal a full
    recount, and _captures() equals the captures of the full move generator
    (minus underpromotion captures, which v8's quiescence leaves out)."""
    rng = random.Random(3)
    for _ in range(15):
        b = Board()
        bot = IntelligentBot(b, use_book=False)
        bot._init_material()
        for _ in range(100):
            color = b.next_player
            moves = b.get_all_valid_moves(color)
            if not moves:
                break
            if not b.in_check(color):
                ref = {m.uci() for p, m in moves
                       if (m.final.piece is not None or m.promotion is not None
                           or (type(p).__name__ == 'Pawn' and m.initial.col != m.final.col))
                       and m.promotion in (None, 'queen')}
                got = {m.uci() for p, m in bot._captures(color)}
                assert got == ref, b.fen()
            p, m = rng.choice(moves)
            bot._make(p, m)
            check = IntelligentBot(b)
            check._init_material()
            assert bot._inc == check._inc, b.fen()


@pytest.mark.parametrize('fen,move,value', [
    ('1k1r4/1pp4p/p7/4p3/8/P5P1/1PP4P/2K1R3 w - - 0 1', 'e1e5', 100),
    ('1k1r3q/1ppn3p/p4b2/4p3/8/P2N2P1/1PP1R1BP/2K1Q3 w - - 0 1', 'd3e5', -220),
    ('4k3/8/2p5/3p4/4P3/8/8/4K3 w - - 0 1', 'e4d5', 0),
    ('3rk3/8/8/3q4/8/8/3R4/3RK3 w - - 0 1', 'd2d5', 900),
    ('4k3/8/2p5/3n4/8/8/8/3QK3 w - - 0 1', 'd1d5', -580),
])
def test_v8_see(fen, move, value):
    bot = IntelligentBot(board_from(fen))
    fc, fr, tc, tr = ord(move[0]) - 97, 8 - int(move[1]), ord(move[2]) - 97, 8 - int(move[3])
    assert bot.see(fr, fc, tr, tc) == value


def test_bench_and_tactics_suite_tools():
    import bench
    import epd_test
    nodes, seconds, nps = bench.run('v8', depth=2, quiet=True)
    assert nodes > 0 and nps > 0
    items = epd_test.load_suite(os.path.join(ROOT, 'openings', 'tactics.epd'))
    assert len(items) >= 100
    solved, total = epd_test.run('v8', 0.2, limit=4, workers=2, verbose=False)
    assert total == 4 and 0 <= solved <= 4


def test_sprt_early_stop():
    """A series stops as soon as the SPRT decides (v8 vs a random mover)."""
    from match_manager import MatchManager, resolve_bot
    mm = MatchManager(resolve_bot('v8'), resolve_bot('random'), depth=1, name_a='v8',
                      name_b='random', max_moves=120, seed=1)
    mm.sprt_bounds = (0.0, 200.0)
    mm.run_series(games=60, workers=1, sprt_stop=True)
    assert mm.stopped_early == 'H1 accepted'
    assert len(mm.results) < 60


def test_match_cli_feature_overrides():
    from match_manager import _parse_kwargs
    assert _parse_kwargs(['feat.rfp=false', 'eval.bishop_pair=40']) == {
        'features': {'rfp': False}, 'eval_params': {'bishop_pair': 40}}
