"""Chess notation helpers: SAN (standard algebraic notation), UCI and PGN.

All functions work with this project's Board / Piece / Move classes.
"""
import datetime

from piece import Pawn, Knight, Bishop, Rook, Queen, King
from move import Move
from square import Square

PIECE_LETTER = {Knight: 'N', Bishop: 'B', Rook: 'R', Queen: 'Q', King: 'K'}
PROMO_LETTER = {'queen': 'Q', 'rook': 'R', 'bishop': 'B', 'knight': 'N'}


def square_name(row, col):
    return f"{chr(col + 97)}{8 - row}"


def san(board, piece, move):
    """SAN for `move` in the current position (call BEFORE making the move).

    `board.next_player` must be the side that plays the move.
    """
    initial, final = move.initial, move.final

    if isinstance(piece, King) and abs(initial.col - final.col) == 2:
        text = 'O-O' if final.col == 6 else 'O-O-O'
    else:
        target = board.squares[final.row][final.col].piece
        is_capture = target is not None or (isinstance(piece, Pawn) and initial.col != final.col)
        dest = square_name(final.row, final.col)

        if isinstance(piece, Pawn):
            text = (f"{chr(initial.col + 97)}x{dest}" if is_capture else dest)
            if move.promotion:
                text += '=' + PROMO_LETTER[move.promotion]
        else:
            # disambiguation: other pieces of the same type that can reach `final`
            others = []
            for other, m in board.get_all_valid_moves(piece.color):
                if (other is not piece and type(other) is type(piece)
                        and m.final == final):
                    others.append(m.initial)
            prefix = ''
            if others:
                if all(o.col != initial.col for o in others):
                    prefix = chr(initial.col + 97)
                elif all(o.row != initial.row for o in others):
                    prefix = str(8 - initial.row)
                else:
                    prefix = square_name(initial.row, initial.col)
            text = PIECE_LETTER[type(piece)] + prefix + ('x' if is_capture else '') + dest

    # check / mate suffix
    board.make_move(piece, move)
    board.next_turn()
    defender = board.next_player
    if board.in_check(defender):
        text += '#' if not board.get_all_valid_moves(defender) else '+'
    board.prev_turn()
    board.unmake_move()
    return text


def find_move(board, uci):
    """Return (piece, move) for a UCI string in the current position, or (None, None)."""
    for piece, move in board.get_all_valid_moves(board.next_player):
        if move.uci() == uci:
            return piece, move
    return None, None


def move_from_coords(board, fr, fc, tr, tc, promotion=None):
    """Build the legal (piece, move) for board coordinates, or (None, None)."""
    piece = board.squares[fr][fc].piece
    if piece is None:
        return None, None
    board.calc_moves(piece, fr, fc)
    wanted = Move(Square(fr, fc), Square(tr, tc), promotion)
    for m in piece.moves:
        if m == wanted:
            return piece, m
    return None, None


def pgn(san_moves, headers=None, result='*', start_fen=None, start_fullmove=1,
        black_starts=False):
    """Format a list of SAN strings as a PGN game."""
    tags = {
        'Event': 'chessPygame game',
        'Site': 'local',
        'Date': datetime.date.today().strftime('%Y.%m.%d'),
        'Round': '-',
        'White': '?',
        'Black': '?',
        'Result': result,
    }
    if headers:
        tags.update(headers)
    if start_fen:
        tags['SetUp'] = '1'
        tags['FEN'] = start_fen
    lines = [f'[{k} "{v}"]' for k, v in tags.items()]

    tokens = []
    number = start_fullmove
    white_to_move = not black_starts
    if black_starts and san_moves:
        tokens.append(f'{number}...')
    for s in san_moves:
        if white_to_move:
            tokens.append(f'{number}.')
        tokens.append(s)
        if not white_to_move:
            number += 1
        white_to_move = not white_to_move
    tokens.append(result)

    body, line = [], ''
    for t in tokens:
        if len(line) + len(t) + 1 > 80:
            body.append(line)
            line = t
        else:
            line = f'{line} {t}' if line else t
    body.append(line)
    return '\n'.join(lines) + '\n\n' + '\n'.join(body) + '\n'


def result_string(winner):
    return {'white': '1-0', 'black': '0-1', 'draw': '1/2-1/2'}.get(winner, '*')
