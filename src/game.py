import math
import os

import pygame

from textures import load_texture, load_scaled

from const import *
from board import Board
from dragger import Dragger
from config import Config
from square import Square
from piece import Pawn, Knight, Bishop, Rook, Queen, King

START_COUNTS = {Pawn: 8, Knight: 2, Bishop: 2, Rook: 2, Queen: 1}
PIECE_ORDER = [Queen, Rook, Bishop, Knight, Pawn]
PIECE_VALUE = {Pawn: 1, Knight: 3, Bishop: 3, Rook: 5, Queen: 9}

MARK_COLOR = (235, 97, 80, 200)        # right-click square highlight
ARROW_COLOR = (255, 170, 0, 190)       # right-drag arrows
MOVE_DOT = (0, 0, 0, 36)               # legal-move dots / capture rings
SELECT_TINT = (255, 255, 40, 105)      # selected piece square
HOVER_EDGE = (255, 255, 255)


def piece_image_path(color, name):
    return os.path.join(ASSETS_DIR, 'images', 'imgs-128px', f'{color}_{name}.png')


class Game:
    """Board rendering and board-level interaction state.

    The board is drawn at `origin` with squares of `sq` pixels, so the same
    renderer serves the main game, the match GUI and the replay viewer.
    Knows about orientation (`flipped`), selection, hover, drag, right-click
    marks and arrows; the main loop owns the game flow.
    """

    def __init__(self, origin=(0, 0), sq=SQSIZE):
        self.origin = origin
        self.sq = sq
        self.hovered_sqr = None     # (row, col) under the mouse
        self.selected = None        # (row, col) of the selected piece (click-to-move)
        self.flipped = False        # True = black at the bottom
        self.marks = set()          # {(row, col)} right-click highlights
        self.arrows = set()         # {((r1, c1), (r2, c2))} right-drag arrows
        self.hidden = None          # (row, col) not drawn (piece being animated)
        self.board = Board()
        self.dragger = Dragger()
        self.config = Config()
        self.font = pygame.font.SysFont('Arial', max(12, sq // 6), bold=True)

    # ------------------------------------------------------------------
    # coordinates
    # ------------------------------------------------------------------

    @property
    def size(self):
        return self.sq * 8

    def to_screen(self, row, col):
        """Top-left pixel of board square (row, col)."""
        if self.flipped:
            row, col = 7 - row, 7 - col
        return self.origin[0] + col * self.sq, self.origin[1] + row * self.sq

    def square_center(self, row, col):
        x, y = self.to_screen(row, col)
        return x + self.sq // 2, y + self.sq // 2

    def from_screen(self, x, y):
        """Board square (row, col) under pixel (x, y), or None if off the board."""
        x -= self.origin[0]
        y -= self.origin[1]
        if not (0 <= x < self.size and 0 <= y < self.size):
            return None
        row, col = y // self.sq, x // self.sq
        if self.flipped:
            row, col = 7 - row, 7 - col
        return row, col

    def rect(self, row, col):
        x, y = self.to_screen(row, col)
        return pygame.Rect(x, y, self.sq, self.sq)

    def _fill(self, surface, row, col, color, width=0):
        pygame.draw.rect(surface, color, self.rect(row, col), width)

    def _tint(self, surface, row, col, rgba):
        s = pygame.Surface((self.sq, self.sq), pygame.SRCALPHA)
        s.fill(rgba)
        surface.blit(s, self.to_screen(row, col))

    # ------------------------------------------------------------------
    # board layers
    # ------------------------------------------------------------------

    def show_bg(self, surface):
        theme = self.config.theme
        for row in range(ROWS):
            for col in range(COLS):
                color = theme.bg.light if (row + col) % 2 == 0 else theme.bg.dark
                self._fill(surface, row, col, color)

        # coordinates inside the edge squares, in the contrasting square colour
        for i in range(8):
            # rank numbers in the left column
            row = i if not self.flipped else 7 - i
            col = 0 if not self.flipped else 7
            color = theme.bg.dark if (row + col) % 2 == 0 else theme.bg.light
            lbl = self.font.render(str(8 - row), True, color)
            x, y = self.to_screen(row, col)
            surface.blit(lbl, (x + 4, y + 2))
            # file letters in the bottom row
            col = i if not self.flipped else 7 - i
            row = 7 if not self.flipped else 0
            color = theme.bg.dark if (row + col) % 2 == 0 else theme.bg.light
            lbl = self.font.render(Square.get_alphacol(col), True, color)
            x, y = self.to_screen(row, col)
            surface.blit(lbl, lbl.get_rect(bottomright=(x + self.sq - 4, y + self.sq - 1)))

    def show_last_move(self, surface, move=None):
        move = move or self.board.last_move
        if move:
            for pos in (move.initial, move.final):
                self._tint(surface, pos.row, pos.col, (255, 255, 51, 115))

    def show_marks(self, surface):
        for r, c in self.marks:
            self._tint(surface, r, c, MARK_COLOR)

    def show_check(self, surface, board=None):
        board = board or self.board
        color = board.next_player
        if board.in_check(color):
            kr, kc = board.find_king(color)
            cx, cy = self.square_center(kr, kc)
            glow = pygame.Surface((self.sq, self.sq), pygame.SRCALPHA)
            for i in range(10, 0, -1):
                pygame.draw.circle(glow, (230, 30, 30, 28), (self.sq // 2, self.sq // 2),
                                   int(self.sq * 0.5 * i / 10))
            surface.blit(glow, (cx - self.sq // 2, cy - self.sq // 2))

    def active_piece(self):
        """Piece being dragged or selected, or None."""
        if self.dragger.dragging:
            return self.dragger.piece
        if self.selected:
            return self.board.squares[self.selected[0]][self.selected[1]].piece
        return None

    def show_moves(self, surface):
        """Selected square tint, then a dot on every legal target (a ring on captures)."""
        piece = self.active_piece()
        if piece is None:
            return
        origin = self.selected or (self.dragger.initial_row, self.dragger.initial_col)
        self._tint(surface, origin[0], origin[1], SELECT_TINT)
        layer = pygame.Surface((self.sq, self.sq), pygame.SRCALPHA)
        seen = set()
        for move in piece.moves:
            r, c = move.final.row, move.final.col
            if (r, c) in seen:          # 4 promotion moves share one square
                continue
            seen.add((r, c))
            layer.fill((0, 0, 0, 0))
            if self.board.squares[r][c].piece is not None or move.final.piece is not None:
                pygame.draw.circle(layer, MOVE_DOT, (self.sq // 2, self.sq // 2),
                                   self.sq // 2 - 2, max(4, self.sq // 12))
            else:
                pygame.draw.circle(layer, MOVE_DOT, (self.sq // 2, self.sq // 2), self.sq // 6)
            surface.blit(layer, self.to_screen(r, c))

    def show_hover(self, surface):
        """White frame on the square under the cursor while dragging."""
        if self.hovered_sqr and self.dragger.dragging:
            self._fill(surface, self.hovered_sqr[0], self.hovered_sqr[1], HOVER_EDGE,
                       max(3, self.sq // 25))

    def piece_image(self, piece, size=None):
        return load_scaled(piece_image_path(piece.color, piece.name), size or int(self.sq * 0.92))

    def show_pieces(self, surface, board=None):
        board = board or self.board
        for row in range(ROWS):
            for col in range(COLS):
                piece = board.squares[row][col].piece
                if piece is None or piece is self.dragger.piece or (row, col) == self.hidden:
                    continue
                img = self.piece_image(piece)
                piece.texture_rect = img.get_rect(center=self.square_center(row, col))
                surface.blit(img, piece.texture_rect)

    def show_dragged(self, surface):
        if self.dragger.dragging and self.dragger.piece:
            img = self.piece_image(self.dragger.piece)
            surface.blit(img, img.get_rect(center=(self.dragger.mouseX, self.dragger.mouseY)))

    def show_arrows(self, surface):
        if not self.arrows:
            return
        layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        for frm, to in self.arrows:
            x1, y1 = self.square_center(*frm)
            x2, y2 = self.square_center(*to)
            ang = math.atan2(y2 - y1, x2 - x1)
            head = self.sq * 0.42
            width = max(6, self.sq // 6)
            # shaft stops where the head starts
            sx2, sy2 = x2 - math.cos(ang) * head, y2 - math.sin(ang) * head
            sx1, sy1 = x1 + math.cos(ang) * self.sq * 0.25, y1 + math.sin(ang) * self.sq * 0.25
            nx, ny = -math.sin(ang) * width / 2, math.cos(ang) * width / 2
            pygame.draw.polygon(layer, ARROW_COLOR, [(sx1 + nx, sy1 + ny), (sx2 + nx, sy2 + ny),
                                                     (sx2 - nx, sy2 - ny), (sx1 - nx, sy1 - ny)])
            hw = head * 0.75
            hx, hy = -math.sin(ang) * hw, math.cos(ang) * hw
            pygame.draw.polygon(layer, ARROW_COLOR, [(x2, y2), (sx2 + hx, sy2 + hy), (sx2 - hx, sy2 - hy)])
        surface.blit(layer, (0, 0))

    def show_promotion_picker(self, surface, color, row, col):
        """Column of the 4 promotion choices starting at the target square.
        Returns a list of (rect, piece_name)."""
        names = ['queen', 'knight', 'rook', 'bishop']
        x, y = self.to_screen(row, col)
        step = self.sq if y == self.origin[1] else -self.sq
        shade = pygame.Surface((self.size, self.size), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 110))
        surface.blit(shade, self.origin)
        rects = []
        for i, name in enumerate(names):
            rect = pygame.Rect(x, y + i * step, self.sq, self.sq)
            pygame.draw.rect(surface, (250, 250, 250), rect)
            img = load_scaled(piece_image_path(color, name), int(self.sq * 0.85))
            surface.blit(img, img.get_rect(center=rect.center))
            rects.append((rect, name))
        # thin frame around the whole column
        top = min(r.top for r, _ in rects)
        pygame.draw.rect(surface, (90, 90, 90), (x, top, self.sq, self.sq * 4), 1)
        return rects

    def draw_board(self, surface, board=None, last_move=None, show_moves=True):
        """All layers in order (used by the GUIs)."""
        if board is not None:
            saved, self.board = self.board, board
        self.show_bg(surface)
        self.show_last_move(surface, last_move)
        self.show_marks(surface)
        self.show_check(surface)
        if show_moves:
            self.show_moves(surface)
        self.show_hover(surface)
        self.show_pieces(surface)
        self.show_arrows(surface)
        if board is not None:
            self.board = saved

    # ------------------------------------------------------------------
    # captured material
    # ------------------------------------------------------------------

    def captured_pieces(self, board=None):
        """({color: [captured piece classes of that color]}, white material lead)."""
        board = board or self.board
        counts = {'white': {}, 'black': {}}
        for row in board.squares:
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

    def draw_captured(self, surface, x, y, color, classes, size=22, step=None):
        """Small overlapping icons of captured pieces of `color`, grouped by type.
        Returns the x coordinate after the last icon."""
        step = step or int(size * 0.55)
        prev = None
        for cls in classes:
            if prev is not None and cls is not prev:
                x += size // 2           # gap between piece types
            img = load_scaled(piece_image_path(color, cls.__name__.lower()), size)
            surface.blit(img, (x, y))
            x += step
            prev = cls
        return x + (size - step if classes else 0)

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
        flipped, origin, sq, idx = self.flipped, self.origin, self.sq, self.config.idx
        self.__init__(origin, sq)
        self.flipped = flipped
        self.config.idx = idx
        self.config.theme = self.config.themes[idx]
