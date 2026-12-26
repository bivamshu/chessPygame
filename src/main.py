"""Chess - main window.

Layout in the style of modern online chess sites: the board with a player bar
above and below it (avatar, name, captured pieces, clock), an evaluation bar on
the left, and a sidebar with the move list, review controls and game actions.

Run from the repo root:  python src/main.py
"""
import copy
import datetime
import math
import os
import random
import sys
import time

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import pygame

from const import DEBUG, GAMES_DIR
from game import Game, piece_image_path
from textures import load_scaled
from bot_worker import BotProcess
from training import Hub
from puzzle_mode import PuzzleMode
from opening_mode import OpeningMode
from endgame_mode import EndgameMode
from strategy_mode import StrategyMode
from review_mode import ReviewMode
from notation import san as to_san, move_from_coords, pgn, result_string
from piece import Pawn, Rook, Queen, King

# ----------------------------------------------------------------------
# layout
# ----------------------------------------------------------------------
SQ = 90
BOARD_PX = SQ * 8                       # 720
EVAL_X, EVAL_W = 22, 20
BOARD_X = EVAL_X + EVAL_W + 14          # 56
BAR_H = 48
TOP_BAR_Y = 12
BOARD_Y = TOP_BAR_Y + BAR_H + 8         # 68
BOTTOM_BAR_Y = BOARD_Y + BOARD_PX + 8   # 796
WIN_H = BOTTOM_BAR_Y + BAR_H + 12       # 856
SIDE_X = BOARD_X + BOARD_PX + 24        # 800
SIDE_W = 456
WIN_W = SIDE_X + SIDE_W + 24            # 1280

# ----------------------------------------------------------------------
# colours (dark UI)
# ----------------------------------------------------------------------
BG = (49, 46, 43)
PANEL = (38, 37, 34)
PANEL_2 = (33, 32, 30)
ROW_ALT = (43, 41, 38)
TEXT = (235, 235, 235)
MUTED = (155, 152, 148)
FAINT = (105, 102, 98)
GREEN = (129, 182, 76)
GREEN_DARK = (90, 140, 50)
BUTTON = (69, 67, 64)
BUTTON_HOVER = (84, 82, 78)
CLOCK_ON = (235, 235, 230)
CLOCK_OFF = (38, 36, 33)
CLOCK_LOW = (200, 60, 50)
HIGHLIGHT = (72, 70, 66)

# Bot difficulty presets (bot v8)
DIFFICULTIES = {
    'easy':   {'depth': 2, 'time_limit': 1.0, 'randomness': 80, 'use_book': True},
    'medium': {'depth': 4, 'time_limit': 2.0, 'randomness': 15, 'use_book': True},
    'hard':   {'depth': 8, 'time_limit': 5.0, 'randomness': 0, 'use_book': True},
    'max':    {'depth': 20, 'time_limit': 10.0, 'randomness': 0, 'use_book': True},
}
DIFFICULTY_TEXT = {
    'easy': ('Easy', 'Shallow search, plays loose moves'),
    'medium': ('Medium', 'Depth 4, about 2 s per move'),
    'hard': ('Hard', 'Up to 5 s per move'),
    'max': ('Max', 'Full strength, up to 10 s per move'),
}
# Time controls: key -> (seconds per side, increment) or None
TIME_CONTROLS = {'none': None, '1+0': (60, 0), '3+2': (180, 2), '5+0': (300, 0),
                 '10+0': (600, 0), '15+10': (900, 10), '10+5': (600, 5)}
TIME_TEXT = {'none': 'No limit', '1+0': '1 min', '3+2': '3 | 2', '5+0': '5 min',
             '10+0': '10 min', '15+10': '15 | 10', '10+5': '10 | 5'}
# short background search (bot v8) that drives the evaluation bar
ANALYSIS = {'depth': 6, 'time_limit': 0.5, 'randomness': 0, 'use_book': False}
MATE_SCORE = 1_000_000
ANIM_SECONDS = 0.12


class Main:

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption('Chess')
        self.clock = pygame.time.Clock()
        self.fonts = {
            'title': pygame.font.SysFont('Segoe UI', 34, bold=True),
            'h2': pygame.font.SysFont('Segoe UI', 22, bold=True),
            'mid': pygame.font.SysFont('Segoe UI', 19),
            'mid_b': pygame.font.SysFont('Segoe UI', 19, bold=True),
            'small': pygame.font.SysFont('Segoe UI', 15),
            'small_b': pygame.font.SysFont('Segoe UI', 15, bold=True),
            'move': pygame.font.SysFont('Segoe UI', 17, bold=True),
            'clock': pygame.font.SysFont('Consolas', 28, bold=True),
            'eval': pygame.font.SysFont('Segoe UI', 11, bold=True),
        }
        self.settings = {'mode': 'bot', 'color': 'white', 'difficulty': 'medium',
                         'time': 'none', 'eval_bar': True}
        self.state = 'home'          # 'home' | 'play' | 'train'
        self.game = Game(origin=(BOARD_X, BOARD_Y), sq=SQ)
        self.bot = BotProcess()
        self.analysis = BotProcess()
        self.modes = {'hub': Hub(self), 'puzzles': PuzzleMode(self), 'openings': OpeningMode(self),
                      'endgames': EndgameMode(self), 'strategy': StrategyMode(self),
                      'review': ReviewMode(self)}
        self.mode = self.modes['hub']    # the active training mode
        self.start_fen = self.start_color = None    # set when a game starts from a position
        self.buttons = []            # [(rect, action)] rebuilt every frame
        self.mouse = (0, 0)
        self.human_color = 'white'
        self.bot_color = 'black'
        self._new_game_state()

    # ==================================================================
    # game state
    # ==================================================================

    def _new_game_state(self):
        self.san_moves = []
        self.result_text = None      # e.g. 'Checkmate - White wins'
        self.result_code = '*'       # PGN result
        self.result_reason = ''      # e.g. 'by checkmate'
        self.result_winner = None
        self.show_overlay = False
        self.card_rect = None        # result card, while shown
        self.pending_promotion = None  # (piece, (fr, fc), (tr, tc))
        self.promo_rects = []
        self.status = ''
        self.bot_failed = False
        self.last_bot_info = None
        self.view_ply = None         # None = live position, else the ply shown in review
        self._view_cache = {}
        self.anim = None             # sliding piece after a bot or click move
        self.rc_start = None         # square where the right button went down
        self.eval_score = None       # centipawns from white's point of view
        self.eval_requested = -1     # ply the running analysis is for
        self.eval_color = 'white'
        tc = TIME_CONTROLS[self.settings['time']]
        self.clocks = {'white': tc[0], 'black': tc[0]} if tc else None
        self.increment = tc[1] if tc else 0
        # clock state at the start of every turn (index = plies played), so
        # undo can give back the time used
        self.clock_history = [dict(self.clocks)] if self.clocks else []
        self.last_tick = time.time()

    def open_mode(self, name, value=None):
        self.bot.cancel()
        self.analysis.cancel()
        self.state = 'train'
        self.mode = self.modes[name]
        self.mode.open(value)

    def start_game(self, fen=None, color=None):
        """A new game with the current settings. With `fen`, a game against the
        computer from that position, playing `color`."""
        self.start_fen, self.start_color = fen, color
        self.bot.cancel()
        self.analysis.cancel()
        self.game.reset()
        self._new_game_state()
        s = self.settings
        if fen:
            self.board.load_fen(fen)
        if s['mode'] == 'bot' or fen:
            human = color or s['color']
            if human == 'random':
                human = random.choice(['white', 'black'])
            self.human_color = human
            self.bot_color = 'black' if human == 'white' else 'white'
        else:
            self.human_color = None
            self.bot_color = None
        self.game.flipped = (self.human_color == 'black')
        self.state = 'play'

    @property
    def board(self):
        return self.game.board

    def plies(self):
        return len(self.board.move_history)

    def is_bot_turn(self):
        return self.bot_color is not None and self.game.next_player == self.bot_color

    def human_can_move(self):
        if self.state == 'train':
            return self.mode.can_move()
        return (self.result_text is None and not self.is_bot_turn()
                and self.pending_promotion is None and self.view_ply is None)

    def end_game(self, text, code, reason='', winner=None):
        self.result_text = text
        self.result_code = code
        self.result_reason = reason
        self.result_winner = winner
        self.show_overlay = True
        self.bot.cancel()
        self.game.selected = None
        if DEBUG:
            print(text)

    def apply_move(self, piece, move, animate=False):
        """Make a legal move on the real board, with notation, sound and animation."""
        game, board = self.game, self.board
        frm = (move.initial.row, move.initial.col)
        self.san_moves.append(to_san(board, piece, move))
        captured = board.move(piece, move)
        game.play_sound(captured)
        game.next_turn()
        game.selected = None
        game.marks.clear()
        game.arrows.clear()
        self._view_cache.clear()
        if animate:
            to = (move.final.row, move.final.col)
            self.anim = {'piece': board.squares[to[0]][to[1]].piece,
                         'from': game.square_center(*frm), 'to': game.square_center(*to),
                         'square': to, 'start': time.time()}
        if DEBUG:
            print('FEN:', board.fen())

    def do_move(self, piece, move, animate=False):
        """A move in the current mode: a training move, or a game move with clocks and result."""
        if self.state == 'train':
            self.mode.play(piece, move, animate)
            return
        board = self.board
        mover = board.next_player
        self.apply_move(piece, move, animate)
        if self.clocks:
            self.clocks[mover] += self.increment
            self.clock_history.append(dict(self.clocks))

        result = board.game_result(board.next_player)
        if result:
            reason, winner = result
            if winner:
                self.end_game(f'Checkmate - {winner.capitalize()} wins', result_string(winner),
                              'by checkmate', winner)
            else:
                self.end_game(f'Draw - {reason}', '1/2-1/2', f'by {reason}', None)

    def undo(self):
        """Take back the last move (vs the bot: the bot's reply and your move)."""
        board = self.board
        if not board.move_history:
            return
        self.bot.cancel()
        self.analysis.cancel()
        self.view_ply = None
        # vs the bot on your turn: take back the bot's reply and your move;
        # while the bot is to move (thinking): take back your last move only
        plies = 2 if (self.bot_color and not self.is_bot_turn()) else 1
        undone = 0
        for _ in range(plies):
            if not board.move_history:
                break
            board.prev_turn()
            board.unmake_move()
            undone += 1
            if self.san_moves:
                self.san_moves.pop()
        if self.clocks and undone:
            # restore both clocks to the start of the turn we return to
            del self.clock_history[len(self.clock_history) - undone:]
            self.clocks = dict(self.clock_history[-1])
            self.last_tick = time.time()
        self.result_text = None
        self.result_code = '*'
        self.result_reason = ''
        self.result_winner = None
        self.show_overlay = False
        self.pending_promotion = None
        self.game.selected = None
        self.bot_failed = False
        self.anim = None
        self._view_cache.clear()
        self.eval_requested = -1
        self.status = 'Move taken back'

    def resign(self):
        if self.result_text:
            return
        loser = self.human_color or self.game.next_player
        winner = 'black' if loser == 'white' else 'white'
        self.end_game(f'{loser.capitalize()} resigns - {winner.capitalize()} wins',
                      result_string(winner), f'{loser.capitalize()} resigned', winner)

    def game_pgn(self):
        names = {'white': 'Human', 'black': 'Human'}
        if self.bot_color:
            names[self.bot_color] = f"Bot v8 ({self.settings['difficulty']})"
        headers = {'White': names['white'], 'Black': names['black']}
        if self.result_text:
            headers['Termination'] = self.result_text
        start = self.start_fen.split() if self.start_fen else None
        return pgn(self.san_moves, headers, self.result_code, start_fen=self.start_fen,
                   start_fullmove=int(start[5]) if start else 1,
                   black_starts=bool(start) and start[1] == 'b')

    def save_pgn(self):
        os.makedirs(GAMES_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        path = os.path.join(GAMES_DIR, f'game_{stamp}.pgn')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(self.game_pgn())
        self.status = f'Saved {os.path.basename(path)}'

    # ------------------------------------------------------------------
    # review (move list navigation)
    # ------------------------------------------------------------------

    def view_board(self):
        """Board for the ply being reviewed (a copy), or the live board."""
        if self.view_ply is None:
            return self.board
        if self.view_ply not in self._view_cache:
            b = copy.deepcopy(self.board)
            for _ in range(self.plies() - self.view_ply):
                b.prev_turn()
                b.unmake_move()
            self._view_cache[self.view_ply] = b
        return self._view_cache[self.view_ply]

    def navigate(self, where):
        n = self.plies()
        current = n if self.view_ply is None else self.view_ply
        target = {'first': 0, 'prev': current - 1, 'next': current + 1, 'last': n}.get(where, where)
        target = max(0, min(n, target))
        self.view_ply = None if target == n else target
        self.game.selected = None
        self.pending_promotion = None

    # ------------------------------------------------------------------
    # clocks, bot and analysis
    # ------------------------------------------------------------------

    def update_clocks(self):
        now = time.time()
        dt, self.last_tick = now - self.last_tick, now
        if not self.clocks or self.result_text:
            return
        side = self.game.next_player
        self.clocks[side] -= dt
        if self.clocks[side] <= 0:
            self.clocks[side] = 0
            winner = 'black' if side == 'white' else 'white'
            if self.has_mating_material(winner):
                self.end_game(f'{winner.capitalize()} wins on time', result_string(winner),
                              'on time', winner)
            else:
                self.end_game('Draw - timeout vs insufficient material', '1/2-1/2',
                              'timeout vs insufficient material', None)

    def has_mating_material(self, color):
        minors = 0
        for row in self.board.squares:
            for sq in row:
                p = sq.piece
                if p is None or p.color != color or type(p) is King:
                    continue
                if type(p) in (Pawn, Rook, Queen):
                    return True
                minors += 1
        return minors >= 2

    def bot_settings(self):
        preset = dict(DIFFICULTIES[self.settings['difficulty']])
        if self.clocks:
            remaining = self.clocks[self.bot_color]
            budget = max(0.2, remaining / 30 + self.increment * 0.7)
            preset['time_limit'] = min(preset['time_limit'], budget)
            # unstable positions may overrun the target, but never by much
            preset['max_time'] = max(preset['time_limit'],
                                     min(preset['time_limit'] * 2.5, remaining / 10))
        return preset

    def update_bot(self):
        if self.state != 'play' or self.result_text or not self.is_bot_turn() or self.bot_failed:
            return
        if self.anim:
            return                       # let the last move finish sliding first
        if not self.bot.thinking:
            result = self.bot.poll()
            if result is None:
                self.bot.start(self.board, self.bot_color, self.bot_settings())
                return
            if result.get('move'):
                (fr, fc), (tr, tc), promo = result['move']
                piece, move = move_from_coords(self.board, fr, fc, tr, tc, promo)
                if move is not None:
                    self.last_bot_info = result.get('info')
                    self.do_move(piece, move, animate=True)
                    return
            self.bot_failed = True
            self.status = 'Bot error: ' + result.get('error', 'no move returned')

    def update_analysis(self):
        """Keep the evaluation bar up to date with a short background search
        (its own process, so it never slows the board or the bot's clock)."""
        if self.state != 'play' or not self.settings['eval_bar']:
            return
        if self.result_text:
            if self.result_winner:
                self.eval_score = MATE_SCORE if self.result_winner == 'white' else -MATE_SCORE
            elif self.result_code == '1/2-1/2':
                self.eval_score = 0
            return
        n = self.plies()
        if self.analysis.thinking:
            return
        result = self.analysis.poll()
        if result is not None and self.eval_requested == n and 'score' in result:
            score = result['score']        # side to move's point of view
            self.eval_score = score if self.eval_color == 'white' else -score
        if self.eval_requested != n:
            self.eval_requested = n
            self.eval_color = self.board.next_player
            self.analysis.start(self.board, self.eval_color, ANALYSIS)

    # ==================================================================
    # input
    # ==================================================================

    def select_square(self, row, col):
        """Select the piece on (row, col) if it belongs to the side to move."""
        board = self.board
        piece = board.squares[row][col].piece
        if piece is not None and piece.color == board.next_player:
            board.calc_moves(piece, row, col)
            self.game.selected = (row, col)
            return piece
        self.game.selected = None
        return None

    def try_move(self, frm, to, animate=False):
        """Move the piece on `frm` to `to` if legal. Returns True if a move was
        made or a promotion choice is pending."""
        board = self.board
        piece = board.squares[frm[0]][frm[1]].piece
        if piece is None:
            return False
        board.calc_moves(piece, frm[0], frm[1])
        candidates = [m for m in piece.moves if (m.final.row, m.final.col) == to]
        if not candidates:
            return False
        if any(m.promotion for m in candidates):
            self.pending_promotion = (piece, frm, to)
            return True
        self.do_move(piece, candidates[0], animate=animate)
        return True

    def handle_board_down(self, pos):
        game = self.game
        game.marks.clear()
        game.arrows.clear()
        if self.result_text and self.show_overlay:
            if self.card_rect is None or not self.card_rect.collidepoint(pos):
                self.show_overlay = False   # click beside the result card: close it
            return
        if self.view_ply is not None and self.state == 'play':
            self.navigate('last')           # reviewing: a board click returns to the game
            return
        if self.pending_promotion:
            piece, frm, to = self.pending_promotion
            for rect, name in self.promo_rects:
                if rect.collidepoint(pos):
                    self.pending_promotion = None
                    _, move = move_from_coords(self.board, frm[0], frm[1], to[0], to[1], name)
                    if move is not None:
                        self.do_move(piece, move)
                    return
            self.pending_promotion = None      # clicked elsewhere: cancel
            return
        if not self.human_can_move():
            return
        sq = game.from_screen(*pos)
        if sq is None:
            return
        if game.selected and sq != game.selected:
            if self.try_move(game.selected, sq, animate=True):
                return
        piece = self.select_square(*sq)
        if piece is not None:
            game.dragger.update_mouse(pos)
            game.dragger.initial_row, game.dragger.initial_col = sq
            game.dragger.drag_piece(piece)

    def handle_board_up(self, pos):
        game, dragger = self.game, self.game.dragger
        if not dragger.dragging:
            return
        frm = (dragger.initial_row, dragger.initial_col)
        dragger.undrag_piece()
        to = game.from_screen(*pos)
        if to is None or to == frm:
            return                      # click (keep selection) or dropped off the board
        if not self.try_move(frm, to):
            game.selected = None

    def handle_right(self, event):
        """Right-click a square to mark it; right-drag to draw an arrow.
        Doing the same again removes it."""
        sq = self.game.from_screen(*event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.rc_start = sq
            return
        start, self.rc_start = self.rc_start, None
        if sq is None or start is None:
            return
        target, item = (self.game.marks, sq) if sq == start else (self.game.arrows, (start, sq))
        if item in target:
            target.discard(item)
        else:
            target.add(item)

    def handle_key(self, event):
        ctrl = event.mod & pygame.KMOD_CTRL
        if event.key == pygame.K_t:
            self.game.change_theme()
        elif event.key == pygame.K_f:
            self.game.flipped = not self.game.flipped
        elif event.key == pygame.K_r:
            self.start_game(self.start_fen, self.start_color)
        elif event.key == pygame.K_u or (ctrl and event.key == pygame.K_z):
            self.undo()
        elif event.key == pygame.K_s:
            self.save_pgn()
        elif event.key == pygame.K_e:
            self.settings['eval_bar'] = not self.settings['eval_bar']
        elif event.key == pygame.K_LEFT:
            self.navigate('prev')
        elif event.key == pygame.K_RIGHT:
            self.navigate('next')
        elif event.key in (pygame.K_HOME, pygame.K_UP):
            self.navigate('first')
        elif event.key in (pygame.K_END, pygame.K_DOWN):
            self.navigate('last')
        elif event.key == pygame.K_ESCAPE:
            self.pending_promotion = None
            self.game.selected = None
            self.show_overlay = False

    def run_action(self, action):
        kind, value = action
        if kind == 'set':
            key, val = value
            self.settings[key] = val
        elif kind == 'toggle':
            self.settings[value] = not self.settings[value]
        elif kind == 'start':
            self.start_game()
        elif kind == 'undo':
            self.undo()
        elif kind == 'flip':
            self.game.flipped = not self.game.flipped
        elif kind == 'save':
            self.save_pgn()
        elif kind == 'resign':
            self.resign()
        elif kind == 'nav':
            self.navigate(value)
        elif kind == 'review':
            self.show_overlay = False
        elif kind == 'rematch':
            self.start_game(self.start_fen, self.start_color)
        elif kind == 'open':
            self.open_mode(value)
        elif kind == 'analyse':
            self.open_mode('review', self.game_pgn())
        elif kind == 'mode':
            self.mode.action(*value)
        elif kind == 'menu':
            self.bot.cancel()
            self.analysis.cancel()
            if self.state == 'train':
                self.mode.setup()        # don't leave a training position on the home screen
            self.state = 'home'

    # ==================================================================
    # drawing helpers
    # ==================================================================

    def text(self, s, pos, font='mid', color=TEXT, anchor='topleft'):
        surf = self.fonts[font].render(str(s), True, color)
        rect = surf.get_rect(**{anchor: pos})
        self.screen.blit(surf, rect)
        return rect

    def button(self, rect, label, action, kind='normal', font='mid_b', enabled=True):
        """Rounded button with a darker 'ledge' underneath. `label` is a string
        or a callback that draws the content into the rect."""
        hover = rect.collidepoint(self.mouse) and enabled
        if kind == 'primary':
            color, shadow = ((150, 200, 95) if hover else GREEN), GREEN_DARK
        elif kind == 'selected':
            color, shadow = (75, 96, 56), GREEN
        elif kind == 'flat':
            color, shadow = (HIGHLIGHT if hover else PANEL), None
        else:
            color, shadow = (BUTTON_HOVER if hover else BUTTON), (50, 48, 46)
        if not enabled:
            color, shadow = (52, 50, 47), None
        if shadow:
            pygame.draw.rect(self.screen, shadow, rect.move(0, 3), border_radius=8)
        pygame.draw.rect(self.screen, color, rect, border_radius=8)
        if kind == 'selected':
            pygame.draw.rect(self.screen, GREEN, rect, 2, border_radius=8)
        if isinstance(label, str):
            fg = FAINT if not enabled else (20, 20, 20) if kind == 'primary' else TEXT
            self.text(label, rect.center, font, fg, 'center')
        else:
            label(rect)
        if enabled:
            self.buttons.append((rect, action))

    def icon_button(self, rect, glyph, action, enabled=True):
        """Navigation button with a drawn |< < > >| glyph."""
        def draw(r):
            c = TEXT if enabled else FAINT
            cx, cy = r.center
            w = 7
            if glyph in ('prev', 'first'):
                pygame.draw.polygon(self.screen, c, [(cx + w - 2, cy - w), (cx + w - 2, cy + w), (cx - w + 2, cy)])
                if glyph == 'first':
                    pygame.draw.rect(self.screen, c, (cx - w - 2, cy - w, 3, 2 * w))
            else:
                pygame.draw.polygon(self.screen, c, [(cx - w + 2, cy - w), (cx - w + 2, cy + w), (cx + w - 2, cy)])
                if glyph == 'last':
                    pygame.draw.rect(self.screen, c, (cx + w, cy - w, 3, 2 * w))
        self.button(rect, draw, action, enabled=enabled)

    @staticmethod
    def fmt_clock(secs):
        secs = max(0, secs)
        if secs < 20:
            return f'{int(secs // 60)}:{secs % 60:04.1f}'
        if secs >= 3600:
            return f'{int(secs // 3600)}:{int(secs % 3600 // 60):02d}:{int(secs % 60):02d}'
        return f'{int(secs // 60)}:{int(secs % 60):02d}'

    # ==================================================================
    # board area: player bars, eval bar, board, result card
    # ==================================================================

    def player_name(self, color, preview):
        if preview:
            if self.settings['mode'] != 'bot':
                return color.capitalize(), ''
            me = self.settings['color'] if self.settings['color'] != 'random' else 'white'
            if color == me:
                return 'You', ''
            return 'Computer', DIFFICULTY_TEXT[self.settings['difficulty']][0]
        if self.bot_color == color:
            return 'Computer', DIFFICULTY_TEXT[self.settings['difficulty']][0]
        if self.bot_color:
            return 'You', ''
        return color.capitalize(), ''

    def draw_player_bar(self, color, y, board, captured, diff, preview=False):
        screen = self.screen
        x = BOARD_X
        # avatar: the side's king on a contrasting tile
        avatar = pygame.Rect(x, y + 2, 44, 44)
        pygame.draw.rect(screen, (230, 230, 225) if color == 'black' else (70, 68, 64),
                         avatar, border_radius=6)
        img = load_scaled(piece_image_path(color, 'king'), 38)
        screen.blit(img, img.get_rect(center=avatar.center))

        name, sub = self.player_name(color, preview)
        name_rect = self.text(name, (x + 56, y + 1), 'mid_b')
        right = name_rect.right
        if sub:
            right = self.text(f'({sub})', (right + 6, y + 4), 'small', MUTED).right
        if not preview and self.bot_color == color and self.bot.thinking:
            dots = '.' * (int(time.time() * 3) % 4)
            self.text(f'thinking{dots}', (right + 10, y + 4), 'small', MUTED)

        # pieces this side has captured (the opponent's) and the material lead
        opp = 'black' if color == 'white' else 'white'
        end = self.game.draw_captured(screen, x + 56, y + 26, opp, captured[opp], size=20)
        lead = diff if color == 'white' else -diff
        if lead > 0:
            self.text(f'+{lead}', (end + 6, y + 27), 'small', MUTED)

        if self.clocks and not preview:
            active = board.next_player == color and not self.result_text and self.view_ply is None
            secs = self.clocks[color]
            box = pygame.Rect(BOARD_X + BOARD_PX - 150, y + 2, 150, 44)
            if active:
                bg = CLOCK_LOW if secs < 20 else CLOCK_ON
                fg = (255, 255, 255) if secs < 20 else (30, 30, 30)
            else:
                bg, fg = CLOCK_OFF, MUTED
            pygame.draw.rect(screen, bg, box, border_radius=6)
            self.text(self.fmt_clock(secs), (box.right - 14, box.centery), 'clock', fg, 'midright')

    def draw_eval_bar(self, preview=False):
        rect = pygame.Rect(EVAL_X, BOARD_Y, EVAL_W, BOARD_PX)
        pygame.draw.rect(self.screen, (64, 61, 57), rect, border_radius=4)
        score = 0 if (preview or self.eval_score is None) else self.eval_score
        mate = abs(score) >= MATE_SCORE - 1000
        if mate:
            white_frac = 1.0 if score > 0 else 0.0
        else:
            white_frac = min(max(0.5 + 0.5 * math.tanh(score / 600), 0.03), 0.97)
        white_h = int(BOARD_PX * white_frac)
        # white's share grows from the edge white sits on
        if not self.game.flipped:
            wrect = pygame.Rect(EVAL_X, BOARD_Y + BOARD_PX - white_h, EVAL_W, white_h)
        else:
            wrect = pygame.Rect(EVAL_X, BOARD_Y, EVAL_W, white_h)
        if white_h:
            pygame.draw.rect(self.screen, (240, 240, 236), wrect, border_radius=4)
        mid = BOARD_Y + BOARD_PX // 2
        pygame.draw.line(self.screen, (150, 140, 120), (EVAL_X, mid), (EVAL_X + EVAL_W, mid), 1)
        if preview or self.eval_score is None:
            return
        if self.result_text:
            label = {'1-0': '1-0', '0-1': '0-1'}.get(self.result_code, '½')
        elif mate:
            label = f'M{(MATE_SCORE - abs(score) + 1) // 2}'
        else:
            label = f'{abs(score) / 100:.1f}'
        white_ahead = score >= 0
        at_bottom = white_ahead != self.game.flipped
        y = BOARD_Y + BOARD_PX - 16 if at_bottom else BOARD_Y + 4
        color = (40, 40, 40) if white_ahead else (235, 235, 235)
        self.text(label, (EVAL_X + EVAL_W // 2, y), 'eval', color, 'midtop')

    def draw_board_area(self, preview=False):
        game = self.game
        board = self.view_board() if not preview else game.board
        captured, diff = game.captured_pieces(board)
        top = 'white' if game.flipped else 'black'
        bottom = 'black' if top == 'white' else 'white'
        self.draw_player_bar(top, TOP_BAR_Y, board, captured, diff, preview)
        self.draw_player_bar(bottom, BOTTOM_BAR_Y, board, captured, diff, preview)
        if self.settings['eval_bar']:
            self.draw_eval_bar(preview)
        self.draw_board(preview)

    def draw_board(self, preview=False):
        """The board itself with animation, dragged piece, promotion picker and result card."""
        game = self.game
        board = self.view_board() if not preview else game.board
        # animation: hide the moving piece on its square and draw it sliding
        anim = self.anim
        if anim and time.time() - anim['start'] >= ANIM_SECONDS:
            anim = self.anim = None
        reviewing = self.view_ply is not None
        game.hidden = anim['square'] if (anim and not reviewing) else None
        if reviewing:
            game.draw_board(self.screen, board=board, last_move=board.last_move, show_moves=False)
        else:
            game.draw_board(self.screen)
        game.hidden = None
        if anim and not reviewing:
            t = min(1.0, (time.time() - anim['start']) / ANIM_SECONDS)
            t = 1 - (1 - t) ** 3            # ease-out
            (x1, y1), (x2, y2) = anim['from'], anim['to']
            img = game.piece_image(anim['piece'])
            self.screen.blit(img, img.get_rect(center=(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)))
        game.show_dragged(self.screen)

        if reviewing and self.state == 'play':
            tag = self.fonts['small_b'].render(
                f'Reviewing move {self.view_ply}/{self.plies()} - click the board to return',
                True, (30, 30, 30))
            r = tag.get_rect(midtop=(BOARD_X + BOARD_PX // 2, BOARD_Y + 8))
            pygame.draw.rect(self.screen, (240, 200, 80), r.inflate(16, 8), border_radius=6)
            self.screen.blit(tag, r)
        if self.pending_promotion and not preview:
            piece, frm, to = self.pending_promotion
            self.promo_rects = game.show_promotion_picker(self.screen, piece.color, *to)
        self.card_rect = None
        if self.result_text and self.show_overlay and not preview:
            self.draw_result_card()

    def draw_result_card(self):
        screen = self.screen
        card = pygame.Rect(0, 0, 340, 300)
        card.center = (BOARD_X + BOARD_PX // 2, BOARD_Y + BOARD_PX // 2)
        self.card_rect = card
        shade = pygame.Surface((BOARD_PX, BOARD_PX), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 90))
        screen.blit(shade, (BOARD_X, BOARD_Y))
        pygame.draw.rect(screen, (20, 19, 18), card.move(0, 6), border_radius=12)
        pygame.draw.rect(screen, PANEL, card, border_radius=12)

        winner = self.result_winner
        if winner is None:
            title, band = 'Draw', (110, 108, 104)
        elif self.human_color:
            won = winner == self.human_color
            title, band = ('You Won!', GREEN_DARK) if won else ('You Lost', (130, 62, 55))
        else:
            title, band = f'{winner.capitalize()} Won', GREEN_DARK
        header = pygame.Rect(card.x, card.y, card.w, 92)
        pygame.draw.rect(screen, band, header, border_top_left_radius=12, border_top_right_radius=12)
        self.text(title, (card.centerx, card.y + 16), 'title', (255, 255, 255), 'midtop')
        self.text(self.result_reason, (card.centerx, card.y + 62), 'small', (235, 235, 235), 'midtop')
        self.button(pygame.Rect(card.right - 34, card.y + 8, 26, 26), 'x', ('review', None),
                    kind='flat', font='mid_b')

        y = card.y + 116
        self.button(pygame.Rect(card.x + 24, y, card.w - 48, 50), 'Rematch', ('rematch', None),
                    kind='primary', font='h2')
        y += 66
        half = (card.w - 48 - 12) // 2
        self.button(pygame.Rect(card.x + 24, y, half, 44), 'New Game', ('menu', None))
        self.button(pygame.Rect(card.x + 36 + half, y, half, 44), 'Review', ('review', None))
        y += 56
        self.button(pygame.Rect(card.x + 24, y, half, 36), 'Save PGN', ('save', None),
                    kind='flat', font='small_b')
        self.button(pygame.Rect(card.x + 36 + half, y, half, 36), 'Find mistakes', ('analyse', None),
                    kind='flat', font='small_b', enabled=bool(self.san_moves))

    # ==================================================================
    # screens
    # ==================================================================

    def draw_home(self):
        s = self.settings
        self.screen.fill(BG)
        # the preview board faces the player as it will in the game
        self.game.flipped = s['mode'] == 'bot' and s['color'] == 'black'
        self.draw_board_area(preview=True)
        panel = pygame.Rect(SIDE_X, TOP_BAR_Y, SIDE_W, WIN_H - 2 * TOP_BAR_Y)
        pygame.draw.rect(self.screen, PANEL, panel, border_radius=10)
        x, w = SIDE_X + 24, SIDE_W - 48
        self.text('Play Chess', (SIDE_X + SIDE_W // 2, panel.y + 22), 'title', TEXT, 'midtop')

        y = panel.y + 84
        third = (w - 24) // 3
        for i, (mode, label) in enumerate((('bot', 'vs Computer'), ('pvp', 'vs Friend'))):
            self.button(pygame.Rect(x + i * (third + 12), y, third, 48), label, ('set', ('mode', mode)),
                        kind='selected' if s['mode'] == mode else 'normal')
        self.button(pygame.Rect(x + 2 * (third + 12), y, third, 48), 'Training', ('open', 'hub'))
        y += 70

        if s['mode'] == 'bot':
            self.text('Computer level', (x, y), 'small_b', MUTED)
            y += 24
            for key in ('easy', 'medium', 'hard', 'max'):
                name, desc = DIFFICULTY_TEXT[key]

                def label(r, name=name, desc=desc):
                    self.text(name, (r.x + 16, r.centery), 'mid_b', TEXT, 'midleft')
                    self.text(desc, (r.right - 14, r.centery), 'small', MUTED, 'midright')
                self.button(pygame.Rect(x, y, w, 44), label, ('set', ('difficulty', key)),
                            kind='selected' if s['difficulty'] == key else 'normal')
                y += 52
            y += 6
            self.text('I play as', (x, y), 'small_b', MUTED)
            y += 24
            third = (w - 24) // 3
            for i, (key, text) in enumerate((('white', 'White'), ('random', 'Random'), ('black', 'Black'))):
                def label(r, key=key, text=text):
                    if key == 'random':
                        for dx, c in ((24, 'white'), (40, 'black')):
                            img = load_scaled(piece_image_path(c, 'king'), 30)
                            self.screen.blit(img, img.get_rect(center=(r.x + dx, r.centery)))
                        self.text(text, (r.x + 60, r.centery), 'small_b', TEXT, 'midleft')
                    else:
                        img = load_scaled(piece_image_path(key, 'king'), 32)
                        self.screen.blit(img, img.get_rect(center=(r.x + 28, r.centery)))
                        self.text(text, (r.x + 52, r.centery), 'small_b', TEXT, 'midleft')
                self.button(pygame.Rect(x + i * (third + 12), y, third, 52), label,
                            ('set', ('color', key)), kind='selected' if s['color'] == key else 'normal')
            y += 74
        else:
            self.text('Two players take turns on this device.', (x, y), 'small', MUTED)
            y += 40

        self.text('Time control', (x, y), 'small_b', MUTED)
        y += 24
        third = (w - 24) // 3
        for i, key in enumerate(('none', '1+0', '3+2', '5+0', '10+0', '15+10')):
            rect = pygame.Rect(x + (i % 3) * (third + 12), y + (i // 3) * 52, third, 42)
            self.button(rect, TIME_TEXT[key], ('set', ('time', key)),
                        kind='selected' if s['time'] == key else 'normal')
        y += 116

        box = pygame.Rect(x, y, 22, 22)
        pygame.draw.rect(self.screen, BUTTON, box, border_radius=4)
        if s['eval_bar']:
            pygame.draw.lines(self.screen, GREEN, False, [(x + 5, y + 11), (x + 10, y + 16), (x + 18, y + 6)], 3)
        self.buttons.append((pygame.Rect(x, y, w, 24), ('toggle', 'eval_bar')))
        self.text('Show evaluation bar', (x + 34, y), 'mid')

        self.text('Drag or click to move  -  right-click: marks and arrows',
                  (SIDE_X + SIDE_W // 2, panel.bottom - 132), 'small', FAINT, 'midtop')
        self.text('Arrow keys review  -  U undo  -  F flip  -  T theme  -  E eval bar',
                  (SIDE_X + SIDE_W // 2, panel.bottom - 112), 'small', FAINT, 'midtop')
        self.button(pygame.Rect(x, panel.bottom - 88, w, 68), 'Play', ('start', None),
                    kind='primary', font='title')

    def draw_play(self):
        self.screen.fill(BG)
        self.draw_board_area()
        self.draw_sidebar()

    def draw_sidebar(self):
        screen = self.screen
        panel = pygame.Rect(SIDE_X, TOP_BAR_Y, SIDE_W, WIN_H - 2 * TOP_BAR_Y)
        pygame.draw.rect(screen, PANEL, panel, border_radius=10)
        x, w = SIDE_X + 16, SIDE_W - 32

        # header
        if self.bot_color:
            title = f"vs Computer - {DIFFICULTY_TEXT[self.settings['difficulty']][0]}"
        else:
            title = 'vs Friend'
        tc = self.settings['time']
        self.text(title, (x, panel.y + 14), 'h2')
        self.text(TIME_TEXT.get(tc, tc), (panel.right - 16, panel.y + 18), 'small_b', MUTED, 'topright')

        # status line
        board = self.board
        if self.result_text:
            status, color = self.result_text, GREEN
        elif self.pending_promotion:
            status, color = 'Choose a promotion piece', TEXT
        elif self.is_bot_turn():
            status, color = 'Computer is thinking...', MUTED
        else:
            who = 'Your move' if self.bot_color else f'{board.next_player.capitalize()} to move'
            status, color = who + (' - check!' if board.in_check(board.next_player) else ''), TEXT
        self.text(status, (x, panel.y + 50), 'mid', color)

        # move list; click a move to review that position
        list_top = panel.y + 86
        list_bottom = panel.bottom - 170
        pygame.draw.rect(screen, PANEL_2, (x, list_top, w, list_bottom - list_top), border_radius=6)
        row_h = 30
        rows = (len(self.san_moves) + 1) // 2
        visible = (list_bottom - list_top - 8) // row_h
        current = self.plies() if self.view_ply is None else self.view_ply
        cur_row = (current - 1) // 2 if current else 0
        first = max(0, min(rows - visible, cur_row - visible + 3)) if rows > visible else 0
        for i in range(first, min(rows, first + visible)):
            y = list_top + 4 + (i - first) * row_h
            if i % 2:
                pygame.draw.rect(screen, ROW_ALT, (x, y, w, row_h))
            self.text(f'{i + 1}.', (x + 14, y + row_h // 2), 'mid', FAINT, 'midleft')
            for j in range(2):
                ply = i * 2 + j + 1
                if ply > len(self.san_moves):
                    break
                cell = pygame.Rect(x + 62 + j * 150, y + 3, 130, row_h - 6)
                is_current = ply == current
                if is_current:
                    pygame.draw.rect(screen, HIGHLIGHT, cell, border_radius=4)
                self.text(self.san_moves[ply - 1], (cell.x + 10, cell.centery), 'move',
                          TEXT if is_current else (205, 205, 200), 'midleft')
                self.buttons.append((cell, ('nav', ply)))
        if not self.san_moves:
            self.text('Moves will appear here', (x + w // 2, list_top + 30), 'small', FAINT, 'midtop')

        # review navigation
        y = list_bottom + 12
        bw = (w - 3 * 8) // 4
        for i, glyph in enumerate(('first', 'prev', 'next', 'last')):
            enabled = (current > 0) if glyph in ('first', 'prev') else (self.view_ply is not None)
            self.icon_button(pygame.Rect(x + i * (bw + 8), y, bw, 40), glyph, ('nav', glyph), enabled)

        # actions
        y += 56
        actions = [('Undo', ('undo', None), bool(self.board.move_history)),
                   ('Flip', ('flip', None), True),
                   ('Resign', ('resign', None), self.result_text is None),
                   ('Save', ('save', None), True),
                   ('New', ('menu', None), True)]
        bw = (w - 4 * 8) // 5
        for i, (label, action, enabled) in enumerate(actions):
            self.button(pygame.Rect(x + i * (bw + 8), y, bw, 42), label, action,
                        font='small_b', enabled=enabled)
        if self.status:
            self.text(self.status, (x, y + 54), 'small', MUTED)
        if DEBUG and self.last_bot_info:
            i = self.last_bot_info
            self.text(f"d{i.get('depth')} {i.get('score')} {i.get('nodes')}n",
                      (panel.right - 16, y + 54), 'small', FAINT, 'topright')

    # ==================================================================
    # main loop
    # ==================================================================

    def frame(self):
        self.buttons = []
        self.mouse = pygame.mouse.get_pos()
        if self.state == 'home':
            self.draw_home()
        elif self.state == 'train':
            self.mode.update()
            self.mode.draw(sys.modules[__name__])
        else:
            self.update_clocks()
            self.update_bot()
            self.update_analysis()
            self.draw_play()

    def mainloop(self):
        try:
            while True:
                self.frame()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        # buttons drawn last (e.g. on the result card) win
                        hit = next((a for r, a in reversed(self.buttons) if r.collidepoint(event.pos)), None)
                        if hit:
                            self.run_action(hit)
                        elif self.state != 'home' and self.game.from_screen(*event.pos):
                            self.handle_board_down(event.pos)
                    elif self.state == 'home':
                        continue
                    elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 3:
                        self.handle_right(event)
                    elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                        self.handle_board_up(event.pos)
                    elif event.type == pygame.MOUSEWHEEL:
                        if self.state == 'train':
                            self.mode.wheel(event.y)
                    elif event.type == pygame.MOUSEMOTION:
                        self.game.hovered_sqr = self.game.from_screen(*event.pos)
                        if self.game.dragger.dragging:
                            self.game.dragger.update_mouse(event.pos)
                    elif event.type == pygame.KEYDOWN:
                        if self.state == 'train':
                            self.mode.key(event.key, event.unicode)
                        else:
                            self.handle_key(event)
                pygame.display.update()
                self.clock.tick(60)
        finally:
            self.bot.shutdown()
            self.analysis.shutdown()
            for mode in self.modes.values():
                mode.close()
            pygame.quit()


if __name__ == '__main__':
    Main().mainloop()
    sys.exit()
