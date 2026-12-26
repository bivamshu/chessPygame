"""Middlegame trainer: guess the moves of a strong game, or play a pawn structure.

Games come from strategy/master_games.pgn (Lichess broadcasts, CC BY-SA 4.0) and
from any PGN file the player puts in books/, whose comments are shown as well.
"""
import glob
import os
import random
import re
import time

import chess.pgn
import pygame

from structures import STRUCTURES, position
from training import Mode, RED, REPLY_DELAY

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
MASTER_GAMES = os.path.join(ROOT, 'strategy', 'master_games.pgn')
BOOKS_DIR = os.path.join(ROOT, 'books')
SKIP_PLIES = 10         # opening moves played automatically
THINK = 0.6             # Stockfish seconds to compare two moves
LEVELS = ['easy', 'medium', 'hard', 'max']


def points_for(loss):
    """Points for a move that is `loss` centipawns worse than the game move."""
    return 3 if loss <= 20 else 2 if loss <= 60 else 1 if loss <= 120 else 0


def clean_comment(text):
    return ' '.join(re.sub(r'\[%[^\]]*\]', '', text).split())


class StrategyMode(Mode):

    def __init__(self, app):
        super().__init__(app)
        self.screen = 'menu'
        self.indexes = {}            # path -> (modified, [(offset, headers)])
        self.pending = None

    @property
    def hub(self):
        return self.app.modes['hub']

    def open(self, value=None):
        self.screen, self.playing, self.scroll = 'menu', False, 0
        self.pending = None
        self.setup()
        os.makedirs(BOOKS_DIR, exist_ok=True)
        self.files = sorted(glob.glob(os.path.join(BOOKS_DIR, '*.pgn')))
        self.average = self.hub.progress.guess_average()

    # ---- game files ----

    def index(self, path):
        """[(offset, headers)] of every game in a PGN file."""
        stamp = os.path.getmtime(path)
        if self.indexes.get(path, (None,))[0] != stamp:
            games = []
            with open(path, encoding='utf-8', errors='replace') as f:
                while True:
                    offset = f.tell()
                    headers = chess.pgn.read_headers(f)
                    if headers is None:
                        break
                    games.append((offset, headers))
            self.indexes[path] = (stamp, games)
        return self.indexes[path][1]

    @staticmethod
    def label(headers):
        return f"{headers.get('White', '?')} - {headers.get('Black', '?')}"

    def random_game(self):
        seen = self.hub.progress.guessed_games()
        games = self.index(MASTER_GAMES)
        fresh = [g for g in games if self.key_of(g[1]) not in seen]
        self.path = MASTER_GAMES
        self.start(random.choice(fresh or games)[0])

    def key_of(self, headers):
        return f"{self.label(headers)} {headers.get('Date', '')}"

    # ---- guess the move ----

    def start(self, offset, side=None):
        with open(self.path, encoding='utf-8', errors='replace') as f:
            f.seek(offset)
            self.record = chess.pgn.read_game(f)
        headers = self.record.headers
        if 'Variant' in headers and headers['Variant'].lower() not in ('standard', 'chess', ''):
            self.screen, self.note = 'games', 'That game is not standard chess.'
            return
        self.offset = offset
        self.side = side or ('black' if headers.get('Result') == '0-1' else 'white')
        self.screen, self.playing = 'guess', True
        self.setup(self.record.board().fen(), self.side)
        board = self.app.board
        self.first = (board.fullmove_number, board.next_player == 'black')
        self.node = self.record
        self.plies = 0
        # annotated positions that start mid-game are asked from the first move
        self.skip = SKIP_PLIES if 'FEN' not in headers else 0
        self.points = self.possible = 0
        self.verdict = None          # (text, colour, detail)
        self.comment = clean_comment(self.record.comment)
        self.pending = None          # (future, uci guessed, its SAN)
        self.finished = False
        self.auto_at = time.time() + REPLY_DELAY

    def next_node(self):
        return self.node.variations[0] if self.node.variations else None

    def my_turn(self):
        return self.app.board.next_player == self.side and self.plies >= self.skip

    def can_move(self):
        return (self.playing and not self.finished and self.pending is None and self.auto_at is None
                and self.my_turn() and self.idle())

    def play(self, piece, move, animate):
        uci, game = move.uci(), self.next_node().move.uci()
        san = self.node.board().san(chess.Move.from_uci(uci))
        self.app.game.selected = None
        if uci == game:
            self.score(3, f'{san}: the move played in the game.')
        elif self.hub.engine.available:
            self.reject(move)
            self.flash = None
            fen = self.app.board.fen()
            self.pending = (self.hub.engine.analyse(fen, THINK, multipv=2, only=[uci, game]), uci, san)
        else:
            self.score(0, f'{san}: not the game move.')

    def score(self, points, text):
        color = [RED, (225, 170, 80), (170, 200, 110), (129, 182, 76)][points]
        self.points += points
        self.possible += 3
        self.verdict = (f'+{points}', color, text)
        self.step()

    def step(self):
        """Play the next move of the game."""
        node = self.next_node()
        self.make(node.move.uci())
        self.node = node
        self.plies += 1
        if node.comment:
            self.comment = clean_comment(node.comment)
        if node.is_end():
            self.finished = True
            if self.possible:
                self.hub.progress.record_guess(self.key_of(self.record.headers), self.points, self.possible)
        elif self.plies < self.skip:
            self.auto_at = time.time() + 0.2
        elif self.app.board.next_player != self.side:
            self.auto_at = time.time() + 1.0
        else:
            self.auto_at = None

    def update(self):
        if self.screen != 'guess' or self.finished or not self.idle():
            return
        if self.pending:
            future, uci, san = self.pending
            if not future.done():
                return
            self.pending = None
            cp = {line.line[0]: max(-1000, min(1000, line.cp)) for line in future.result() if line.line}
            game = self.next_node()
            loss = cp.get(game.move.uci(), 0) - cp.get(uci, 0)
            points = points_for(loss)
            words = {3: 'as good as', 2: 'close to', 1: 'weaker than', 0: 'clearly worse than'}[points]
            self.score(points, f'{san} is {words} the game move {game.san()}'
                       + (f' ({loss / 100:.1f} pawns).' if loss > 20 else '.'))
        elif self.auto_at and time.time() > self.auto_at:
            self.auto_at = None
            if self.next_node() is None:
                self.finished = True
            elif not self.my_turn():
                self.step()

    # ---- input ----

    def action(self, name, value=None):
        if name == 'random':
            self.random_game()
        elif name == 'file':
            self.path = value
            self.screen, self.scroll, self.note = 'games', 0, ''
        elif name == 'game':
            self.start(value)
        elif name == 'other_side':
            self.start(self.offset, 'black' if self.side == 'white' else 'white')
        elif name == 'skip' and self.can_move():
            self.score(0, f'The game move was {self.next_node().san()}.')
        elif name == 'structure':
            self.structure = next(s for s in STRUCTURES if s.id == value)
            self.screen = 'structure'
            self.fen = position(self.structure)
            self.setup(self.fen)
        elif name == 'level':
            settings = self.app.settings
            settings['difficulty'] = LEVELS[(LEVELS.index(settings['difficulty']) + 1) % len(LEVELS)]
        elif name == 'play':
            self.app.start_game(self.fen, value)
        elif name == 'flip':
            self.app.game.flipped = not self.app.game.flipped
        elif name == 'back':
            self.open()

    def key(self, key, text=''):
        if key == pygame.K_ESCAPE:
            super().key(key) if self.screen == 'menu' else self.open()
        elif key == pygame.K_f:
            self.app.game.flipped = not self.app.game.flipped

    # ---- drawing ----

    def draw_panel(self, ui, panel):
        getattr(self, 'draw_' + self.screen)(ui, panel, panel.x + 16, panel.w - 32)

    def draw_menu(self, ui, panel, x, w):
        app = self.app
        y = self.header(panel, 'Middlegame')
        app.text('Guess the move', (x, y), 'mid_b')
        average, played = self.average
        if played:
            app.text(f'{average}% over the last {min(played, 10)}', (panel.right - 16, y + 3), 'small',
                     ui.MUTED, 'topright')
        y = self.paragraph('Play the winner of a strong game. Decide on a plan first, then your move.',
                           x, y + 28, w, color=ui.MUTED) + 8
        self.btn((x, y, w, 48), 'Random master game', 'random', kind='primary',
                 enabled=os.path.exists(MASTER_GAMES))
        y += 64
        app.text('Your books', (x, y), 'small_b', ui.MUTED)
        y += 24
        if self.files:
            items = [(os.path.basename(f)[:-4], '', 'file', f) for f in self.files]
            h = min(4, len(items)) * 34
            self.list_rows(ui, pygame.Rect(x, y, w, h), items, row_h=34)
            y += h + 14
        else:
            y = self.paragraph('Put PGN files in the books folder of this project and they appear here, '
                               'with their comments.', x, y, w, color=ui.MUTED) + 14
        app.text('Pawn structures: learn the plans, then play them', (x, y), 'small_b', ui.MUTED)
        y += 26
        half = (w - 12) // 2
        for i, s in enumerate(STRUCTURES):
            self.btn((x + (i % 2) * (half + 12), y + (i // 2) * 48, half, 40), s.name, 'structure', s.id,
                     font='small_b' if len(s.name) < 28 else 'small')

    def draw_games(self, ui, panel, x, w):
        y = self.header(panel, os.path.basename(self.path)[:-4], back='back')
        items = [(self.label(h), f"{h.get('Date', '')[:4]}  {h.get('Result', '')}", 'game', offset)
                 for offset, h in self.index(self.path)]
        if self.note:
            self.app.text(self.note, (x, y), 'small', RED)
            y += 26
        self.list_rows(ui, pygame.Rect(x, y, w, panel.bottom - 16 - y), items)

    def draw_guess(self, ui, panel, x, w):
        app, h = self.app, self.record.headers
        y = self.header(panel, 'Guess the move', back='back')
        y = self.paragraph(f"{self.label(h)}", x, y, w, 'mid_b', ui.TEXT)
        info = ', '.join(t for t in (h.get('Event', ''), h.get('Date', '')[:4], h.get('Opening', ''))
                         if t and '?' not in t)
        y = self.paragraph(info, x, y, w, color=ui.MUTED, max_lines=2) + 8
        if self.finished:
            score = 100 * self.points // self.possible if self.possible else 0
            text, color = f'Finished: {score}%', ui.GREEN
        elif self.pending:
            text, color = 'Comparing with the game...', ui.MUTED
        elif self.can_move():
            text, color = f'{self.side.capitalize()}: your move', ui.TEXT
        else:
            text, color = 'Playing the game moves...', ui.MUTED
        app.text(text, (x, y), 'h2', color)
        if self.possible:
            app.text(f'{self.points} / {self.possible}', (panel.right - 16, y + 4), 'mid_b', ui.MUTED, 'topright')
        y += 40
        if self.verdict:
            mark, color, text = self.verdict
            app.text(mark, (x, y), 'h2', color)
            y = max(y + 36, self.paragraph(text, x + 46, y + 4, w - 46) + 8)
        if self.comment:
            y = self.paragraph(self.comment, x, y, w, color=(200, 190, 160), max_lines=9) + 8
        bottom = panel.bottom - 124
        self.move_box(ui, pygame.Rect(x, y, w, max(40, bottom - 14 - y)), *self.first, mine=self.side)
        half = (w - 12) // 2
        if self.finished:
            self.btn((x, bottom, w, 50), 'Another game', 'random', kind='primary')
        else:
            self.btn((x, bottom, w, 50), "Show the game move (0 points)", 'skip', enabled=self.can_move())
        self.btn((x, bottom + 62, half, 42), 'Play the other side', 'other_side', font='small_b')
        self.btn((x + half + 12, bottom + 62, half, 42), 'Stop', 'back', font='small_b')

    def draw_structure(self, ui, panel, x, w):
        s = self.structure
        y = self.header(panel, s.name, back='back')
        for title, text in (('White', s.white), ('Black', s.black)):
            self.app.text(f'{title} wants', (x, y), 'mid_b')
            y = self.paragraph(text, x, y + 28, w, 'mid') + 16
        self.app.text('Reached by', (x, y), 'small_b', ui.MUTED)
        y = self.paragraph(s.moves, x, y + 22, w, color=ui.MUTED) + 16
        self.paragraph('Before you play, say your plan in one sentence. After the game, use '
                       '"Find mistakes" on the result card.', x, y, w, color=ui.MUTED)
        y = panel.bottom - 186
        half = (w - 12) // 2
        self.btn((x, y, half, 42), f"Level: {self.app.settings['difficulty'].capitalize()}", 'level', font='small_b')
        self.btn((x + half + 12, y, half, 42), 'Flip the board', 'flip', font='small_b')
        self.btn((x, y + 58, half, 60), 'Play White', 'play', 'white', kind='primary')
        self.btn((x + half + 12, y + 58, half, 60), 'Play Black', 'play', 'black', kind='primary')
