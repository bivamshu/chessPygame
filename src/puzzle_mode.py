"""Puzzle trainer screens: theme menu and solving.

Uses the main window (`app`, see main.py) for the board, buttons and input; the
library, rating and review queue are in puzzles.py.
"""
import time

import pygame

import puzzles
from board import opponent
from notation import san as to_san
from puzzles import PuzzleStore, THEME_GROUPS, THEMES
from training import Mode, RED, REPLY_DELAY, square

LEVELS = [(-250, 'Easier'), (0, 'My level'), (250, 'Harder')]


class PuzzleMode(Mode):

    def __init__(self, app):
        super().__init__(app)
        self.store = None
        self.screen = 'menu'         # 'menu' | 'solve'
        self.theme = None            # None = mixed
        self.level = 0
        self.reviewing = False       # working through the review queue
        self.puzzle = None

    # ------------------------------------------------------------------
    # flow
    # ------------------------------------------------------------------

    def open(self, value=None):
        if self.store is None:
            try:
                self.store = PuzzleStore(puzzles.PUZZLE_DB, puzzles.PROGRESS_DB)
            except FileNotFoundError:
                pass                 # the menu explains how to build the library
        self.show_menu()

    def close(self):
        if self.store:
            self.store.close()
            self.store = None

    def show_menu(self):
        self.screen = 'menu'
        self.puzzle = None
        self.setup()
        if self.store:
            self.stats = self.store.theme_stats()
            self.due = self.store.due_count()

    def next(self):
        puzzle = (self.store.next_review() if self.reviewing
                  else self.store.next_puzzle(self.theme, self.level))
        if puzzle is None:
            self.show_menu()         # review queue finished
        else:
            self.load(puzzle)

    def load(self, puzzle, retry=False):
        app = self.app
        self.screen = 'solve'
        self.puzzle = puzzle
        self.recorded = retry        # only the first try counts
        self.outcome = None          # True / False once the first try is decided
        self.change = 0
        self.index = 0               # next move of the solution
        self.finished = False
        self.showing = False         # playing out the solution
        self.hints = 0
        self.setup(puzzle.fen)
        self.color = opponent(app.board.next_player)
        self.first_number = app.board.fullmove_number
        app.game.flipped = self.color == 'black'
        self.auto_at = time.time() + REPLY_DELAY    # the opponent moves first
        self.message = ('', None)

    def can_move(self):
        return (self.screen == 'solve' and not self.finished and self.auto_at is None
                and self.app.anim is None and self.app.pending_promotion is None)

    def decide(self, solved):
        """Record the first try, once."""
        if self.recorded:
            return
        self.recorded = True
        self.outcome = solved
        self.change = self.store.record(self.puzzle, solved, self.reviewing)

    def play(self, piece, move, animate):
        """The player's move (called by Main.do_move)."""
        app = self.app
        mates = to_san(app.board, piece, move).endswith('#')
        accepted = mates or move.uci() in self.puzzle.accept
        if move.uci() != self.puzzle.moves[self.index] and not accepted:
            self.decide(False)
            self.reject(move)
            self.message = ('Not the best move. Try again.', RED)
            return
        app.game.selected = None
        app.apply_move(piece, move, animate)
        self.index = len(self.puzzle.moves) if accepted else self.index + 1
        self.hints = 0
        if self.index >= len(self.puzzle.moves):
            self.finish()
        else:
            self.message = ('Good move, keep going.', None)
            self.auto_at = time.time() + REPLY_DELAY

    def finish(self):
        self.finished = True
        self.auto_at = None
        if not self.showing:
            self.decide(True)

    def update(self):
        """Automatic moves: the opponent's replies and the shown solution."""
        if (self.screen != 'solve' or self.auto_at is None or self.app.anim
                or time.time() < self.auto_at):
            return
        self.make(self.puzzle.moves[self.index])
        self.index += 1
        self.auto_at = None
        if self.index >= len(self.puzzle.moves):
            self.finish()
        elif self.showing:
            self.auto_at = time.time() + 2 * REPLY_DELAY

    def hint(self):
        """First hint: the piece to move. Second: where it goes. Counts as a miss."""
        if not self.can_move():
            return
        self.decide(False)
        self.hints = min(2, self.hints + 1)
        uci = self.puzzle.moves[self.index]
        frm, to = square(uci[:2]), square(uci[2:4])
        self.app.game.marks = {frm}
        if self.hints == 2:
            self.app.game.arrows = {(frm, to)}
        self.message = ('Move the marked piece.' if self.hints == 1 else 'Play the arrow.', None)

    def show_solution(self):
        if self.finished or self.showing:
            return
        self.decide(False)
        self.showing = True
        self.app.pending_promotion = None
        self.app.game.selected = None
        self.app.game.dragger.undrag_piece()
        self.app.game.marks.clear()
        self.app.game.arrows.clear()
        self.message = ('Watch the solution.', None)
        if self.auto_at is None:
            self.auto_at = time.time()

    def action(self, name, value=None):
        if name == 'home':
            self.app.open_mode('hub')
        elif name == 'menu':
            self.show_menu()
        elif name == 'theme':
            self.theme, self.reviewing = value, False
            self.next()
        elif name == 'review':
            self.reviewing = True
            self.next()
        elif name == 'level':
            self.level = value
        elif name == 'start_rating':
            self.store.set_start_rating(self.store.rating + value)
        elif name == 'next':
            self.next()
        elif name == 'retry':
            self.load(self.puzzle, retry=True)
        elif name == 'hint':
            self.hint()
        elif name == 'solution':
            self.show_solution()

    def key(self, key, text=''):
        if key == pygame.K_t:
            self.app.game.change_theme()
        elif self.screen == 'menu':
            if key == pygame.K_ESCAPE:
                self.action('home')
        elif key == pygame.K_ESCAPE:
            if self.app.pending_promotion:
                self.app.pending_promotion = None
            else:
                self.show_menu()
        elif key == pygame.K_f:
            self.app.game.flipped = not self.app.game.flipped
        elif key == pygame.K_h:
            self.hint()
        elif key == pygame.K_r and self.recorded:
            self.load(self.puzzle, retry=True)
        elif key in (pygame.K_n, pygame.K_SPACE) and self.finished:
            self.next()

    # ------------------------------------------------------------------
    # drawing
    # ------------------------------------------------------------------

    def draw_panel(self, ui, panel):
        """`ui` is the main module, for its layout and colour constants."""
        if self.screen == 'menu':
            self.draw_menu(ui, panel)
        else:
            self.draw_solve(ui, panel)

    def draw_menu(self, ui, panel):
        app = self.app
        x, w = panel.x + 24, panel.w - 48
        third = (w - 24) // 3
        app.text('Puzzles', (panel.centerx, panel.y + 14), 'title', anchor='midtop')
        app.button(pygame.Rect(x, panel.y + 20, 70, 34), 'Back', ('mode', ('home', None)), font='small_b')
        y = panel.y + 74
        if self.store is None:
            for line in ('The puzzle library is missing. Build it with:',
                         'python tools/import_puzzles.py <file>', '(see the top of that file)'):
                app.text(line, (x, y), 'small')
                y += 24
            return

        app.text(f'Your puzzle rating: {self.store.rating:.0f}', (x, y), 'mid_b')
        if self.store.rated_count == 0:
            for i, step in enumerate((-100, 100)):
                app.button(pygame.Rect(panel.right - 24 - 104 + i * 56, y - 3, 48, 30), f'{step:+d}',
                           ('mode', ('start_rating', step)), font='small_b')
        else:
            app.text(f'{self.store.rated_count} tried', (panel.right - 24, y + 4), 'small', ui.MUTED, 'topright')
        y += 38
        for i, (offset, label) in enumerate(LEVELS):
            app.button(pygame.Rect(x + i * (third + 12), y, third, 34), label, ('mode', ('level', offset)),
                       kind='selected' if self.level == offset else 'normal', font='small_b')
        y += 48
        half = (w - 12) // 2
        app.button(pygame.Rect(x, y, half, 48), 'Mixed puzzles', ('mode', ('theme', None)), kind='primary')
        app.button(pygame.Rect(x + half + 12, y, half, 48), f'Review misses ({self.due})',
                   ('mode', ('review', None)), enabled=self.due > 0)
        y += 62

        for title, themes in THEME_GROUPS:
            app.text(title, (x, y), 'small_b', ui.MUTED)
            y += 22
            for i, (key, name) in enumerate(themes):
                rect = pygame.Rect(x + (i % 3) * (third + 12), y + (i // 3) * 46, third, 38)
                app.button(rect, self.theme_label(ui, key, name), ('mode', ('theme', key)))
            y += (len(themes) + 2) // 3 * 46 + 6
        app.text('The % is your first-try success for each theme',
                 (panel.centerx, panel.bottom - 24), 'small', ui.FAINT, 'midtop')

    def theme_label(self, ui, key, name):
        solved, tried = self.stats.get(key, (0, 0))

        def draw(r):
            if tried:
                self.app.text(name, (r.centerx, r.y + 2), 'small_b', anchor='midtop')
                self.app.text(f'{100 * solved // tried}% of {tried}', (r.centerx, r.bottom - 3), 'eval',
                              ui.MUTED, 'midbottom')
            else:
                self.app.text(name, r.center, 'small_b', anchor='center')
        return draw

    def draw_solve(self, ui, panel):
        app, p = self.app, self.puzzle
        x, w = panel.x + 16, panel.w - 32
        title = 'Review' if self.reviewing else THEMES.get(self.theme, 'Mixed puzzles')
        app.text(title, (x, panel.y + 14), 'h2')
        app.text(f'Rating {self.store.rating:.0f}', (panel.right - 16, panel.y + 18), 'small_b',
                 ui.MUTED, 'topright')

        y = panel.y + 64
        if self.finished:
            if self.outcome:
                head, color = 'Solved!', ui.GREEN
            elif self.outcome is None:      # a retry
                head, color = 'Solution shown' if self.showing else 'Solved this time', ui.TEXT
            else:
                head, color = 'Missed', RED
        else:
            head, color = f'{self.color.capitalize()} to play', ui.TEXT
        app.text(head, (x, y), 'title', color)
        y += 50
        text, color = self.message
        if self.finished:
            text, color = '', None
            if self.outcome is not None:
                text = f'Rating {self.change:+.0f}' if not self.reviewing else ''
                if not self.outcome:
                    text = (text + '.  ' if text else '') + 'It will come back for review tomorrow.'
        elif not text:
            text = 'Find the best move.'
        app.text(text, (x, y), 'mid', color or ui.MUTED)

        # moves played so far
        y += 46
        box = pygame.Rect(x, y, w, 230)
        self.move_box(ui, box, self.first_number, self.color == 'white', mine=self.color)

        # what the puzzle was about: only once it is over, it gives the idea away
        y = box.bottom + 16
        if self.finished:
            names = [THEMES[t] for t in p.themes if t in THEMES]
            app.text(f'Puzzle rating {p.rating}' if p.rating else f'From your game: {p.url}', (x, y),
                     'small_b', ui.MUTED)
            line, y = '', y + 24
            for name in names:
                if app.fonts['mid'].size(line + name)[0] > w - 20:
                    app.text(line, (x, y), 'mid')
                    line, y = '', y + 26
                line += (', ' if line else '') + name
            app.text(line, (x, y), 'mid')

        y = panel.bottom - 188
        half = (w - 12) // 2
        if self.finished:
            app.button(pygame.Rect(x, y, w, 60), 'Next puzzle', ('mode', ('next', None)),
                       kind='primary', font='h2')
        else:
            app.button(pygame.Rect(x, y, half, 60), 'Hint', ('mode', ('hint', None)), enabled=self.can_move())
            app.button(pygame.Rect(x + half + 12, y, half, 60), 'Show solution',
                       ('mode', ('solution', None)), enabled=not self.showing)
        y += 74
        app.button(pygame.Rect(x, y, half, 42), 'Try again', ('mode', ('retry', None)),
                   font='small_b', enabled=self.recorded)
        app.button(pygame.Rect(x + half + 12, y, half, 42), 'Themes', ('mode', ('menu', None)), font='small_b')
        app.text('H hint  -  R try again  -  Space next  -  F flip  -  Esc themes',
                 (panel.centerx, panel.bottom - 32), 'small', ui.FAINT, 'midtop')
