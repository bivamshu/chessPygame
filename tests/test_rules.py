"""Rules-engine tests: perft node counts and move-set comparison against python-chess.

Run from the repo root:  python -m pytest tests
"""
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from board import Board  # noqa: E402
from piece import King, Rook, Pawn, Queen  # noqa: E402
from move import Move  # noqa: E402
from square import Square  # noqa: E402

chess = pytest.importorskip('chess')

START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
KIWIPETE = 'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1'
POS3 = '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1'
POS4 = 'r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1'
POS5 = 'rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8'


def perft(board, depth):
    if depth == 0:
        return 1
    total = 0
    for piece, move in board.get_all_valid_moves(board.next_player):
        board.make_move(piece, move)
        board.next_turn()
        total += perft(board, depth - 1)
        board.prev_turn()
        board.unmake_move()
    return total


def ref_perft(cboard, depth):
    """python-chess perft (reference implementation)."""
    if depth == 0:
        return 1
    total = 0
    for m in list(cboard.legal_moves):
        cboard.push(m)
        total += ref_perft(cboard, depth - 1)
        cboard.pop()
    return total


def to_uci(move):
    return move.uci()


def board_from(fen):
    b = Board()
    b.load_fen(fen)
    return b


@pytest.mark.parametrize('fen,depth,expected', [
    (START, 1, 20), (START, 2, 400), (START, 3, 8902),
    (KIWIPETE, 1, 48), (KIWIPETE, 2, 2039),
    (POS3, 1, 14), (POS3, 2, 191), (POS3, 3, 2812),
    (POS4, 1, 6), (POS4, 2, 264), (POS4, 3, 9467),
    (POS5, 1, 44), (POS5, 2, 1486),
])
def test_perft_known_counts(fen, depth, expected):
    assert perft(board_from(fen), depth) == expected


@pytest.mark.parametrize('fen,depth', [(POS4, 2), (POS5, 2), (KIWIPETE, 3)])
def test_perft_matches_python_chess(fen, depth):
    assert perft(board_from(fen), depth) == ref_perft(chess.Board(fen), depth)


def test_random_games_match_python_chess():
    """Play random games; at every ply our legal move set must equal python-chess's."""
    rng = random.Random(1234)
    for _ in range(15):
        b, cb = Board(), chess.Board()
        for _ in range(120):
            ours = sorted(to_uci(m) for _, m in b.get_all_valid_moves(b.next_player))
            ref = sorted(m.uci() for m in cb.legal_moves)
            assert ours == ref, cb.fen()
            assert b.fen().split()[:3] == cb.fen().split()[:3]
            if not ours:
                break
            piece, move = rng.choice(b.get_all_valid_moves(b.next_player))
            uci = to_uci(move)
            b.make_move(piece, move)
            b.next_turn()
            cb.push(chess.Move.from_uci(uci))
            assert b.piece_hash == _fresh_hash(b)


def _fresh_hash(board):
    h = board.piece_hash
    board._rehash()
    fresh = board.piece_hash
    board.piece_hash = h
    return fresh


def test_unmake_restores_everything():
    b = board_from(KIWIPETE)
    before = b.fen()
    for piece, move in b.get_all_valid_moves('white'):
        key = b.position_key()
        b.make_move(piece, move)
        assert b.piece_hash == _fresh_hash(b)
        b.unmake_move()
        assert b.fen() == before
        assert b.position_key() == key


def test_castling_moves_rook_via_gui_move():
    b = board_from('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1')
    king = b.squares[7][4].piece
    b.calc_moves(king, 7, 4)
    move = Move(Square(7, 4), Square(7, 6))
    assert b.valid_move(king, move)
    b.move(king, move)
    assert isinstance(b.squares[7][5].piece, Rook)
    assert b.squares[7][7].piece is None


def test_no_castling_through_or_out_of_check():
    # black rook on f8 attacks f1: white may not castle king-side, queen-side ok
    b = board_from('5r1k/8/8/8/8/8/8/R3K2R w KQ - 0 1')
    king = b.squares[7][4].piece
    b.calc_moves(king, 7, 4)
    targets = {(m.final.row, m.final.col) for m in king.moves}
    assert (7, 6) not in targets
    assert (7, 2) in targets
    # in check: no castling at all
    b = board_from('4r2k/8/8/8/8/8/8/R3K2R w KQ - 0 1')
    king = b.squares[7][4].piece
    b.calc_moves(king, 7, 4)
    targets = {(m.final.row, m.final.col) for m in king.moves}
    assert (7, 6) not in targets and (7, 2) not in targets


def test_promotion_unmake_restores_original_pawn():
    b = board_from('8/P6k/8/8/8/8/8/K7 w - - 0 1')
    pawn = b.squares[1][0].piece
    b.make_move(pawn, Move(Square(1, 0), Square(0, 0)))
    assert isinstance(b.squares[0][0].piece, Queen)
    b.unmake_move()
    assert b.squares[1][0].piece is pawn


def test_load_fen_pawn_double_push_only_from_start_rank():
    b = board_from('4k3/8/8/8/8/4P3/8/4K3 w - - 0 1')
    pawn = b.squares[5][4].piece
    b.calc_moves(pawn, 5, 4)
    assert len(pawn.moves) == 1


def test_fen_roundtrip_and_counters():
    b = Board()
    assert b.fen() == START  # must not crash before the first move
    for fen in (KIWIPETE, POS3, POS4, POS5,
                'rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3'):
        assert board_from(fen).fen() == fen


def test_game_result():
    mate = board_from('R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1')
    assert mate.game_result('black') == ('checkmate', 'white')
    stale = board_from('7k/5Q2/6K1/8/8/8/8/8 b - - 0 1')
    assert stale.game_result('black') == ('stalemate', None)
    assert Board().game_result('white') is None


def test_underpromotion_generated_and_applied():
    from piece import Knight
    b = board_from('8/P6k/8/8/8/8/8/K7 w - - 0 1')
    pawn = b.squares[1][0].piece
    b.calc_moves(pawn, 1, 0)
    assert sorted(m.promotion for m in pawn.moves) == ['bishop', 'knight', 'queen', 'rook']
    b.make_move(pawn, Move(Square(1, 0), Square(0, 0), 'knight'))
    assert isinstance(b.squares[0][0].piece, Knight)
    b.unmake_move()
    assert b.squares[1][0].piece is pawn


def test_insufficient_material():
    assert board_from('8/8/8/4k3/8/8/8/4K3 w - - 0 1').game_result('white') == ('insufficient material', None)
    assert board_from('8/8/8/4k3/8/8/8/3NK3 w - - 0 1').game_result('white') == ('insufficient material', None)
    # bishops on the same colour squares (c1 and f8 are both dark)
    assert board_from('5b2/8/8/4k3/8/8/8/2B1K3 w - - 0 1').game_result('white') == ('insufficient material', None)
    # bishops on opposite colours: mate is possible
    assert board_from('4kb2/8/8/8/8/8/8/3BK3 w - - 0 1').game_result('white') is None
    assert board_from('8/8/8/4k3/8/8/4P3/4K3 w - - 0 1').game_result('white') is None


def test_fifty_move_rule():
    assert board_from('8/8/8/4k3/8/8/8/R3K3 w - - 100 80').game_result('white') == ('fifty-move rule', None)
    assert board_from('8/8/8/4k3/8/8/8/R3K3 w - - 99 80').game_result('white') is None


def test_threefold_repetition():
    b = Board()
    shuffle = [((7, 6), (5, 5)), ((0, 6), (2, 5)), ((5, 5), (7, 6)), ((2, 5), (0, 6))]
    for i in range(2):
        for (fr, fc), (tr, tc) in shuffle:
            assert b.game_result(b.next_player) is None
            b.make_move(b.squares[fr][fc].piece, Move(Square(fr, fc), Square(tr, tc)))
            b.next_turn()
    assert b.repetition_count() == 3
    assert b.game_result(b.next_player) == ('threefold repetition', None)


def test_position_key_matches_for_transpositions():
    a, b = Board(), Board()
    for board, seq in ((a, [((7, 6), (5, 5)), ((0, 6), (2, 5)), ((7, 1), (5, 2))]),
                       (b, [((7, 1), (5, 2)), ((0, 6), (2, 5)), ((7, 6), (5, 5))])):
        for (fr, fc), (tr, tc) in seq:
            board.make_move(board.squares[fr][fc].piece, Move(Square(fr, fc), Square(tr, tc)))
            board.next_turn()
    assert a.position_key() == b.position_key()
    assert a.position_key() != Board().position_key()


def test_san_matches_python_chess():
    from notation import san
    rng = random.Random(99)
    for _ in range(8):
        b, cb = Board(), chess.Board()
        for _ in range(100):
            moves = b.get_all_valid_moves(b.next_player)
            if not moves:
                break
            piece, move = rng.choice(moves)
            ours = san(b, piece, move)
            ref = cb.san(chess.Move.from_uci(move.uci()))
            assert ours == ref, (cb.fen(), ours, ref)
            b.make_move(piece, move)
            b.next_turn()
            cb.push_uci(move.uci())
