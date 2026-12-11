from const import *
from square import Square
from piece import *
from move import Move
import random as _random


KNIGHT_OFFSETS = [(-2, 1), (-1, 2), (1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1)]
KING_OFFSETS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
DIAGONALS = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
ORTHOGONALS = [(-1, 0), (1, 0), (0, -1), (0, 1)]


PROMOTION_PIECES = ('queen', 'rook', 'bishop', 'knight')
PROMOTION_CLASSES = {'queen': Queen, 'rook': Rook, 'bishop': Bishop, 'knight': Knight}

# --- Zobrist hashing -------------------------------------------------------
_PIECE_INDEX = {Pawn: 0, Knight: 1, Bishop: 2, Rook: 3, Queen: 4, King: 5}
_rng = _random.Random(20261212)
ZOBRIST_PIECE = [[[_rng.getrandbits(64) for _ in range(64)] for _ in range(2)] for _ in range(6)]
ZOBRIST_SIDE = _rng.getrandbits(64)
ZOBRIST_CASTLE = {c: _rng.getrandbits(64) for c in 'KQkq'}
ZOBRIST_EP = [_rng.getrandbits(64) for _ in range(8)]


# --- precomputed attack tables (per square) ----------------------------------
def _targets(offsets):
    return [[[(r + dr, c + dc) for dr, dc in offsets if 0 <= r + dr < 8 and 0 <= c + dc < 8]
             for c in range(8)] for r in range(8)]


def _rays(directions):
    table = [[None] * 8 for _ in range(8)]
    for r in range(8):
        for c in range(8):
            rays = []
            for dr, dc in directions:
                ray, rr, cc = [], r + dr, c + dc
                while 0 <= rr < 8 and 0 <= cc < 8:
                    ray.append((rr, cc))
                    rr += dr
                    cc += dc
                if ray:
                    rays.append(ray)
            table[r][c] = rays
    return table


KNIGHT_TARGETS = _targets(KNIGHT_OFFSETS)
KING_TARGETS = _targets(KING_OFFSETS)
DIAG_RAYS = _rays(DIAGONALS)
ORTH_RAYS = _rays(ORTHOGONALS)


def piece_zobrist(piece, row, col):
    return ZOBRIST_PIECE[_PIECE_INDEX[type(piece)]][0 if piece.color == 'white' else 1][row * 8 + col]


def opponent(color):
    return 'black' if color == 'white' else 'white'


class Board:
    """Board state and chess rules.

    Single source of truth for whose turn it is (`next_player`), en passant
    target (`ep_square`), halfmove clock and fullmove number. `make_move` /
    `unmake_move` are the only functions that change piece placement; they do
    NOT flip `next_player` - callers do that with `next_turn()` / `prev_turn()`.

    `piece_hash` is a Zobrist hash of the piece placement, kept up to date
    incrementally. `position_key()` adds side to move, castling rights and the
    en passant file. `key_history` holds the key of every position reached
    (pushed by `next_turn`, popped by `prev_turn`) for repetition detection.
    """

    def __init__(self):
        self.squares = [[0, 0, 0, 0, 0, 0, 0, 0] for col in range(COLS)]
        self.last_move = None
        self.last_piece = None
        self._create()
        self._add_pieces('white')
        self._add_pieces('black')
        self.next_player = 'white'
        self.move_history = []
        self.halfmove_clock = 0
        self.fullmove_number = 1
        # (row, col) of the square a pawn may capture onto en passant, or None
        self.ep_square = None
        self._null_stack = []
        self._rehash()
        self.key_history = [self.position_key()]

    # ------------------------------------------------------------------
    # hashing / repetition
    # ------------------------------------------------------------------

    def _rehash(self):
        """Recompute piece_hash and king_pos from scratch."""
        h = 0
        self.king_pos = {}
        for r in range(ROWS):
            for c in range(COLS):
                p = self.squares[r][c].piece
                if p is not None:
                    h ^= piece_zobrist(p, r, c)
                    if type(p) is King:
                        self.king_pos[p.color] = (r, c)
        self.piece_hash = h

    def _put(self, row, col, piece):
        """Place `piece` (or None) on a square, keeping piece_hash and king_pos in sync."""
        sq = self.squares[row][col]
        if sq.piece is not None:
            self.piece_hash ^= piece_zobrist(sq.piece, row, col)
        sq.piece = piece
        if piece is not None:
            self.piece_hash ^= piece_zobrist(piece, row, col)
            if type(piece) is King:
                self.king_pos[piece.color] = (row, col)

    def ep_capture_possible(self):
        """True if the side to move has a pawn that could capture en passant."""
        if not self.ep_square:
            return False
        r, c = self.ep_square
        pawn_row = r + 1 if self.next_player == 'white' else r - 1
        for dc in (-1, 1):
            if 0 <= c + dc < 8 and 0 <= pawn_row < 8:
                p = self.squares[pawn_row][c + dc].piece
                if isinstance(p, Pawn) and p.color == self.next_player:
                    return True
        return False

    def position_key(self):
        """64-bit Zobrist key of the full position (placement, side, castling, ep)."""
        key = self.piece_hash
        if self.next_player == 'black':
            key ^= ZOBRIST_SIDE
        rights = self.castling_rights()
        if rights != '-':
            for ch in rights:
                key ^= ZOBRIST_CASTLE[ch]
        if self.ep_capture_possible():
            key ^= ZOBRIST_EP[self.ep_square[1]]
        return key

    def repetition_count(self):
        """How many times the current position has occurred (only positions since
        the last capture / pawn move can repeat)."""
        if not self.key_history:
            return 1
        current = self.key_history[-1]
        window = self.key_history[-(self.halfmove_clock + 1):]
        return window.count(current)

    def make_null_move(self):
        """Pass the turn (used by null-move pruning). Call next_turn() after it."""
        self._null_stack.append(self.ep_square)
        self.ep_square = None

    def unmake_null_move(self):
        """Undo make_null_move. Call prev_turn() before it."""
        self.ep_square = self._null_stack.pop()

    # ------------------------------------------------------------------
    # making / unmaking moves
    # ------------------------------------------------------------------

    def move(self, piece, move, testing=False):
        """Play a move on the real board (GUI / legacy API).

        Thin wrapper around `make_move` so that the GUI and the bots use the
        exact same move logic. Returns True if the move captured something.
        `testing` is accepted for backwards compatibility and ignored.
        """
        captured = self.make_move(piece, move)
        piece.clear_moves()
        return captured is not None

    def make_move(self, piece, move):
        """Apply `move` for `piece`, record everything needed to undo it.

        Returns the captured piece (or None).
        """
        initial = move.initial
        final = move.final

        captured = self.squares[final.row][final.col].piece
        captured_pos = (final.row, final.col)

        # en passant capture: pawn moves diagonally onto an empty square
        if isinstance(piece, Pawn) and initial.col != final.col and captured is None:
            captured = self.squares[initial.row][final.col].piece
            captured_pos = (initial.row, final.col)
            self._put(initial.row, final.col, None)

        # castling: also move the rook
        rook_info = None
        if isinstance(piece, King) and abs(initial.col - final.col) == 2:
            row = initial.row
            if final.col == 6:
                rook_from, rook_to = 7, 5
            else:
                rook_from, rook_to = 0, 3
            rook = self.squares[row][rook_from].piece
            self._put(row, rook_from, None)
            self._put(row, rook_to, rook)
            rook_info = (rook, row, rook_from, rook_to, rook.moved)
            rook.moved = True

        # move the piece
        self._put(initial.row, initial.col, None)
        self._put(final.row, final.col, piece)

        # promotion (queen unless the move says otherwise)
        promoted = None
        if isinstance(piece, Pawn) and final.row in (0, 7):
            promoted = PROMOTION_CLASSES[getattr(move, 'promotion', None) or 'queen'](piece.color)
            promoted.moved = True
            self._put(final.row, final.col, promoted)

        self.move_history.append({
            'piece': piece,
            'move': move,
            'captured': captured,
            'captured_pos': captured_pos,
            'piece_moved': piece.moved,
            'promoted': promoted,
            'rook_info': rook_info,
            'ep_square': self.ep_square,
            'halfmove_clock': self.halfmove_clock,
            'fullmove_number': self.fullmove_number,
            'last_move': self.last_move,
            'last_piece': self.last_piece,
        })

        # update state
        piece.moved = True
        if isinstance(piece, Pawn) and abs(initial.row - final.row) == 2:
            self.ep_square = ((initial.row + final.row) // 2, initial.col)
        else:
            self.ep_square = None

        if isinstance(piece, Pawn) or captured is not None:
            self.halfmove_clock = 0
        else:
            self.halfmove_clock += 1

        if piece.color == 'black':
            self.fullmove_number += 1

        self.last_move = move
        self.last_piece = promoted or piece
        return captured

    def unmake_move(self):
        if not self.move_history:
            return

        h = self.move_history.pop()
        piece = h['piece']
        move = h['move']
        initial = move.initial
        final = move.final

        # put the original piece (the pawn, if it promoted) back
        self._put(final.row, final.col, None)
        self._put(initial.row, initial.col, piece)
        piece.moved = h['piece_moved']

        # restore captured piece (also handles en passant)
        if h['captured'] is not None:
            r, c = h['captured_pos']
            self._put(r, c, h['captured'])

        # undo castling rook move
        if h['rook_info']:
            rook, row, rook_from, rook_to, rook_moved = h['rook_info']
            self._put(row, rook_to, None)
            self._put(row, rook_from, rook)
            rook.moved = rook_moved

        self.ep_square = h['ep_square']
        self.halfmove_clock = h['halfmove_clock']
        self.fullmove_number = h['fullmove_number']
        self.last_move = h['last_move']
        self.last_piece = h['last_piece']

    def valid_move(self, piece, move):
        return move in piece.moves

    def castling(self, initial, final):
        return abs(initial.col - final.col) == 2

    # ------------------------------------------------------------------
    # attacks / check
    # ------------------------------------------------------------------

    def find_king(self, color):
        """King square, from the tracked `king_pos` (falls back to a board scan)."""
        pos = self.king_pos.get(color)
        if pos:
            p = self.squares[pos[0]][pos[1]].piece
            if type(p) is King and p.color == color:
                return pos
        for row in range(ROWS):
            for col in range(COLS):
                p = self.squares[row][col].piece
                if type(p) is King and p.color == color:
                    self.king_pos[color] = (row, col)
                    return row, col
        return None

    def square_attacked(self, row, col, by_color):
        """True if any piece of `by_color` attacks square (row, col).

        Looks outward from the square using precomputed tables, and has no side
        effects on the pieces' cached move lists.
        """
        sq = self.squares

        # pawns: a white pawn on (r, c) attacks (r-1, c±1)
        pr = row + 1 if by_color == 'white' else row - 1
        if 0 <= pr < 8:
            if col > 0:
                p = sq[pr][col - 1].piece
                if type(p) is Pawn and p.color == by_color:
                    return True
            if col < 7:
                p = sq[pr][col + 1].piece
                if type(p) is Pawn and p.color == by_color:
                    return True

        for r, c in KNIGHT_TARGETS[row][col]:
            p = sq[r][c].piece
            if type(p) is Knight and p.color == by_color:
                return True

        for r, c in KING_TARGETS[row][col]:
            p = sq[r][c].piece
            if type(p) is King and p.color == by_color:
                return True

        for ray in DIAG_RAYS[row][col]:
            for r, c in ray:
                p = sq[r][c].piece
                if p is not None:
                    if p.color == by_color and (type(p) is Bishop or type(p) is Queen):
                        return True
                    break
        for ray in ORTH_RAYS[row][col]:
            for r, c in ray:
                p = sq[r][c].piece
                if p is not None:
                    if p.color == by_color and (type(p) is Rook or type(p) is Queen):
                        return True
                    break
        return False

    def pinned_squares(self, color):
        """Squares of `color`'s pieces that are pinned to their own king."""
        pinned = set()
        king = self.find_king(color)
        if not king:
            return pinned
        sq = self.squares
        kr, kc = king
        for rays, sliders in ((DIAG_RAYS, (Bishop, Queen)), (ORTH_RAYS, (Rook, Queen))):
            for ray in rays[kr][kc]:
                own = None
                for r, c in ray:
                    p = sq[r][c].piece
                    if p is None:
                        continue
                    if own is None:
                        if p.color != color:
                            break
                        own = (r, c)
                    else:
                        if p.color != color and type(p) in sliders:
                            pinned.add(own)
                        break
        return pinned

    def in_check(self, color):
        king_pos = self.find_king(color)
        if not king_pos:
            return False
        return self.square_attacked(king_pos[0], king_pos[1], opponent(color))

    def causes_check(self, piece, move):
        """True if playing `move` would leave `piece`'s own king in check."""
        self.make_move(piece, move)
        result = self.in_check(piece.color)
        self.unmake_move()
        return result

    # ------------------------------------------------------------------
    # game end
    # ------------------------------------------------------------------

    def is_checkmate(self, color):
        if not self.in_check(color):
            return False
        return len(self.get_all_valid_moves(color)) == 0

    def is_stalemate(self, color):
        if self.in_check(color):
            return False
        return len(self.get_all_valid_moves(color)) == 0

    def insufficient_material(self):
        """True if neither side can possibly mate: K v K, K+minor v K,
        or kings plus bishops that all stand on the same square colour."""
        minors = []
        bishops_square_colors = set()
        for r in range(ROWS):
            for c in range(COLS):
                p = self.squares[r][c].piece
                if p is None or isinstance(p, King):
                    continue
                if isinstance(p, (Pawn, Rook, Queen)):
                    return False
                minors.append(p)
                if isinstance(p, Bishop):
                    bishops_square_colors.add((r + c) % 2)
        if len(minors) <= 1:
            return True
        # only bishops, all on one square colour
        return all(isinstance(p, Bishop) for p in minors) and len(bishops_square_colors) == 1

    def game_result(self, color):
        """Result for the side `color` that is about to move.

        Returns None if the game goes on, else (reason, winner). reason is one of
        'checkmate', 'stalemate', 'insufficient material', 'fifty-move rule',
        'threefold repetition'; winner is a color, or None for a draw.
        """
        if not self.get_all_valid_moves(color):
            if self.in_check(color):
                return 'checkmate', opponent(color)
            return 'stalemate', None
        if self.insufficient_material():
            return 'insufficient material', None
        if self.halfmove_clock >= 100:
            return 'fifty-move rule', None
        if self.repetition_count() >= 3:
            return 'threefold repetition', None
        return None

    # ------------------------------------------------------------------
    # move generation
    # ------------------------------------------------------------------

    def get_all_valid_moves(self, color):
        all_moves = []
        # Fast legality: when the king is not in check, a move by a piece that is
        # not pinned (and is not the king, and not en passant) cannot expose the
        # king, so the make/unmake test can be skipped for it.
        king = self.find_king(color)
        in_check = king is not None and self.square_attacked(king[0], king[1], opponent(color))
        pinned = self.pinned_squares(color) if not in_check else None
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.squares[row][col].piece
                if piece is not None and piece.color == color:
                    safe = (not in_check and type(piece) is not King
                            and (row, col) not in pinned)
                    self.calc_moves(piece, row, col, _known_safe=safe)
                    for move in piece.moves:
                        all_moves.append((piece, move))
        return all_moves

    def calc_moves(self, piece, row, col, check_legal=True, _known_safe=False):
        """Fill `piece.moves` with its moves from (row, col).

        With check_legal=True (default) only legal moves are kept; with False
        the moves are pseudo-legal (own king may be left in check).
        `_known_safe` is set by get_all_valid_moves for pieces whose moves cannot
        expose their king (see there); en passant is always verified.
        """

        def add(move, always_verify=False):
            if (not check_legal or (_known_safe and not always_verify)
                    or not self.causes_check(piece, move)):
                piece.add_move(move)

        def add_pawn(move):
            # a pawn reaching the last rank yields one move per promotion piece
            if move.final.row in (0, 7):
                if check_legal and not _known_safe and self.causes_check(piece, move):
                    return
                for promo in PROMOTION_PIECES:
                    piece.add_move(Move(move.initial, move.final, promo))
            else:
                add(move)

        def pawn_moves():
            start_row = 6 if piece.color == 'white' else 1
            steps = 2 if row == start_row else 1
            r = row
            for _ in range(steps):
                r += piece.dir
                if Square.in_range(r) and self.squares[r][col].isempty():
                    add_pawn(Move(Square(row, col), Square(r, col)))
                else:
                    break
            r = row + piece.dir
            for dc in (-1, 1):
                c = col + dc
                if Square.in_range(r, c):
                    if self.squares[r][c].has_enemy_piece(piece.color):
                        add_pawn(Move(Square(row, col), Square(r, c, self.squares[r][c].piece)))
                    elif self.ep_square == (r, c):
                        target = self.squares[row][c].piece
                        if isinstance(target, Pawn) and target.color != piece.color:
                            add(Move(Square(row, col), Square(r, c, target)), always_verify=True)

        def knight_moves():
            for dr, dc in KNIGHT_OFFSETS:
                r, c = row + dr, col + dc
                if Square.in_range(r, c) and self.squares[r][c].isempty_or_enemy(piece.color):
                    add(Move(Square(row, col), Square(r, c, self.squares[r][c].piece)))

        def straightline_moves(directions):
            for dr, dc in directions:
                r, c = row + dr, col + dc
                while Square.in_range(r, c):
                    dest = self.squares[r][c]
                    if dest.isempty():
                        add(Move(Square(row, col), Square(r, c)))
                    else:
                        if dest.has_enemy_piece(piece.color):
                            add(Move(Square(row, col), Square(r, c, dest.piece)))
                        break
                    r += dr
                    c += dc

        def king_moves():
            for dr, dc in KING_OFFSETS:
                r, c = row + dr, col + dc
                if Square.in_range(r, c) and self.squares[r][c].isempty_or_enemy(piece.color):
                    add(Move(Square(row, col), Square(r, c, self.squares[r][c].piece)))

            # castling: king and rook unmoved and on their home squares, path
            # empty, king not in check and not passing through / landing on an
            # attacked square.
            home_row = 7 if piece.color == 'white' else 0
            if piece.moved or row != home_row or col != 4:
                return
            enemy = opponent(piece.color)
            if check_legal and self.square_attacked(row, col, enemy):
                return
            for rook_col, empty_cols, king_path in ((7, (5, 6), (5, 6)),
                                                    (0, (1, 2, 3), (3, 2))):
                rook = self.squares[row][rook_col].piece
                if not (isinstance(rook, Rook) and rook.color == piece.color and not rook.moved):
                    continue
                if not all(self.squares[row][c].isempty() for c in empty_cols):
                    continue
                if check_legal and any(self.square_attacked(row, c, enemy) for c in king_path):
                    continue
                piece.add_move(Move(Square(row, col), Square(row, king_path[-1])))

        piece.clear_moves()
        if isinstance(piece, Pawn): pawn_moves()
        elif isinstance(piece, Knight): knight_moves()
        elif isinstance(piece, Bishop): straightline_moves(DIAGONALS)
        elif isinstance(piece, Rook): straightline_moves(ORTHOGONALS)
        elif isinstance(piece, Queen): straightline_moves(DIAGONALS + ORTHOGONALS)
        elif isinstance(piece, King): king_moves()

    # ------------------------------------------------------------------
    # setup
    # ------------------------------------------------------------------

    def _create(self):
        for row in range(ROWS):
            for col in range(COLS):
                self.squares[row][col] = Square(row, col)

    def _add_pieces(self, color):
        row_pawn, row_other = (6, 7) if color == 'white' else (1, 0)
        for col in range(COLS):
            self.squares[row_pawn][col] = Square(row_pawn, col, Pawn(color))
        placements = [
            (Rook, 0), (Knight, 1), (Bishop, 2), (Queen, 3), (King, 4),
            (Bishop, 5), (Knight, 6), (Rook, 7)
        ]
        for cls, col in placements:
            self.squares[row_other][col] = Square(row_other, col, cls(color))

    def count_moves(self):
        count = 0
        for row in self.squares:
            for square in row:
                piece = square.piece
                if piece:
                    count += len(getattr(piece, 'moves', []))
        return count

    def next_turn(self):
        self.next_player = opponent(self.next_player)
        self.key_history.append(self.position_key())

    def prev_turn(self):
        self.next_player = opponent(self.next_player)
        if len(self.key_history) > 1:
            self.key_history.pop()

    @property
    def current_turn(self):
        return self.next_player

    def reset_board(self):
        for row in self.squares:
            for square in row:
                square.piece = None
        self.piece_hash = 0
        self.king_pos = {}

    # ------------------------------------------------------------------
    # FEN
    # ------------------------------------------------------------------

    def castling_rights(self):
        rights = ''
        for color, row, k, q in (('white', 7, 'K', 'Q'), ('black', 0, 'k', 'q')):
            king = self.squares[row][4].piece
            if isinstance(king, King) and king.color == color and not king.moved:
                for col, letter in ((7, k), (0, q)):
                    rook = self.squares[row][col].piece
                    if isinstance(rook, Rook) and rook.color == color and not rook.moved:
                        rights += letter
        return rights or '-'

    def fen(self):
        piece_to_fen = {Pawn: 'p', Knight: 'n', Bishop: 'b', Rook: 'r', Queen: 'q', King: 'k'}

        fen_rows = []
        for row in self.squares:
            empty = 0
            fen_row = ''
            for square in row:
                piece = square.piece
                if piece is None:
                    empty += 1
                else:
                    if empty > 0:
                        fen_row += str(empty)
                        empty = 0
                    symbol = piece_to_fen.get(type(piece), '?')
                    fen_row += symbol.upper() if piece.color == 'white' else symbol
            if empty > 0:
                fen_row += str(empty)
            fen_rows.append(fen_row)

        active_color = 'w' if self.next_player == 'white' else 'b'

        en_passant = '-'
        if self.ep_square:
            r, c = self.ep_square
            en_passant = f"{chr(c + ord('a'))}{8 - r}"

        return (f"{'/'.join(fen_rows)} {active_color} {self.castling_rights()} "
                f"{en_passant} {self.halfmove_clock} {self.fullmove_number}")

    def load_fen(self, fen):
        piece_map = {'p': Pawn, 'n': Knight, 'b': Bishop, 'r': Rook, 'q': Queen, 'k': King}

        parts = fen.strip().split()
        board_part = parts[0]
        active_color = parts[1] if len(parts) > 1 else 'w'
        castling_rights = parts[2] if len(parts) > 2 else '-'
        en_passant = parts[3] if len(parts) > 3 else '-'
        self.halfmove_clock = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove_number = int(parts[5]) if len(parts) > 5 else 1

        self.reset_board()
        for row_idx, fen_row in enumerate(board_part.split('/')):
            col_idx = 0
            for char in fen_row:
                if char.isdigit():
                    col_idx += int(char)
                else:
                    color = 'white' if char.isupper() else 'black'
                    piece = piece_map[char.lower()](color)
                    # kings and rooks only get castling rights below
                    if isinstance(piece, (King, Rook)):
                        piece.moved = True
                    self.squares[row_idx][col_idx].piece = piece
                    col_idx += 1

        self.next_player = 'white' if active_color == 'w' else 'black'

        for letter, row, rook_col, color in (('K', 7, 7, 'white'), ('Q', 7, 0, 'white'),
                                             ('k', 0, 7, 'black'), ('q', 0, 0, 'black')):
            if letter not in castling_rights:
                continue
            king = self.squares[row][4].piece
            rook = self.squares[row][rook_col].piece
            if (isinstance(king, King) and king.color == color and
                    isinstance(rook, Rook) and rook.color == color):
                king.moved = False
                rook.moved = False

        self.ep_square = None
        if en_passant != '-':
            self.ep_square = (8 - int(en_passant[1]), ord(en_passant[0]) - ord('a'))

        self.move_history = []
        self.last_move = None
        self.last_piece = None
        self._null_stack = []
        self._rehash()
        self.key_history = [self.position_key()]
