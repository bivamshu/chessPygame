import copy
import sys
import threading

import pygame

from const import *
from game import Game
from square import Square
from move import Move

BOT_COLOR = 'black'
BOT_DEPTH = 3


class BotWorker:
    """Runs the bot's search on a background thread so the window stays responsive.

    The search works on a deep copy of the board, so the board being drawn is
    never touched mid-search. The result is returned as board coordinates.
    """

    def __init__(self):
        self.thread = None
        self.result = None      # ((from_row, from_col), (to_row, to_col)) or 'none'
        self.generation = 0     # bumped on reset so stale results are discarded

    @property
    def thinking(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, board, color, depth):
        from v6 import IntelligentBot
        board_copy = copy.deepcopy(board)
        generation = self.generation
        self.result = None

        def run():
            piece, move = IntelligentBot(board_copy, depth=depth).select_move(color)
            if generation != self.generation:
                return
            if move is None:
                self.result = 'none'
            else:
                self.result = ((move.initial.row, move.initial.col),
                               (move.final.row, move.final.col))

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def take_result(self):
        result, self.result = self.result, None
        return result

    def cancel(self):
        self.generation += 1
        self.result = None


class Main:

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption('Chess')
        self.clock = pygame.time.Clock()
        self.game_state = 'home'   # 'home' | 'pvp' | 'bot'
        self.game = Game()
        self.bot = BotWorker()
        self.result_text = None    # set when the game is over

    # ------------------------------------------------------------------
    # screens
    # ------------------------------------------------------------------

    def show_home_screen(self):
        self.screen.fill((30, 30, 30))
        font = pygame.font.SysFont('Arial', 36)

        pvp_rect = pygame.Rect(WIDTH // 2 - 150, HEIGHT // 2 - 90, 300, 70)
        pygame.draw.rect(self.screen, (100, 100, 100), pvp_rect)
        pvp_text = font.render('Player vs Player', True, (255, 255, 255))
        self.screen.blit(pvp_text, pvp_text.get_rect(center=pvp_rect.center))

        bot_rect = pygame.Rect(WIDTH // 2 - 150, HEIGHT // 2 + 10, 300, 70)
        pygame.draw.rect(self.screen, (70, 70, 70), bot_rect)
        bot_text = font.render('Play VS Bot', True, (255, 255, 255))
        self.screen.blit(bot_text, bot_text.get_rect(center=bot_rect.center))

        return pvp_rect, bot_rect

    def show_game(self):
        game = self.game
        game.show_bg(self.screen)
        game.show_last_move(self.screen)
        game.show_moves(self.screen)
        game.show_pieces(self.screen)
        game.show_hover(self.screen)
        if game.dragger.dragging:
            game.dragger.update_blit(self.screen)

        if self.result_text:
            self.show_result_overlay()
        elif self.bot.thinking:
            font = pygame.font.SysFont('Arial', 22)
            txt = font.render('Bot is thinking...', True, (255, 255, 255), (0, 0, 0))
            self.screen.blit(txt, txt.get_rect(topright=(WIDTH - 10, 10)))

    def show_result_overlay(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))
        big = pygame.font.SysFont('Arial', 48, bold=True)
        small = pygame.font.SysFont('Arial', 24)
        title = big.render(self.result_text, True, (255, 255, 255))
        hint = small.render('Click to return to the menu  -  R to play again', True, (220, 220, 220))
        self.screen.blit(title, title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
        self.screen.blit(hint, hint.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 35)))

    # ------------------------------------------------------------------
    # game flow
    # ------------------------------------------------------------------

    def start_game(self, state):
        self.bot.cancel()
        self.game.reset()
        self.game_state = state
        self.result_text = None

    def after_move(self, captured):
        """Common bookkeeping after any move (human or bot)."""
        board = self.game.board
        self.game.play_sound(captured)
        self.game.next_turn()
        print('FEN:', board.fen())

        result = board.game_result(board.next_player)
        if result:
            reason, winner = result
            if reason == 'checkmate':
                self.result_text = f'Checkmate - {winner.capitalize()} wins'
            else:
                self.result_text = 'Stalemate - Draw'
            print(self.result_text)

    def update_bot(self):
        """Start the bot when it is its turn; apply its move when it is done."""
        game, board = self.game, self.game.board
        if self.game_state != 'bot' or self.result_text or game.next_player != BOT_COLOR:
            return

        if not self.bot.thinking and self.bot.result is None:
            self.bot.start(board, BOT_COLOR, BOT_DEPTH)
            return

        result = self.bot.take_result()
        if result is None or result == 'none':
            return
        (fr, fc), (tr, tc) = result
        piece = board.squares[fr][fc].piece
        board.calc_moves(piece, fr, fc)
        move = Move(Square(fr, fc), Square(tr, tc))
        if piece and board.valid_move(piece, move):
            captured = board.move(piece, move)
            self.after_move(captured)

    def human_can_move(self):
        if self.result_text:
            return False
        if self.game_state == 'bot':
            return self.game.next_player != BOT_COLOR and not self.bot.thinking
        return True

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------

    def mainloop(self):
        screen = self.screen
        play_button = bot_button = None

        while True:
            game = self.game
            board = game.board
            dragger = game.dragger

            screen.fill((30, 30, 30))
            if self.game_state == 'home':
                play_button, bot_button = self.show_home_screen()
            else:
                self.update_bot()
                self.show_game()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()

                if self.game_state == 'home':
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        if play_button.collidepoint(event.pos):
                            self.start_game('pvp')
                        elif bot_button.collidepoint(event.pos):
                            self.start_game('bot')
                    continue

                # ---- in game ----
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_t:
                        game.change_theme()
                    elif event.key == pygame.K_r:
                        self.start_game(self.game_state)
                    continue

                if self.result_text:
                    if event.type == pygame.MOUSEBUTTONDOWN:
                        self.bot.cancel()
                        self.result_text = None
                        self.game_state = 'home'
                    continue

                if event.type == pygame.MOUSEBUTTONDOWN:
                    if not self.human_can_move():
                        continue
                    dragger.update_mouse(event.pos)
                    clicked_row = dragger.mouseY // SQSIZE
                    clicked_col = dragger.mouseX // SQSIZE
                    if not Square.in_range(clicked_row, clicked_col):
                        continue
                    piece = board.squares[clicked_row][clicked_col].piece
                    if piece and piece.color == game.next_player:
                        board.calc_moves(piece, clicked_row, clicked_col)
                        dragger.save_initial(event.pos)
                        dragger.drag_piece(piece)

                elif event.type == pygame.MOUSEMOTION:
                    motion_row = event.pos[1] // SQSIZE
                    motion_col = event.pos[0] // SQSIZE
                    if Square.in_range(motion_row, motion_col):
                        game.set_hover(motion_row, motion_col)
                    if dragger.dragging:
                        dragger.update_mouse(event.pos)

                elif event.type == pygame.MOUSEBUTTONUP:
                    if dragger.dragging:
                        dragger.update_mouse(event.pos)
                        released_row = dragger.mouseY // SQSIZE
                        released_col = dragger.mouseX // SQSIZE
                        # ignore drops outside the board
                        if Square.in_range(released_row, released_col):
                            initial = Square(dragger.initial_row, dragger.initial_col)
                            final = Square(released_row, released_col)
                            move = Move(initial, final)
                            if board.valid_move(dragger.piece, move):
                                captured = board.move(dragger.piece, move)
                                self.after_move(captured)
                        dragger.undrag_piece()

            pygame.display.update()
            self.clock.tick(60)


if __name__ == '__main__':
    Main().mainloop()
