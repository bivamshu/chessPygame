"""Endgame trainer: play each position of the ladder against the engine.

With Stockfish the position is judged after every move, so a move that gives the
result away is caught at once. Without it the built-in bot defends, and only the
final result counts.
"""
import time

import chess
import pygame

from board import opponent
from endgames import ENDGAMES, STAGES
from piece import Queen, Rook
from training import Mode, RED, REPLY_DELAY

THINK = 0.35            # Stockfish seconds per move
WIN_MIN = 60            # a won position always scores above this (see tools/check_endgames.py)
DRAW_MIN = -300         # a drawn one never scores below this
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
HOLD_MOVES = 25         # own moves to survive when the goal is a draw


class EndgameMode(Mode):

    def __init__(self, app):
        super().__init__(app)
        self.stage = STAGES[0]
        self.endgame = None
        self.reply = self.best = None

    @property
    def engine(self):
        return self.app.modes['hub'].engine

    def open(self, value=None):
        self.playing = False
        self.app.bot.cancel()
        self.reply = self.best = None
        self.setup()
        self.results = self.app.modes['hub'].progress.endgame_results()

    # ---- flow ----

    def start(self, endgame):
        self.endgame = endgame
        self.stage = endgame.stage
        self.playing = True
        self.app.bot.cancel()
        self.setup(endgame.fen, endgame.side)
        board = self.app.board
        self.first = (board.fullmove_number, board.next_player == 'black')
        self.queens = self.count(endgame.side, Queen)
        self.moves = 0
        self.seen = set()            # positions the attacker has already steered for
        self.clean = True            # no slip, hint or take-back so far
        self.recorded = False
        self.outcome = None          # None | 'passed' | 'done' | 'failed' | 'slip'
        self.message = ('', None)
        self.reply = self.best = None
        self.think()

    def count(self, color, *kinds):
        return sum(1 for row in self.app.board.squares for sq in row
                   if sq.piece and sq.piece.color == color and (not kinds or isinstance(sq.piece, kinds)))

    def my_turn(self):
        return self.app.board.next_player == self.endgame.side

    def think(self):
        """Ask for the reply, or for the best move when it is the player's turn."""
        fen = self.app.board.fen()
        self.auto_at = time.time() + REPLY_DELAY
        if self.my_turn():
            self.best = self.engine.analyse(fen, THINK) if self.engine.available else None
        elif self.engine.available:
            # holding a draw: several lines, so the attacker can pick a testing one
            self.reply = self.engine.analyse(fen, THINK, multipv=4 if self.endgame.goal == 'draw' else 1)
        else:
            self.app.bot.start(self.app.board, self.app.board.next_player,
                               {'depth': 8, 'time_limit': 1.0, 'use_book': False})

    def can_move(self):
        return self.playing and self.outcome is None and self.my_turn() and self.idle()

    def record(self, passed):
        if not self.recorded:
            self.recorded = True
            self.app.modes['hub'].progress.record_endgame(self.endgame.id, passed)

    def finish(self, success, text):
        self.outcome = ('passed' if self.clean else 'done') if success else 'failed'
        self.record(success and self.clean)
        self.message = (text, None)

    def best_move(self):
        """The engine's move for the player's turn, or None while unknown."""
        if self.best is None or not self.best.done():
            return None
        lines = self.best.result()
        return lines[0].line[0] if lines and lines[0].line else None

    def play(self, piece, move, animate):
        self.app.game.selected = None
        self.app.apply_move(piece, move, animate)
        self.moves += 1
        if not self.check_over():
            self.think()

    def check_over(self):
        """Has the game ended, or is the goal reached?"""
        e, board = self.endgame, self.app.board
        result = board.game_result(board.next_player)
        if result:
            reason, winner = result
            if winner:
                self.finish(winner == e.side, 'Checkmate.')
            else:
                self.finish(e.goal == 'draw', f'Draw by {reason}.')
            return True
        if e.goal == 'draw' and self.moves >= HOLD_MOVES:
            self.finish(True, f'You held for {HOLD_MOVES} moves.')
            return True
        return False

    def trivially_won(self, score):
        """The rest is a basic mate, practised in the first stage."""
        if self.endgame.goal != 'win' or self.endgame.stage == STAGES[0]:
            return False
        side = self.endgame.side
        bare = self.count(opponent(side)) == 1 and self.count(side, Queen, Rook)
        return bare or (self.count(side, Queen) > self.queens and score is not None and score > 600)

    def testing(self, lines):
        """In a drawn position every move scores about 0.00 and the engine would repeat
        moves or give pieces away. Prefer new positions, then keeping material."""
        fen = self.app.board.fen()

        def value(line):
            board = chess.Board(fen)
            attacker = board.turn
            board.push_uci(line.line[0])
            new = board.epd() not in self.seen
            for uci in line.line[1:8]:
                board.push_uci(uci)
            material = sum(VALUES[p.piece_type] for p in board.piece_map().values() if p.color == attacker)
            return material >= self.material(fen), new, material
        good = [x for x in lines if x.line and x.cp >= lines[0].cp - 30]
        best = max(good, key=value)
        board = chess.Board(fen)
        board.push_uci(best.line[0])
        self.seen.add(board.epd())
        return best

    @staticmethod
    def material(fen):
        board = chess.Board(fen)
        return sum(VALUES[p.piece_type] for p in board.piece_map().values() if p.color == board.turn)

    def update(self):
        if not self.playing or self.outcome or not self.idle() or self.my_turn() \
                or time.time() < self.auto_at:
            return
        score = None
        if self.reply is not None:
            if not self.reply.done():
                return
            future, self.reply = self.reply, None
            lines = future.result()
            score = -lines[0].cp
            uci = (lines[0] if self.endgame.goal == 'win' else self.testing(lines)).line[0]
            if score < (WIN_MIN if self.endgame.goal == 'win' else DRAW_MIN):
                self.slip()
                return
        else:
            result = self.app.bot.poll()
            if result is None:
                return
            if not result.get('move'):
                self.outcome, self.message = 'failed', ('The bot stopped: ' + result.get('error', ''), RED)
                return
            (fr, fc), (tr, tc), promo = result['move']
            uci = f'{chr(97 + fc)}{8 - fr}{chr(97 + tc)}{8 - tr}' + \
                  {'queen': 'q', 'rook': 'r', 'bishop': 'b', 'knight': 'n'}.get(promo, '')
        self.make(uci)
        if self.check_over():
            return
        if self.trivially_won(score):
            self.finish(True, 'Winning: the rest is a basic mate.')
            return
        self.message = ('', None)
        self.think()

    def slip(self):
        self.clean = False
        self.record(False)
        self.outcome = 'slip'
        what = 'lets the win go' if self.endgame.goal == 'win' else 'loses'
        self.message = (f'{self.app.san_moves[-1]} {what}. Take it back and look again.', RED)

    def take_back(self):
        """Undo the slip."""
        board = self.app.board
        board.prev_turn()
        board.unmake_move()
        self.app.san_moves.pop()
        self.app.anim = None
        self.moves -= 1
        self.outcome = None
        self.message = ('Try another move, or use the hint.', None)

    def hint(self):
        uci = self.best_move()
        if uci and self.can_move():
            self.clean = False
            self.arrow(uci)
            self.message = ('Play the arrow. A hint means no pass this time.', None)

    # ---- input ----

    def action(self, name, value=None):
        if name == 'stage':
            self.stage, self.scroll = value, 0
        elif name == 'start':
            self.start(next(e for e in ENDGAMES if e.id == value))
        elif name == 'restart':
            self.start(self.endgame)
        elif name == 'back':
            self.open()
        elif name == 'takeback' and self.outcome == 'slip':
            self.take_back()
        elif name == 'hint':
            self.hint()
        elif name == 'next':
            i = ENDGAMES.index(self.endgame) if self.endgame else -1
            self.start(ENDGAMES[(i + 1) % len(ENDGAMES)])
        elif name == 'unsolved':
            self.start(next((e for e in ENDGAMES if not self.results.get(e.id, (0, 0))[1]), ENDGAMES[0]))

    def key(self, key, text=''):
        if key == pygame.K_ESCAPE:
            self.open() if self.playing else super().key(key)
        elif self.playing:
            if key == pygame.K_h:
                self.hint()
            elif key == pygame.K_r:
                self.start(self.endgame)
            elif key == pygame.K_u:
                self.action('takeback')

    # ---- drawing ----

    def draw_panel(self, ui, panel):
        x, w = panel.x + 16, panel.w - 32
        if self.playing:
            self.draw_play(ui, panel, x, w)
            return
        y = self.header(panel, 'Endgames')
        passed = sum(1 for e in ENDGAMES if self.results.get(e.id, (0, 0))[1])
        self.btn((x, y, w, 48), f'Next unsolved ({passed} of {len(ENDGAMES)} passed)', 'unsolved', kind='primary')
        y += 64
        third = (w - 24) // 3
        for i, stage in enumerate(STAGES):
            self.btn((x + (i % 3) * (third + 12), y + (i // 3) * 48, third, 38), stage, 'stage', stage,
                     kind='selected' if stage == self.stage else 'normal', font='small_b')
        y += 108
        items = []
        for e in (e for e in ENDGAMES if e.stage == self.stage):
            tries, wins = self.results.get(e.id, (0, 0))
            state = f'passed {wins} of {tries}' if wins else f'{tries} tried' if tries else 'new'
            items.append((e.title, f'{e.goal}   {state}', 'start', e.id, ui.GREEN if wins else ui.MUTED))
        self.list_rows(ui, pygame.Rect(x, y, w, 9 * 44), items, row_h=44)
        self.paragraph('A pass means reaching the goal without a slip or a hint. Come back to a '
                       'position on another day until it feels easy.', x, y + 9 * 44 + 14, w, color=ui.MUTED)

    def draw_play(self, ui, panel, x, w):
        e = self.endgame
        y = self.header(panel, e.title, back='back')
        goal = 'win' if e.goal == 'win' else 'hold the draw'
        head, color = {None: (f'{e.side.capitalize()}: {goal}', ui.TEXT), 'passed': ('Passed!', ui.GREEN),
                       'done': ('Done, with help', ui.TEXT), 'failed': ('Not this time', RED),
                       'slip': ('That was a slip', RED)}[self.outcome]
        self.app.text(head, (x, y), 'h2', color)
        y += 36
        text, color = self.message
        if not text:
            text = 'Your move.' if self.my_turn() else 'The defender is thinking...' \
                if e.goal == 'win' else 'The attacker is thinking...'
            if e.goal == 'draw':
                text += f'  Held {self.moves} of {HOLD_MOVES} moves.'
        y = self.paragraph(text, x, y, w, 'mid', color or ui.MUTED) + 10
        y = self.paragraph(e.lesson, x, y, w) + 14
        bottom = panel.bottom - 140
        self.move_box(ui, pygame.Rect(x, y, w, bottom - 14 - y), *self.first, mine=e.side)
        half = (w - 12) // 2
        if self.outcome == 'slip':
            self.btn((x, bottom, w, 56), 'Take back', 'takeback', kind='primary', font='h2')
        elif self.outcome:
            self.btn((x, bottom, w, 56), 'Next endgame', 'next', kind='primary', font='h2')
        else:
            self.btn((x, bottom, w, 56), 'Hint', 'hint', enabled=self.can_move() and self.best_move() is not None)
        self.btn((x, bottom + 70, half, 42), 'Start again', 'restart', font='small_b')
        self.btn((x + half + 12, bottom + 70, half, 42), 'All endgames', 'back', font='small_b')
