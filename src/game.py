import pygame

from textures import load_texture, load_scaled

from const import *
from board import Board
from dragger import Dragger
from config import Config
from square import Square
from piece import Pawn, Knight, Bishop, Rook, Queen, King

CHECK_COLOR = (220, 60, 60)
SELECT_COLOR = (90, 160, 220)
START_COUNTS = {Pawn: 8, Knight: 2, Bishop: 2, Rook: 2, Queen: 1}
PIECE_ORDER = [Queen, Rook, Bishop, Knight, Pawn]
PIECE_VALUE = {Pawn: 1, Knight: 3, Bishop: 3, Rook: 5, Queen: 9}


class Game:
    """Board rendering. Knows about board orientation (`flipped`), the selected
    square, hover and drag state; the main loop owns the game flow."""

    def __init__(self):
        self.hovered_sqr = None     # (row, col) under the mouse
        self.selected = None        # (row, col) of the selected piece (click-to-move)
        self.flipped = False        # True = black at the bottom
        self.board = Board()
        self.dragger = Dragger()
        self.config = Config()

    # ------------------------------------------------------------------
    # coordinates
    # ------------------------------------------------------------------

    def to_screen(self, row, col):
        """Top-left pixel of board square (row, col)."""
        if self.flipped:
            row, col = 7 - row, 7 - col
        return col * SQSIZE, row * SQSIZE

    def from_screen(self, x, y):
        """Board square (row, col) under pixel (x, y), or None if off the board."""
        if not (0 <= x < BOARD_SIZE and 0 <= y < BOARD_SIZE):
            return None
        row, col = y // SQSIZE, x // SQSIZE
        if self.flipped:
            row, col = 7 - row, 7 - col
        return row, col

    def _fill(self, surface, row, col, color, width=0):
        x, y = self.to_screen(row, col)
        pygame.draw.rect(surface, color, (x, y, SQSIZE, SQSIZE), width)

    # ------------------------------------------------------------------
    # blit methods
    # ------------------------------------------------------------------

    def show_bg(self, surface):
        theme = self.config.theme
        for row in range(ROWS):
            for col in range(COLS):
                color = theme.bg.light if (row + col) % 2 == 0 else theme.bg.dark
                self._fill(surface, row, col, color)

        # coordinates along the left and bottom edges of the screen
        for i in range(8):
            rank_row = i if not self.flipped else 7 - i       # board row shown at screen row i
            color = theme.bg.dark if i % 2 == 0 else theme.bg.light
            lbl = self.config.font.render(str(8 - rank_row), 1, color)
            surface.blit(lbl, (5, 5 + i * SQSIZE))

            file_col = i if not self.flipped else 7 - i
            color = theme.bg.dark if (7 + i) % 2 == 0 else theme.bg.light
            lbl = self.config.font.render(Square.get_alphacol(file_col), 1, color)
            surface.blit(lbl, (i * SQSIZE + SQSIZE - 20, BOARD_SIZE - 20))

    def show_last_move(self, surface):
        theme = self.config.theme
        if self.board.last_move:
            for pos in (self.board.last_move.initial, self.board.last_move.final):
                color = theme.trace.light if (pos.row + pos.col) % 2 == 0 else theme.trace.dark
                self._fill(surface, pos.row, pos.col, color)

    def show_check(self, surface):
        board = self.board
        color = board.next_player
        if board.in_check(color):
            kr, kc = board.find_king(color)
            x, y = self.to_screen(kr, kc)
            pygame.draw.circle(surface, CHECK_COLOR, (x + SQSIZE // 2, y + SQSIZE // 2), SQSIZE // 2 - 4)

    def active_piece(self):
        """Piece being dragged or selected, or None."""
        if self.dragger.dragging:
            return self.dragger.piece
        if self.selected:
            return self.board.squares[self.selected[0]][self.selected[1]].piece
        return None

    def show_moves(self, surface):
        theme = self.config.theme
        piece = self.active_piece()
        if piece is None:
            return
        if self.selected:
            self._fill(surface, self.selected[0], self.selected[1], SELECT_COLOR, 4)
        for move in piece.moves:
            r, c = move.final.row, move.final.col
            color = theme.moves.light if (r + c) % 2 == 0 else theme.moves.dark
            self._fill(surface, r, c, color)

    def show_pieces(self, surface):
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.squares[row][col].piece
                if piece is not None and piece is not self.dragger.piece:
                    piece.set_texture(size=80)
                    img = load_texture(piece.texture)
                    x, y = self.to_screen(row, col)
                    piece.texture_rect = img.get_rect(center=(x + SQSIZE // 2, y + SQSIZE // 2))
                    surface.blit(img, piece.texture_rect)

    def show_hover(self, surface):
        if self.hovered_sqr:
            self._fill(surface, self.hovered_sqr[0], self.hovered_sqr[1], (180, 180, 180), 3)

    def show_promotion_picker(self, surface, color, row, col):
        """Draw the 4 promotion choices in a column starting at the target square.
        Returns a list of (rect, piece_name)."""
        names = ['queen', 'rook', 'bishop', 'knight']
        x, y = self.to_screen(row, col)
        step = SQSIZE if y == 0 else -SQSIZE   # grow downwards from the top edge, else upwards
        overlay = pygame.Surface((BOARD_SIZE, BOARD_SIZE), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 120))
        surface.blit(overlay, (0, 0))
        rects = []
        for i, name in enumerate(names):
            rect = pygame.Rect(x, y + i * step, SQSIZE, SQSIZE)
            pygame.draw.rect(surface, (240, 240, 240), rect)
            pygame.draw.rect(surface, (60, 60, 60), rect, 2)
            img = load_texture(os.path.join(ASSETS_DIR, 'images', 'imgs-80px', f'{color}_{name}.png'))
            surface.blit(img, img.get_rect(center=rect.center))
            rects.append((rect, name))
        return rects

    # ------------------------------------------------------------------
    # captured material
    # ------------------------------------------------------------------

    def captured_pieces(self):
        """{color: [piece classes of that color that were captured]} and material diff."""
        counts = {'white': {}, 'black': {}}
        for row in self.board.squares:
            for sq in row:
                p = sq.piece
                if p is not None and type(p) is not King:
                    counts[p.color][type(p)] = counts[p.color].get(type(p), 0) + 1
        captured = {'white': [], 'black': []}
        material = {'white': 0, 'black': 0}
        for color in ('white', 'black'):
            for cls in PIECE_ORDER:
                missing = START_COUNTS[cls] - counts[color].get(cls, 0)
                captured[color] += [cls] * max(missing, 0)
                material[color] += PIECE_VALUE[cls] * counts[color].get(cls, 0)
        return captured, material['white'] - material['black']

    def draw_captured(self, surface, x, y, color, classes):
        """Small icons of captured pieces of `color`, starting at (x, y)."""
        for i, cls in enumerate(classes):
            name = cls.__name__.lower()
            img = load_scaled(os.path.join(ASSETS_DIR, 'images', 'imgs-80px', f'{color}_{name}.png'), 24)
            surface.blit(img, (x + (i % 12) * 20, y + (i // 12) * 22))

    # ------------------------------------------------------------------
    # other methods
    # ------------------------------------------------------------------

    @property
    def next_player(self):
        # the board is the single source of truth for whose turn it is
        return self.board.next_player

    def next_turn(self):
        self.board.next_turn()

    def set_hover(self, row, col):
        self.hovered_sqr = (row, col)

    def change_theme(self):
        self.config.change_theme()

    def play_sound(self, captured=False):
        if captured:
            self.config.capture_sound.play()
        else:
            self.config.move_sound.play()

    def reset(self):
        flipped = self.flipped
        self.__init__()
        self.flipped = flipped
