"""Replay games from a PGN file (games saved by the GUI or MatchManager).

Usage (from the repo root):
    python src/replay.py games/game_20261212_101500.pgn

Keys: Right / Left = next / previous move, Home / End = start / end,
Up / Down = previous / next game in the file, F = flip board, T = theme, Esc = quit.
"""
import os
import sys

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import chess.pgn
import pygame

from board import Board
from const import BOARD_SIZE, PANEL_WIDTH, WINDOW_WIDTH, HEIGHT
from game import Game
from notation import find_move


def load_games(path):
    """List of (headers dict, start FEN, [uci moves], [san moves])."""
    games = []
    with open(path, encoding='utf-8') as f:
        while True:
            g = chess.pgn.read_game(f)
            if g is None:
                break
            board = g.board()
            start_fen = board.fen()
            ucis, sans = [], []
            for move in g.mainline_moves():
                sans.append(board.san(move))
                ucis.append(move.uci())
                board.push(move)
            games.append((dict(g.headers), start_fen, ucis, sans))
    return games


class Replay:
    def __init__(self, path):
        self.games = load_games(path)
        if not self.games:
            raise SystemExit(f'No games found in {path}')
        self.path = path
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, HEIGHT))
        pygame.display.set_caption(f'Replay - {os.path.basename(path)}')
        self.font = pygame.font.SysFont('Arial', 20)
        self.mono = pygame.font.SysFont('Consolas', 18)
        self.game = Game()
        self.load(0)

    def load(self, index):
        self.index = index % len(self.games)
        self.headers, self.start_fen, self.ucis, self.sans = self.games[self.index]
        self.ply = 0
        self.rebuild()

    def rebuild(self):
        """Set up the board at the start position and replay `self.ply` moves."""
        board = Board()
        board.load_fen(self.start_fen)
        for uci in self.ucis[:self.ply]:
            piece, move = find_move(board, uci)
            if move is None:
                raise ValueError(f'Illegal move {uci} in game {self.index + 1}')
            board.make_move(piece, move)
            board.next_turn()
        self.game.board = board

    def step(self, delta):
        self.ply = max(0, min(len(self.ucis), self.ply + delta))
        self.rebuild()

    def draw(self):
        g, s = self.game, self.screen
        g.show_bg(s)
        g.show_last_move(s)
        g.show_check(s)
        g.show_pieces(s)
        pygame.draw.rect(s, (38, 38, 38), (BOARD_SIZE, 0, PANEL_WIDTH, HEIGHT))
        x = BOARD_SIZE + 16
        h = self.headers
        lines = [f"Game {self.index + 1}/{len(self.games)}",
                 f"{h.get('White', '?')} - {h.get('Black', '?')}",
                 f"Result: {h.get('Result', '*')}",
                 f"Ply {self.ply}/{len(self.ucis)}"]
        for i, line in enumerate(lines):
            s.blit(self.font.render(line, True, (230, 230, 230)), (x, 16 + i * 26))
        # move list around the current ply
        rows = [(i // 2 + 1, self.sans[i:i + 2]) for i in range(0, len(self.sans), 2)]
        current_row = max(0, (self.ply - 1) // 2)
        first = max(0, current_row - 12)
        for j, (num, pair) in enumerate(rows[first:first + 26]):
            y = 140 + j * 22
            text = f"{num:>3}. {pair[0]:<8} {pair[1] if len(pair) > 1 else ''}"
            highlight = (first + j) == current_row and self.ply > 0
            s.blit(self.mono.render(text, True, (240, 200, 90) if highlight else (220, 220, 220)), (x, y))
        help_text = 'Left/Right move  Up/Down game  F flip'
        s.blit(pygame.font.SysFont('Arial', 15).render(help_text, True, (150, 150, 150)), (x, HEIGHT - 28))

    def run(self):
        clock = pygame.time.Clock()
        while True:
            for e in pygame.event.get():
                if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                    pygame.quit()
                    return
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_RIGHT:
                        self.step(1)
                    elif e.key == pygame.K_LEFT:
                        self.step(-1)
                    elif e.key == pygame.K_HOME:
                        self.step(-10_000)
                    elif e.key == pygame.K_END:
                        self.step(10_000)
                    elif e.key == pygame.K_DOWN:
                        self.load(self.index + 1)
                    elif e.key == pygame.K_UP:
                        self.load(self.index - 1)
                    elif e.key == pygame.K_f:
                        self.game.flipped = not self.game.flipped
                    elif e.key == pygame.K_t:
                        self.game.change_theme()
            self.draw()
            pygame.display.update()
            clock.tick(30)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    Replay(sys.argv[1]).run()
