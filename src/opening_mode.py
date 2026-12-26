"""Opening trainer: browse every named line, learn it with arrows, then recall it."""
import time

import pygame

from openings import IDEAS, Openings
from training import Mode, RED, REPLY_DELAY


class OpeningMode(Mode):

    def open(self, value=None):
        if not hasattr(self, 'book'):
            self.book = Openings()
            self.side = 'white'
            self.query = ''
        self.show_families()

    # ---- screens ----

    def show_families(self):
        self.screen, self.playing, self.scroll = 'families', False, 0
        self.setup()
        progress = self.app.modes['hub'].progress
        self.boxes = {s: progress.opening_boxes(s) for s in ('white', 'black')}
        self.due = [(s, line) for s, boxes in self.boxes.items()
                    for line, (_, due) in boxes.items() if due and line in self.book.lines]
        self.names = self.book.search(self.query)

    def show_family(self, family, side=None):
        self.screen, self.playing, self.scroll = 'family', False, 0
        self.family = family
        self.side = side or self.book.side_of(family)
        self.boxes = {s: self.app.modes['hub'].progress.opening_boxes(s) for s in ('white', 'black')}
        self.setup(side=self.side)
        for uci in self.book.families[family][0].moves:
            self.make(uci, animate=False)

    # ---- drilling ----

    def next_line(self):
        """Next line of the review queue or the family: due first, then new ones."""
        progress = self.app.modes['hub'].progress
        self.boxes = {s: progress.opening_boxes(s) for s in ('white', 'black')}
        if self.reviewing:
            for side, boxes in self.boxes.items():
                for line, (_, due) in boxes.items():
                    if due and line in self.book.lines:
                        self.side = side
                        return self.start(self.book.lines[line])
            return self.show_families()
        boxes = self.boxes[self.side]
        lines = self.book.for_side(self.family, self.side)
        for line in [x for x in lines if boxes.get(x.id, (0, False))[1]] + \
                    [x for x in lines if x.id not in boxes]:
            return self.start(line)
        self.show_family(self.family, self.side)

    def start(self, line, learn=None):
        """Play through a line; one that was never practised is shown with arrows first."""
        self.line = line
        self.family = line.family
        self.learning = line.id not in self.boxes[self.side] if learn is None else learn
        self.screen, self.playing = 'drill', True
        self.index, self.missed, self.done, self.restart_at = 0, False, False, None
        self.setup(side=self.side)
        self.message = ('Learn: follow the arrows.' if self.learning else 'Now from memory.', None)
        self.auto_at = time.time() + REPLY_DELAY

    def my_turn(self):
        return self.app.board.next_player == self.side

    def can_move(self):
        return (self.playing and not self.done and self.auto_at is None and self.my_turn()
                and self.idle())

    def play(self, piece, move, animate):
        expected = self.line.moves[self.index]
        if move.uci() != expected:
            self.reject(move)
            if not self.learning:
                self.missed = True
                self.arrow(expected)
                self.message = ('This line goes another way: follow the arrow.', RED)
            return
        self.app.game.selected = None
        self.app.apply_move(piece, move, animate)
        self.advance()

    def advance(self):
        self.index += 1
        self.auto_at = time.time() + REPLY_DELAY
        if self.index < len(self.line.moves):
            return
        self.auto_at = None
        if self.learning:
            self.message = ('Good. Now play it from memory.', None)
            self.restart_at = time.time() + 1.2
        else:
            self.done = True
            self.app.modes['hub'].progress.record_opening(self.side, self.line.id, not self.missed)

    def update(self):
        if self.screen != 'drill' or not self.idle():
            return
        if self.restart_at and time.time() > self.restart_at:
            self.start(self.line, learn=False)
        elif self.auto_at and time.time() > self.auto_at:
            self.auto_at = None
            if not self.my_turn():
                self.make(self.line.moves[self.index])
                self.advance()
            elif self.learning:
                self.arrow(self.line.moves[self.index])

    # ---- input ----

    def action(self, name, value=None):
        if name == 'families':
            self.show_families()
        elif name == 'family':
            self.show_family(value)
        elif name == 'side':
            self.side = value
            if self.screen == 'family':
                self.show_family(self.family, value)
        elif name == 'line':
            self.reviewing = False
            self.start(self.book.lines[value])
        elif name in ('drill', 'due'):
            self.reviewing = name == 'due'
            self.next_line()
        elif name == 'next':
            self.next_line()
        elif name == 'show':
            self.start(self.line, learn=True)
        elif name == 'again':
            self.start(self.line, learn=False)
        elif name == 'back':
            self.show_families() if self.reviewing else self.show_family(self.family, self.side)

    def key(self, key, text=''):
        if key == pygame.K_ESCAPE:
            if self.screen == 'families':
                if self.query:
                    self.query = ''
                    self.show_families()
                else:
                    super().key(key)
            else:
                self.action('back' if self.screen == 'drill' else 'families')
        elif self.screen == 'families':
            query = self.query[:-1] if key == pygame.K_BACKSPACE else self.query
            if text.isprintable():
                query += text
            if query != self.query:
                self.query, self.scroll = query, 0
                self.names = self.book.search(query)
        elif self.screen == 'drill' and self.done and key in (pygame.K_SPACE, pygame.K_n):
            self.next_line()

    # ---- drawing ----

    def side_buttons(self, x, y, w):
        half = (w - 12) // 2
        for i, side in enumerate(('white', 'black')):
            self.btn((x + i * (half + 12), y, half, 38), f'Play {side.capitalize()}', 'side', side,
                     kind='selected' if self.side == side else 'normal', font='small_b')

    def known(self, family):
        lines = self.book.for_side(family, self.side)
        return sum(x.id in self.boxes[self.side] for x in lines), len(lines)

    def draw_panel(self, ui, panel):
        x, w = panel.x + 16, panel.w - 32
        getattr(self, 'draw_' + self.screen)(ui, panel, x, w)

    def draw_families(self, ui, panel, x, w):
        y = self.header(panel, 'Openings')
        self.side_buttons(x, y, w)
        y += 52
        self.btn((x, y, w, 48), f'Review due lines ({len(self.due)})', 'due', kind='primary',
                 enabled=bool(self.due))
        y += 64
        box = pygame.Rect(x, y, w, 36)
        pygame.draw.rect(self.app.screen, ui.PANEL_2, box, border_radius=6)
        self.app.text(self.query + '|' if self.query else 'Type to search', (box.x + 12, box.centery),
                      'mid', ui.TEXT if self.query else ui.FAINT, 'midleft')
        y += 46
        items = []
        for name in self.names:
            known, total = self.known(name)
            items.append((name, f'{known} / {total}', 'family', name, ui.GREEN if known else ui.MUTED))
        self.list_rows(ui, pygame.Rect(x, y, w, panel.bottom - 40 - y), items)
        self.app.text('The numbers are lines practised / lines in total', (panel.centerx, panel.bottom - 28),
                      'small', ui.FAINT, 'midtop')

    def draw_family(self, ui, panel, x, w):
        y = self.header(panel, self.family, back='families')
        if self.family in IDEAS:
            y = self.paragraph(IDEAS[self.family], x, y, w) + 12
        self.side_buttons(x, y, w)
        y += 52
        known, total = self.known(self.family)
        self.btn((x, y, w, 48), f'Practise next line ({known} of {total} done)', 'drill', kind='primary',
                 enabled=total > 0)
        y += 62
        items = []
        for line in self.book.for_side(self.family, self.side):
            box, due = self.boxes[self.side].get(line.id, (None, False))
            state = 'new' if box is None else 'due' if due else f'level {box + 1}'
            items.append((line.variation, f'{(len(line.moves) + 1) // 2} moves   {state}', 'line', line.id,
                          ui.MUTED if box is None else RED if due else ui.GREEN))
        self.list_rows(ui, pygame.Rect(x, y, w, panel.bottom - 16 - y), items)

    def draw_drill(self, ui, panel, x, w):
        y = self.header(panel, self.family, back='back')
        y = self.paragraph(f'{self.line.variation}  ({self.line.eco})', x, y, w, 'mid_b', ui.TEXT) + 8
        if self.done:
            text = ('Remembered!', ui.GREEN) if not self.missed else ('Missed: due again today.', RED)
        else:
            text = (self.message[0], self.message[1] or ui.MUTED)
        self.app.text(text[0], (x, y), 'mid', text[1])
        y += 38
        self.move_box(ui, pygame.Rect(x, y, w, 210), mine=self.side)
        y += 226
        if self.family in IDEAS:
            self.paragraph(IDEAS[self.family], x, y, w)
        y = panel.bottom - 132
        self.btn((x, y, w, 56), 'Next line', 'next', kind='primary', font='h2', enabled=self.done)
        half = (w - 12) // 2
        self.btn((x, y + 70, half, 42), 'Show the line', 'show', font='small_b')
        self.btn((x + half + 12, y + 70, half, 42), 'Again from memory', 'again', font='small_b')
