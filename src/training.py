"""Training hub and the base class shared by the training modes.

A mode takes over the main window while `app.state == 'train'`: it draws the
sidebar and decides what happens to the moves the player makes on the board.
"""
import time

import pygame

import puzzles
from engine import Engine
from notation import find_move
from progress import Progress

REPLY_DELAY = 0.45      # pause before an automatic move, seconds
RED = (224, 96, 84)


def square(name):
    """'e2' -> (row, col)"""
    return 8 - int(name[1]), ord(name[0]) - 97


class Mode:
    """Base class: board set-up, automatic moves and drawing helpers."""

    title = ''

    def __init__(self, app):
        self.app = app
        self.playing = False         # the board is live (not a menu)
        self.flash = None            # (square, time) of a rejected move
        self.scroll = 0
        self.rows = 0                # rows in the scrolling list on screen
        self.visible = 0

    # ---- overridden by the modes ----

    def open(self, value=None):
        """Called when the mode is chosen in the hub."""

    def close(self):
        """Called when the program ends."""

    def can_move(self):
        return False

    def play(self, piece, move, animate):
        """A legal move the player made on the board."""

    def update(self):
        """Called every frame."""

    def action(self, name, value=None):
        """A button of this mode was clicked."""

    def key(self, key, text=''):
        if key == pygame.K_ESCAPE:
            self.app.open_mode('hub')

    def draw_panel(self, ui, panel):
        """Draw the sidebar."""

    # ---- board ----

    def setup(self, fen=None, side='white'):
        """Clear the board, or set up a position, seen from `side`."""
        app = self.app
        app.game.dragger.undrag_piece()
        app.game.reset()
        app._new_game_state()
        app.clocks = None
        if fen:
            app.board.load_fen(fen)
        app.game.flipped = side == 'black'
        self.flash = None

    def idle(self):
        """No animation or promotion choice is in progress."""
        return self.app.anim is None and self.app.pending_promotion is None

    def make(self, uci, animate=True):
        piece, move = find_move(self.app.board, uci)
        self.app.game.selected = None
        self.app.apply_move(piece, move, animate)

    def reject(self, move):
        """Mark a move that is not played on the board."""
        self.app.game.selected = None
        self.flash = ((move.final.row, move.final.col), time.time())

    def arrow(self, *ucis):
        self.app.game.marks.clear()
        self.app.game.arrows = {(square(u[:2]), square(u[2:4])) for u in ucis}

    # ---- drawing ----

    def draw(self, ui):
        app = self.app
        app.screen.fill(ui.BG)
        app.draw_board()
        if self.flash and time.time() - self.flash[1] < 0.6:
            pygame.draw.rect(app.screen, RED, app.game.rect(*self.flash[0]), 6)
        panel = pygame.Rect(ui.SIDE_X, ui.TOP_BAR_Y, ui.SIDE_W, ui.WIN_H - 2 * ui.TOP_BAR_Y)
        pygame.draw.rect(app.screen, ui.PANEL, panel, border_radius=10)
        self.draw_panel(ui, panel)

    def btn(self, rect, label, name, value=None, **kwargs):
        self.app.button(pygame.Rect(rect), label, ('mode', (name, value)), **kwargs)

    def header(self, panel, title, back='hub'):
        """Title with a Back button; returns the y below it."""
        self.app.text(title, (panel.centerx + 30, panel.y + 18), 'h2', anchor='midtop')
        rect = pygame.Rect(panel.x + 16, panel.y + 16, 70, 34)
        action = ('open', 'hub') if back == 'hub' else ('mode', (back, None))
        self.app.button(rect, 'Back', action, font='small_b')
        return panel.y + 66

    def paragraph(self, text, x, y, w, font='small', color=(200, 198, 194), max_lines=99):
        """Word-wrapped text; returns the y below it."""
        f = self.app.fonts[font]
        lines = []
        for part in text.split('\n'):
            line = ''
            for word in part.split():
                if line and f.size(line + ' ' + word)[0] > w:
                    lines.append(line)
                    line = word
                else:
                    line = f'{line} {word}' if line else word
            lines.append(line)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] += ' ...'
        for line in lines:
            self.app.text(line, (x, y), font, color)
            y += f.get_linesize()
        return y

    def move_box(self, ui, box, first_number=1, black_first=False, mine=None):
        """The moves played so far, wrapped; the latest rows win if there are too many."""
        app = self.app
        pygame.draw.rect(app.screen, ui.PANEL_2, box, border_radius=6)
        rows, x, number, black = [[]], 0, first_number, black_first
        for i, san in enumerate(app.san_moves):
            text = san if black and i else f'{number}{"..." if black else "."} {san}'
            width = app.fonts['move'].size(text)[0] + 14
            if x + width > box.w - 24:
                rows.append([])
                x = 0
            rows[-1].append((x, text, 'black' if black else 'white'))
            x += width
            number += black
            black = not black
        fit = max(1, (box.h - 16) // 27)
        for i, row in enumerate(rows[-fit:]):
            for x, text, color in row:
                app.text(text, (box.x + 14 + x, box.y + 9 + 27 * i), 'move',
                         ui.TEXT if mine in (None, color) else ui.MUTED)

    def list_rows(self, ui, rect, items, row_h=38):
        """Scrolling list. items: (label, detail, name, value[, colour of detail])"""
        app = self.app
        pygame.draw.rect(app.screen, ui.PANEL_2, rect, border_radius=6)
        self.rows, self.visible = len(items), rect.h // row_h
        self.scroll = max(0, min(self.scroll, self.rows - self.visible))
        for i, item in enumerate(items[self.scroll:self.scroll + self.visible]):
            label, detail, name, value = item[:4]
            row = pygame.Rect(rect.x, rect.y + i * row_h, rect.w - 10, row_h)
            if row.collidepoint(app.mouse):
                pygame.draw.rect(app.screen, ui.HIGHLIGHT, row, border_radius=6)
            elif i % 2:
                pygame.draw.rect(app.screen, ui.ROW_ALT, row, border_radius=6)
            color = item[4] if len(item) > 4 else ui.MUTED
            left = app.text(detail, (row.right - 10, row.centery), 'small', color, 'midright').left
            room = left - row.x - 24
            font = app.fonts['small_b']
            if font.size(label)[0] > room:
                while label and font.size(label + '...')[0] > room:
                    label = label[:-1]
                label += '...'
            app.text(label, (row.x + 12, row.centery), 'small_b', anchor='midleft')
            app.buttons.append((row, ('mode', (name, value))))
        if self.rows > self.visible:
            h = max(24, rect.h * self.visible // self.rows)
            y = rect.y + (rect.h - h) * self.scroll // (self.rows - self.visible)
            pygame.draw.rect(app.screen, ui.BUTTON, (rect.right - 7, y, 5, h), border_radius=3)

    def wheel(self, amount):
        self.scroll = max(0, min(self.rows - self.visible, self.scroll - 3 * amount))


class Hub(Mode):
    """Choice of what to practise."""

    ITEMS = [
        ('puzzles', 'Puzzles', 'Tactics, mates and endgame wins at your level'),
        ('openings', 'Openings', 'Learn and recall every named line'),
        ('endgames', 'Endgames', 'Win or hold key positions against the engine'),
        ('strategy', 'Middlegame and strategy', 'Guess the master move, play pawn structures'),
        ('review', 'Game review', 'Find your mistakes and practise them'),
    ]

    def __init__(self, app):
        super().__init__(app)
        self._engine = self._progress = None

    @property
    def engine(self):
        if self._engine is None:
            self._engine = Engine()
        return self._engine

    @property
    def progress(self):
        if self._progress is None:
            self._progress = Progress(puzzles.PROGRESS_DB)
        return self._progress

    def close(self):
        if self._engine:
            self._engine.close()
        if self._progress:
            self._progress.close()
        self._engine = self._progress = None

    def open(self, value=None):
        self.setup()

    def key(self, key, text=''):
        if key == pygame.K_ESCAPE:
            self.app.run_action(('menu', None))

    def draw_panel(self, ui, panel):
        app = self.app
        app.text('Training', (panel.centerx, panel.y + 18), 'title', anchor='midtop')
        app.button(pygame.Rect(panel.x + 16, panel.y + 24, 70, 34), 'Back', ('menu', None), font='small_b')
        y = panel.y + 92
        for key, name, text in self.ITEMS:
            def label(r, name=name, text=text):
                app.text(name, (r.x + 20, r.y + 16), 'h2')
                app.text(text, (r.x + 20, r.y + 50), 'small', ui.MUTED)
            app.button(pygame.Rect(panel.x + 24, y, panel.w - 48, 88), label, ('open', key))
            y += 104
        if self.engine.available:
            note = 'Stockfish found: endgames, guess the move and game review use it.'
        else:
            note = ('Stockfish not found. Choose it once in "python src/match_gui.py" (or set '
                    'STOCKFISH_PATH). Game review needs it; endgames then use the built-in bot.')
        self.paragraph(note, panel.x + 24, y + 6, panel.w - 48, color=ui.MUTED)
