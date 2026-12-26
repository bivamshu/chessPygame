"""Game review: Stockfish goes through a game, labels the mistakes and turns the
player's own ones into puzzles for the review queue."""
import glob
import io
import math
import os

import chess
import chess.pgn
import pygame

import puzzles
from const import GAMES_DIR
from engine import MATE
from notation import find_move
from training import Mode, RED

THINK = 0.2             # Stockfish seconds per position
THINK_MISTAKE = 0.5     # and for finding every acceptable move at a mistake
AMBER = (225, 170, 80)
YELLOW = (215, 205, 100)
# drop in winning chances (percent) -> label
LABELS = [(30, 'Blunder', RED), (20, 'Mistake', AMBER), (10, 'Inaccuracy', YELLOW)]


def win_chance(cp):
    """Winning chances in percent (the logistic curve Lichess uses)."""
    cp = max(-1000, min(1000, cp))
    return 100 / (1 + math.exp(-0.00368208 * cp))


def accuracy(drops):
    """Average move accuracy in percent (Lichess's per-move formula)."""
    if not drops:
        return 0
    return sum(max(0, min(100, 103.1668 * math.exp(-0.04354 * d) - 3.1669)) for d in drops) / len(drops)


def label_for(drop):
    return next(((name, color) for limit, name, color in LABELS if drop >= limit), None)


class ReviewMode(Mode):

    def __init__(self, app):
        super().__init__(app)
        self.screen = 'menu'
        self.futures = []

    @property
    def engine(self):
        return self.app.modes['hub'].engine

    def open(self, value=None):
        """The list of saved games, or straight to a game given as PGN text."""
        self.stop()
        self.setup()
        self.screen, self.scroll, self.note = 'menu', 0, ''
        self.files = sorted(glob.glob(os.path.join(GAMES_DIR, '*.pgn')), key=os.path.getmtime, reverse=True)
        if value:
            self.load(value, 'last game')

    def stop(self):
        for f in self.futures:
            if f:
                f.cancel()
        self.futures = []

    # ---- analysis ----

    def load(self, text, source):
        game = chess.pgn.read_game(io.StringIO(text))
        if game is None or not game.variations:
            self.note = 'There are no moves in that file.'
            return
        self.source = source
        self.headers = game.headers
        if not self.engine.available:
            self.note = 'Game review needs Stockfish. Choose it once in "python src/match_gui.py".'
            return
        board = game.board()
        self.setup(board.fen())
        self.first = (board.fullmove_number, not board.turn)
        self.moves, self.sans, self.fens, self.over = [], [], [board.fen()], []
        ours = self.app.board
        for move in game.mainline_moves():
            self.sans.append(board.san(move))
            self.moves.append(move.uci())
            board.push(move)
            self.fens.append(board.fen())
            piece, m = find_move(ours, move.uci())
            ours.move(piece, m)
            ours.next_turn()
        self.app.san_moves = list(self.sans)
        self.final = -MATE if board.is_checkmate() else 0 if board.is_game_over() else None
        # the player's side: the human against a bot, else White
        self.me = 'black' if (self.headers.get('Black') == 'Human' and self.headers.get('White') != 'Human') \
            else 'white'
        self.app.game.flipped = self.me == 'black'
        self.screen = 'analysing'
        last = len(self.fens) - (self.final is not None)
        self.futures = [self.engine.analyse(fen, THINK) for fen in self.fens[:last]]
        self.followups = None
        self.added = None
        self.app.view_ply = 0

    def update(self):
        if self.screen != 'analysing':
            return
        if self.followups is None:
            if not all(f.done() for f in self.futures):
                return
            self.judge()
            self.futures = [self.engine.analyse(self.fens[e['ply']], THINK_MISTAKE, multipv=4)
                            for e in self.errors if e['drop'] >= 20]
            self.followups = [e for e in self.errors if e['drop'] >= 20]
        elif all(f.done() for f in self.futures):
            for e, f in zip(self.followups, self.futures):
                lines = [x for x in f.result() if x.line]
                top = win_chance(lines[0].cp)
                e['best'] = lines[0].line[0]
                e['accept'] = [x.line[0] for x in lines if top - win_chance(x.cp) <= 5]
                if self.moves[e['ply']] in e['accept']:
                    e['drop'] = 0            # the longer search likes the move after all
            self.errors = [e for e in self.errors if e['drop'] >= 10]
            self.futures = []
            self.screen = 'result'
            self.jump(self.errors_of(self.me)[0]['ply'] if self.errors_of(self.me) else 0)

    def judge(self):
        """Scores, accuracy and errors from the finished analysis."""
        tops = [f.result()[0] for f in self.futures]
        cps = [t.cp for t in tops] + ([self.final] if self.final is not None else [])
        white = [cp if fen.split()[1] == 'w' else -cp for cp, fen in zip(cps, self.fens)]
        self.graph = [win_chance(cp) for cp in white]
        self.errors, drops = [], {'white': [], 'black': []}
        for i, uci in enumerate(self.moves):
            side = 'white' if self.fens[i].split()[1] == 'w' else 'black'
            drop = max(0, win_chance(cps[i]) - (100 - win_chance(cps[i + 1])))
            best = tops[i].line[0] if tops[i].line else uci
            if best == uci:
                drop = 0
            drops[side].append(drop)
            if label_for(drop):
                self.errors.append({'ply': i, 'side': side, 'drop': drop, 'best': best, 'accept': [best]})
        self.accuracy = {s: accuracy(d) for s, d in drops.items()}

    def errors_of(self, side):
        return [e for e in self.errors if e['side'] == side]

    def puzzle_errors(self):
        """Mistakes and blunders with an opponent's move before them."""
        return [e for e in self.errors_of(self.me) if e['drop'] >= 20 and e['ply'] > 0]

    def add_puzzles(self):
        store = puzzles.PuzzleStore(puzzles.PUZZLE_DB, puzzles.PROGRESS_DB)
        self.added = sum(store.add_own(self.fens[e['ply'] - 1], [self.moves[e['ply'] - 1], e['best']],
                                       e['accept'], f"{self.source}, move {self.number(e['ply'])}")
                         for e in self.puzzle_errors())
        store.close()

    # ---- navigation ----

    def number(self, ply):
        first, black = self.first
        ply += black
        return f"{first + ply // 2}{'...' if ply % 2 else '.'}"

    def current(self):
        return len(self.moves) if self.app.view_ply is None else self.app.view_ply

    def jump(self, where):
        """Show a position; before an error, with an arrow for the better move."""
        self.app.navigate(where)
        self.app.game.arrows.clear()
        self.app.game.marks.clear()
        if self.screen == 'result':
            e = self.error_here()
            if e:
                self.arrow(e['best'])

    def error_here(self):
        return next((e for e in self.errors if e['ply'] == self.current()), None)

    # ---- input ----

    def action(self, name, value=None):
        if name == 'file':
            with open(value, encoding='utf-8', errors='replace') as f:
                self.load(f.read(), os.path.basename(value)[:-4])
        elif name == 'jump':
            self.jump(value)
        elif name == 'me':
            self.me, self.added, self.scroll = value, None, 0
            self.app.game.flipped = value == 'black'
        elif name == 'add':
            self.add_puzzles()
        elif name == 'back':
            self.open()

    def key(self, key, text=''):
        if key == pygame.K_ESCAPE:
            super().key(key) if self.screen == 'menu' else self.open()
        elif self.screen == 'result':
            where = {pygame.K_LEFT: 'prev', pygame.K_RIGHT: 'next', pygame.K_HOME: 'first',
                     pygame.K_END: 'last'}.get(key)
            if where:
                self.jump(where)
            elif key == pygame.K_f:
                self.app.game.flipped = not self.app.game.flipped

    # ---- drawing ----

    def draw_panel(self, ui, panel):
        x, w = panel.x + 16, panel.w - 32
        if self.screen == 'menu':
            self.draw_menu(ui, panel, x, w)
        elif self.screen == 'analysing':
            y = self.header(panel, 'Game review', back='back')
            done, total = sum(f.done() for f in self.futures), max(1, len(self.futures))
            self.app.text('Analysing the moves...' if self.followups is None else 'Checking your mistakes...',
                          (x, y + 20), 'mid')
            bar = pygame.Rect(x, y + 56, w, 14)
            pygame.draw.rect(self.app.screen, ui.PANEL_2, bar, border_radius=7)
            pygame.draw.rect(self.app.screen, ui.GREEN, (*bar.topleft, w * done // total, 14), border_radius=7)
        else:
            self.draw_result(ui, panel, x, w)

    def draw_menu(self, ui, panel, x, w):
        y = self.header(panel, 'Game review')
        y = self.paragraph('Choose a saved game. First try to say yourself where it turned, then look. '
                           'After a game, "Find mistakes" on the result card does the same.', x, y, w) + 10
        if self.note:
            y = self.paragraph(self.note, x, y, w, color=RED) + 10
        items = [(os.path.basename(f)[:-4], '', 'file', f) for f in self.files]
        if items:
            self.list_rows(ui, pygame.Rect(x, y, w, panel.bottom - 16 - y), items)
        else:
            self.app.text('No saved games yet.', (x, y), 'mid', ui.MUTED)

    def draw_result(self, ui, panel, x, w):
        app = self.app
        y = self.header(panel, 'Game review', back='back')
        half = (w - 12) // 2
        for i, side in enumerate(('white', 'black')):
            def label(r, side=side):
                name = self.headers.get(side.capitalize(), '?')
                app.text(f'{name}'[:22], (r.centerx, r.y + 6), 'small_b', anchor='midtop')
                app.text(f'{side.capitalize()}: {self.accuracy[side]:.0f}% accuracy', (r.centerx, r.bottom - 6),
                         'small', ui.MUTED, 'midbottom')
            self.btn((x + i * (half + 12), y, half, 52), label, 'me', side,
                     kind='selected' if side == self.me else 'normal')
        y += 66

        # white's winning chances over the game; click to jump
        box = pygame.Rect(x, y, w, 84)
        pygame.draw.rect(app.screen, (64, 61, 57), box)
        n = len(self.graph)
        points = [(box.x + i * (w - 1) / max(1, n - 1), box.bottom - box.h * g / 100) for i, g in enumerate(self.graph)]
        if n > 1:
            pygame.draw.polygon(app.screen, (225, 225, 220), points + [box.bottomright, box.bottomleft])
        pygame.draw.line(app.screen, (140, 135, 125), box.midleft, box.midright)
        cx = points[min(self.current(), n - 1)][0]
        pygame.draw.line(app.screen, ui.GREEN, (cx, box.top), (cx, box.bottom), 2)
        for i in range(n):
            left = points[i][0] - w / max(1, n - 1) / 2
            app.buttons.append((pygame.Rect(left, box.y, w / max(1, n - 1) + 1, box.h), ('mode', ('jump', i))))
        y += 98

        cur = self.current()
        e = self.error_here()
        if e:
            name, color = label_for(e['drop'])
            app.text(f'{self.number(cur)} {self.sans[cur]}: {name.lower()}', (x, y), 'mid_b', color)
            better = chess.Board(self.fens[cur]).san(chess.Move.from_uci(e['best']))
            text = f"Better was {better} (arrow). It cost {e['drop']:.0f}% winning chances."
        elif cur < len(self.moves):
            app.text(f'Next: {self.number(cur)} {self.sans[cur]}', (x, y), 'mid_b')
            text = 'A good or acceptable move.'
        else:
            app.text('End of the game', (x, y), 'mid_b')
            text = self.headers.get('Termination', '')
        self.paragraph(text, x, y + 28, w, color=ui.MUTED, max_lines=2)
        y += 76
        bw = (w - 24) // 4
        for i, glyph in enumerate(('first', 'prev', 'next', 'last')):
            enabled = cur > 0 if i < 2 else cur < len(self.moves)
            app.icon_button(pygame.Rect(x + i * (bw + 8), y, bw, 38), glyph, ('mode', ('jump', glyph)), enabled)
        y += 54

        errors = self.errors_of(self.me)
        app.text(f'{self.me.capitalize()}: {len(errors)} moves to look at' if errors else
                 f'{self.me.capitalize()}: no real mistakes. Well played!', (x, y), 'small_b', ui.MUTED)
        y += 24
        items = []
        for e in errors:
            name, color = label_for(e['drop'])
            items.append((f"{self.number(e['ply'])} {self.sans[e['ply']]}", name, 'jump', e['ply'], color))
        bottom = panel.bottom - 66
        if items:
            self.list_rows(ui, pygame.Rect(x, y, w, bottom - 14 - y), items, row_h=32)
        count = len(self.puzzle_errors())
        if self.added is None:
            text = f'Practise these mistakes ({count})'
        else:
            text = f'{self.added} added to puzzle review' if self.added else 'Already in puzzle review'
        self.btn((x, bottom, w, 50), text, 'add', kind='primary',
                 enabled=self.added is None and count > 0 and os.path.exists(puzzles.PUZZLE_DB))
