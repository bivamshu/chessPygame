import datetime
import os
import random
import sys
import time

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import pygame

from const import *
from game import Game
from bot_worker import BotProcess
from notation import san as to_san, move_from_coords, pgn, result_string
from piece import Pawn, Knight, Bishop, Rook, Queen, King

# Bot difficulty presets (bot v7)
DIFFICULTIES = {
    'easy':   {'depth': 2, 'time_limit': 1.0, 'randomness': 80, 'use_book': True},
    'medium': {'depth': 4, 'time_limit': 2.0, 'randomness': 15, 'use_book': True},
    'hard':   {'depth': 8, 'time_limit': 5.0, 'randomness': 0, 'use_book': True},
}
# Time controls: label -> (seconds per side, increment) or None
TIME_CONTROLS = {'none': None, '3+2': (180, 2), '5+0': (300, 0), '10+5': (600, 5)}

PANEL_BG = (38, 38, 38)
TEXT = (230, 230, 230)
MUTED = (150, 150, 150)
ACCENT = (95, 140, 75)
BUTTON = (70, 70, 70)
BUTTON_ON = (95, 140, 75)


class Main:

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, HEIGHT))
        pygame.display.set_caption('Chess')
        self.clock = pygame.time.Clock()
        self.fonts = {
            'title': pygame.font.SysFont('Arial', 44, bold=True),
            'big': pygame.font.SysFont('Arial', 30, bold=True),
            'mid': pygame.font.SysFont('Arial', 22),
            'small': pygame.font.SysFont('Arial', 18),
            'mono': pygame.font.SysFont('Consolas', 18),
            'clock': pygame.font.SysFont('Consolas', 32, bold=True),
        }
        self.settings = {'mode': 'bot', 'color': 'white', 'difficulty': 'medium', 'time': 'none'}
        self.state = 'home'          # 'home' | 'play'
        self.game = Game()
        self.bot = BotProcess()
        self.buttons = []            # [(rect, action)] rebuilt every frame
        self._new_game_state()

    # ==================================================================
    # game state
    # ==================================================================

    def _new_game_state(self):
        self.san_moves = []
        self.result_text = None      # e.g. 'Checkmate - White wins'
        self.result_code = '*'       # PGN result
        self.show_overlay = False
        self.pending_promotion = None  # (piece, (fr, fc), (tr, tc))
        self.promo_rects = []
        self.status = ''
        self.bot_failed = False
        self.last_bot_info = None
        tc = TIME_CONTROLS[self.settings['time']]
        self.clocks = {'white': tc[0], 'black': tc[0]} if tc else None
        self.increment = tc[1] if tc else 0
        self.last_tick = time.time()

    def start_game(self):
        self.bot.cancel()
        self.game.reset()
        self._new_game_state()
        s = self.settings
        if s['mode'] == 'bot':
            human = s['color'] if s['color'] != 'random' else random.choice(['white', 'black'])
            self.human_color = human
            self.bot_color = 'black' if human == 'white' else 'white'
        else:
            self.human_color = None
            self.bot_color = None
        self.game.flipped = (self.human_color == 'black')
        self.state = 'play'

    def is_bot_turn(self):
        return self.bot_color is not None and self.game.next_player == self.bot_color

    def human_can_move(self):
        return (self.result_text is None and not self.is_bot_turn()
                and self.pending_promotion is None)

    def end_game(self, text, code):
        self.result_text = text
        self.result_code = code
        self.show_overlay = True
        self.bot.cancel()
        self.game.selected = None
        if DEBUG:
            print(text)

    def do_move(self, piece, move):
        """Play a legal move on the real board, with notation, sound, clocks and result."""
        game, board = self.game, self.game.board
        mover = board.next_player
        self.san_moves.append(to_san(board, piece, move))
        captured = board.move(piece, move)
        game.play_sound(captured)
        game.next_turn()
        game.selected = None
        if self.clocks:
            self.clocks[mover] += self.increment
        if DEBUG:
            print('FEN:', board.fen())

        result = board.game_result(board.next_player)
        if result:
            reason, winner = result
            if winner:
                self.end_game(f'Checkmate - {winner.capitalize()} wins', result_string(winner))
            else:
                self.end_game(f'Draw - {reason}', '1/2-1/2')

    def undo(self):
        """Take back the last move (vs the bot: the bot's reply and your move)."""
        board = self.game.board
        if not board.move_history:
            return
        self.bot.cancel()
        # vs the bot on your turn: take back the bot's reply and your move;
        # while the bot is to move (thinking): take back your last move only
        plies = 2 if (self.bot_color and not self.is_bot_turn()) else 1
        for _ in range(plies):
            if not board.move_history:
                break
            board.prev_turn()
            board.unmake_move()
            if self.san_moves:
                self.san_moves.pop()
        self.result_text = None
        self.result_code = '*'
        self.show_overlay = False
        self.pending_promotion = None
        self.game.selected = None
        self.bot_failed = False
        self.status = 'Move taken back'

    def resign(self):
        if self.result_text:
            return
        loser = self.human_color or self.game.next_player
        winner = 'black' if loser == 'white' else 'white'
        self.end_game(f'{loser.capitalize()} resigns - {winner.capitalize()} wins', result_string(winner))

    def save_pgn(self):
        os.makedirs(GAMES_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        path = os.path.join(GAMES_DIR, f'game_{stamp}.pgn')
        names = {'white': 'Human', 'black': 'Human'}
        if self.bot_color:
            names[self.bot_color] = f"Bot v7 ({self.settings['difficulty']})"
        headers = {'White': names['white'], 'Black': names['black']}
        if self.result_text:
            headers['Termination'] = self.result_text
        with open(path, 'w', encoding='utf-8') as f:
            f.write(pgn(self.san_moves, headers, self.result_code))
        self.status = f'Saved {os.path.relpath(path)}'

    # ------------------------------------------------------------------
    # clocks and bot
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
                self.end_game(f'{winner.capitalize()} wins on time', result_string(winner))
            else:
                self.end_game('Draw - timeout vs insufficient material', '1/2-1/2')

    def has_mating_material(self, color):
        minors = 0
        for row in self.game.board.squares:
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
        return preset

    def update_bot(self):
        if self.state != 'play' or self.result_text or not self.is_bot_turn() or self.bot_failed:
            return
        if not self.bot.thinking:
            result = self.bot.poll()
            if result is None:
                self.bot.start(self.game.board, self.bot_color, self.bot_settings())
                return
            board = self.game.board
            if result.get('move'):
                (fr, fc), (tr, tc), promo = result['move']
                piece, move = move_from_coords(board, fr, fc, tr, tc, promo)
                if move is not None:
                    self.last_bot_info = result.get('info')
                    self.do_move(piece, move)
                    return
            self.bot_failed = True
            self.status = 'Bot error: ' + result.get('error', 'no move returned')

    # ==================================================================
    # input
    # ==================================================================

    def select_square(self, row, col):
        """Select the piece on (row, col) if it belongs to the side to move."""
        board = self.game.board
        piece = board.squares[row][col].piece
        if piece is not None and piece.color == board.next_player:
            board.calc_moves(piece, row, col)
            self.game.selected = (row, col)
            return piece
        self.game.selected = None
        return None

    def try_move(self, frm, to):
        """Move the piece on `frm` to `to` if legal. Returns True if a move was
        made or a promotion choice is pending."""
        board = self.game.board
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
        self.do_move(piece, candidates[0])
        return True

    def handle_board_down(self, pos):
        game = self.game
        if self.result_text:
            self.show_overlay = False
            return
        if self.pending_promotion:
            piece, frm, to = self.pending_promotion
            for rect, name in self.promo_rects:
                if rect.collidepoint(pos):
                    self.pending_promotion = None
                    _, move = move_from_coords(game.board, frm[0], frm[1], to[0], to[1], name)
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
            if self.try_move(game.selected, sq):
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

    def handle_key(self, event):
        ctrl = event.mod & pygame.KMOD_CTRL
        if event.key == pygame.K_t:
            self.game.change_theme()
        elif event.key == pygame.K_f:
            self.game.flipped = not self.game.flipped
        elif event.key == pygame.K_r:
            self.start_game()
        elif event.key == pygame.K_u or (ctrl and event.key == pygame.K_z):
            self.undo()
        elif event.key == pygame.K_s:
            self.save_pgn()
        elif event.key == pygame.K_ESCAPE:
            self.pending_promotion = None
            self.game.selected = None

    def run_action(self, action):
        kind, value = action
        if kind == 'set':
            key, val = value
            self.settings[key] = val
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
        elif kind == 'menu':
            self.bot.cancel()
            self.state = 'home'

    # ==================================================================
    # drawing
    # ==================================================================

    def button(self, rect, label, action, on=False, font='mid'):
        pygame.draw.rect(self.screen, BUTTON_ON if on else BUTTON, rect, border_radius=6)
        txt = self.fonts[font].render(label, True, TEXT)
        self.screen.blit(txt, txt.get_rect(center=rect.center))
        self.buttons.append((rect, action))

    def show_home_screen(self):
        screen, f = self.screen, self.fonts
        screen.fill((30, 30, 30))
        title = f['title'].render('Chess', True, TEXT)
        screen.blit(title, title.get_rect(center=(WINDOW_WIDTH // 2, 90)))

        rows = [
            ('Mode', 'mode', [('pvp', 'Player vs Player'), ('bot', 'Play vs Bot')]),
            ('Your colour', 'color', [('white', 'White'), ('black', 'Black'), ('random', 'Random')]),
            ('Difficulty', 'difficulty', [('easy', 'Easy'), ('medium', 'Medium'), ('hard', 'Hard')]),
            ('Time control', 'time', [('none', 'None'), ('3+2', '3+2'), ('5+0', '5+0'), ('10+5', '10+5')]),
        ]
        y = 180
        for label, key, options in rows:
            disabled = key in ('color', 'difficulty') and self.settings['mode'] != 'bot'
            lbl = f['mid'].render(label, True, MUTED if disabled else TEXT)
            screen.blit(lbl, (150, y + 12))
            x = 360
            for value, text in options:
                w = max(110, f['mid'].size(text)[0] + 30)
                rect = pygame.Rect(x, y, w, 48)
                if disabled:
                    pygame.draw.rect(screen, (50, 50, 50), rect, border_radius=6)
                    t = f['mid'].render(text, True, (90, 90, 90))
                    screen.blit(t, t.get_rect(center=rect.center))
                else:
                    self.button(rect, text, ('set', (key, value)), on=self.settings[key] == value)
                x += w + 12
            y += 80

        start = pygame.Rect(WINDOW_WIDTH // 2 - 120, y + 30, 240, 64)
        self.button(start, 'Start', ('start', None), on=True, font='big')
        help_lines = ['Drag or click to move  -  U / Ctrl+Z undo  -  F flip board',
                      'T theme  -  S save PGN  -  R restart  -  Esc cancel']
        for i, line in enumerate(help_lines):
            t = f['small'].render(line, True, MUTED)
            screen.blit(t, t.get_rect(center=(WINDOW_WIDTH // 2, HEIGHT - 60 + i * 24)))

    def show_game(self):
        game, screen = self.game, self.screen
        game.show_bg(screen)
        game.show_last_move(screen)
        game.show_check(screen)
        game.show_moves(screen)
        game.show_pieces(screen)
        game.show_hover(screen)
        if game.dragger.dragging:
            game.dragger.update_blit(screen)
        if self.pending_promotion:
            piece, frm, to = self.pending_promotion
            self.promo_rects = game.show_promotion_picker(screen, piece.color, *to)
        if self.result_text and self.show_overlay:
            self.show_result_overlay()
        self.show_panel()

    def show_result_overlay(self):
        overlay = pygame.Surface((BOARD_SIZE, BOARD_SIZE), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))
        title = self.fonts['big'].render(self.result_text, True, TEXT)
        hint = self.fonts['small'].render('Click the board to view the final position', True, MUTED)
        self.screen.blit(title, title.get_rect(center=(BOARD_SIZE // 2, BOARD_SIZE // 2 - 20)))
        self.screen.blit(hint, hint.get_rect(center=(BOARD_SIZE // 2, BOARD_SIZE // 2 + 25)))

    def fmt_clock(self, secs):
        secs = max(0, secs)
        if secs < 20:
            return f'{int(secs // 60)}:{secs % 60:04.1f}'
        return f'{int(secs // 60)}:{int(secs % 60):02d}'

    def show_panel(self):
        screen, f = self.screen, self.fonts
        x0 = BOARD_SIZE
        pygame.draw.rect(screen, PANEL_BG, (x0, 0, PANEL_WIDTH, HEIGHT))
        board = self.game.board
        captured, diff = self.game.captured_pieces()

        # top = side shown at the top of the board
        top = 'white' if self.game.flipped else 'black'
        bottom = 'black' if top == 'white' else 'white'

        def player_box(color, y):
            name = 'Bot' if color == self.bot_color else ('You' if self.bot_color else color.capitalize())
            active = board.next_player == color and not self.result_text
            pygame.draw.rect(screen, (60, 60, 60) if active else (48, 48, 48),
                             (x0 + 10, y, PANEL_WIDTH - 20, 84), border_radius=8)
            screen.blit(f['mid'].render(f'{name} ({color})', True, TEXT), (x0 + 20, y + 8))
            if self.clocks:
                t = f['clock'].render(self.fmt_clock(self.clocks[color]), True,
                                      TEXT if active else MUTED)
                screen.blit(t, t.get_rect(topright=(x0 + PANEL_WIDTH - 20, y + 6)))
            # pieces this player has captured = opponent's missing pieces
            opp = 'black' if color == 'white' else 'white'
            self.game.draw_captured(screen, x0 + 20, y + 44, opp, captured[opp])
            adv = diff if color == 'white' else -diff
            if adv > 0:
                screen.blit(f['small'].render(f'+{adv}', True, MUTED),
                            (x0 + PANEL_WIDTH - 50, y + 52))

        player_box(top, 10)
        player_box(bottom, HEIGHT - 94)

        # status line
        if self.result_text:
            status = self.result_text
        elif self.bot.thinking:
            status = 'Bot is thinking...'
        elif self.pending_promotion:
            status = 'Choose a promotion piece'
        else:
            status = f'{board.next_player.capitalize()} to move'
            if board.in_check(board.next_player):
                status += ' - check!'
        screen.blit(f['mid'].render(status, True, ACCENT if self.result_text else TEXT), (x0 + 20, 106))
        if self.status:
            screen.blit(f['small'].render(self.status[:34], True, MUTED), (x0 + 20, 134))
        if self.last_bot_info and DEBUG:
            i = self.last_bot_info
            screen.blit(f['small'].render(f"d{i['depth']} {i['score']} {i['nodes']}n", True, MUTED),
                        (x0 + 20, 156))

        # move list (most recent lines)
        lines = []
        for i in range(0, len(self.san_moves), 2):
            pair = self.san_moves[i:i + 2]
            lines.append(f'{i // 2 + 1:>3}. {pair[0]:<8} {pair[1] if len(pair) > 1 else ""}')
        top_y, line_h = 180, 22
        max_lines = (HEIGHT - 94 - 70 - top_y) // line_h
        for j, line in enumerate(lines[-max_lines:]):
            screen.blit(f['mono'].render(line, True, TEXT), (x0 + 24, top_y + j * line_h))

        # buttons
        labels = [('Undo', ('undo', None)), ('Flip', ('flip', None)), ('Save', ('save', None)),
                  ('Resign', ('resign', None)), ('Menu', ('menu', None))]
        w = (PANEL_WIDTH - 20 - 4 * 6) // 5
        for i, (label, action) in enumerate(labels):
            rect = pygame.Rect(x0 + 10 + i * (w + 6), HEIGHT - 94 - 50, w, 40)
            self.button(rect, label, action, font='small')

    # ==================================================================
    # main loop
    # ==================================================================

    def mainloop(self):
        try:
            while True:
                self.buttons = []
                self.screen.fill((30, 30, 30))
                if self.state == 'home':
                    self.show_home_screen()
                else:
                    self.update_clocks()
                    self.update_bot()
                    self.show_game()

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        hit = next((a for r, a in self.buttons if r.collidepoint(event.pos)), None)
                        if hit:
                            self.run_action(hit)
                        elif self.state == 'play' and event.pos[0] < BOARD_SIZE:
                            self.handle_board_down(event.pos)
                    elif self.state != 'play':
                        continue
                    elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                        self.handle_board_up(event.pos)
                    elif event.type == pygame.MOUSEMOTION:
                        sq = self.game.from_screen(*event.pos)
                        self.game.hovered_sqr = sq
                        if self.game.dragger.dragging:
                            self.game.dragger.update_mouse(event.pos)
                    elif event.type == pygame.KEYDOWN:
                        self.handle_key(event)

                pygame.display.update()
                self.clock.tick(60)
        finally:
            self.bot.shutdown()
            pygame.quit()


if __name__ == '__main__':
    Main().mainloop()
    sys.exit()
