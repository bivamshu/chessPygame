from const import *
from square import Square
from piece import *
from move import Move


KNIGHT_OFFSETS = [(-2, 1), (-1, 2), (1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1)]
KING_OFFSETS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
DIAGONALS = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
ORTHOGONALS = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def opponent(color):
    return 'black' if color == 'white' else 'white'


class Board:
    """Board state and chess rules.

    Single source of truth for whose turn it is (`next_player`), en passant
    target (`ep_square`), halfmove clock and fullmove number. `make_move` /
    `unmake_move` are the only functions that change piece placement; they do
    NOT flip `next_player` - callers do that with `next_turn()` / `prev_turn()`.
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
            self.squares[initial.row][final.col].piece = None

        # castling: also move the rook
        rook_info = None
        if isinstance(piece, King) and abs(initial.col - final.col) == 2:
            row = initial.row
            if final.col == 6:
                rook_from, rook_to = 7, 5
            else:
                rook_from, rook_to = 0, 3
            rook = self.squares[row][rook_from].piece
            self.squares[row][rook_from].piece = None
            self.squares[row][rook_to].piece = rook
            rook_info = (rook, row, rook_from, rook_to, rook.moved)
            rook.moved = True

        # move the piece
        self.squares[initial.row][initial.col].piece = None
        self.squares[final.row][final.col].piece = piece

        # promotion (always queen for now)
        promoted = None
        if isinstance(piece, Pawn) and final.row in (0, 7):
            promoted = Queen(piece.color)
            promoted.moved = True
            self.squares[final.row][final.col].piece = promoted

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
        self.squares[final.row][final.col].piece = None
        self.squares[initial.row][initial.col].piece = piece
        piece.moved = h['piece_moved']

        # restore captured piece (also handles en passant)
        if h['captured'] is not None:
            r, c = h['captured_pos']
            self.squares[r][c].piece = h['captured']

        # undo castling rook move
        if h['rook_info']:
            rook, row, rook_from, rook_to, rook_moved = h['rook_info']
            self.squares[row][rook_to].piece = None
            self.squares[row][rook_from].piece = rook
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
        for row in range(ROWS):
            for col in range(COLS):
                p = self.squares[row][col].piece
                if isinstance(p, King) and p.color == color:
                    return row, col
        return None

    def square_attacked(self, row, col, by_color):
        """True if any piece of `by_color` attacks square (row, col).

        Looks outward from the square instead of generating every enemy move,
        and has no side effects on the pieces' cached move lists.
        """
        sq = self.squares

        # pawns: a white pawn on (r, c) attacks (r-1, c±1)
        pr = row + 1 if by_color == 'white' else row - 1
        if 0 <= pr < 8:
            for dc in (-1, 1):
                c = col + dc
                if 0 <= c < 8:
                    p = sq[pr][c].piece
                    if isinstance(p, Pawn) and p.color == by_color:
                        return True

        for dr, dc in KNIGHT_OFFSETS:
            r, c = row + dr, col + dc
            if 0 <= r < 8 and 0 <= c < 8:
                p = sq[r][c].piece
                if isinstance(p, Knight) and p.color == by_color:
                    return True

        for dr, dc in KING_OFFSETS:
            r, c = row + dr, col + dc
            if 0 <= r < 8 and 0 <= c < 8:
                p = sq[r][c].piece
                if isinstance(p, King) and p.color == by_color:
                    return True

        for directions, sliders in ((DIAGONALS, (Bishop, Queen)), (ORTHOGONALS, (Rook, Queen))):
            for dr, dc in directions:
                r, c = row + dr, col + dc
                while 0 <= r < 8 and 0 <= c < 8:
                    p = sq[r][c].piece
                    if p is not None:
                        if p.color == by_color and isinstance(p, sliders):
                            return True
                        break
                    r += dr
                    c += dc
        return False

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

    def game_result(self, color):
        """Result for the side `color` that is about to move.

        Returns None if the game goes on, else (reason, winner) where reason is
        'checkmate' or 'stalemate' and winner is a color or None (draw).
        """
        if self.get_all_valid_moves(color):
            return None
        if self.in_check(color):
            return 'checkmate', opponent(color)
        return 'stalemate', None

    # ------------------------------------------------------------------
    # move generation
    # ------------------------------------------------------------------

    def get_all_valid_moves(self, color):
        all_moves = []
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.squares[row][col].piece
                if piece is not None and piece.color == color:
                    self.calc_moves(piece, row, col)
                    for move in piece.moves:
                        all_moves.append((piece, move))
        return all_moves

    def calc_moves(self, piece, row, col, check_legal=True):
        """Fill `piece.moves` with its moves from (row, col).

        With check_legal=True (default) only legal moves are kept; with False
        the moves are pseudo-legal (own king may be left in check).
        """

        def add(move):
            if not check_legal or not self.causes_check(piece, move):
                piece.add_move(move)

        def pawn_moves():
            start_row = 6 if piece.color == 'white' else 1
            steps = 2 if row == start_row else 1
            r = row
            for _ in range(steps):
                r += piece.dir
                if Square.in_range(r) and self.squares[r][col].isempty():
                    add(Move(Square(row, col), Square(r, col)))
                else:
                    break
            r = row + piece.dir
            for dc in (-1, 1):
                c = col + dc
                if Square.in_range(r, c):
                    if self.squares[r][c].has_enemy_piece(piece.color):
                        add(Move(Square(row, col), Square(r, c, self.squares[r][c].piece)))
                    elif self.ep_square == (r, c):
                        target = self.squares[row][c].piece
                        if isinstance(target, Pawn) and target.color != piece.color:
                            add(Move(Square(row, col), Square(r, c, target)))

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

    def prev_turn(self):
        self.next_player = opponent(self.next_player)

    @property
    def current_turn(self):
        return self.next_player

    def reset_board(self):
        for row in self.squares:
            for square in row:
                square.piece = None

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
