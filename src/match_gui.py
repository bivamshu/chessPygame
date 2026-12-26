"""Graphical match runner: pit our best bot against Stockfish and count W/D/L.

Run from the repo root:
    python src/match_gui.py

Set up the match (bot, Stockfish executable and strength, number of games),
press Start, and watch the games live. Results are tallied from the bot's
point of view, with an Elo estimate, and saved to games/ as PGN and CSV.

Games run in a separate process, so the window stays responsive; Stop ends the
match after terminating the running game.
"""
import datetime
import json
import multiprocessing as mp
import os
import queue
import sys
import time
import traceback

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
import pygame

from board import Board
from const import BOARD_SIZE, PANEL_WIDTH, WINDOW_WIDTH, HEIGHT, GAMES_DIR
from game import Game
from move import Move
from square import Square
from match_manager import MatchManager, play_single_game, resolve_bot
from notation import result_string
from stats import elo_difference

BEST_BOT = 'v8'
BOT_CHOICES = ['v8', 'v7', 'v6', 'random']
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                             'match_gui_settings.json')
DEFAULTS = {
    'bot': BEST_BOT,
    'bot_depth': 4,
    'bot_time': 1.0,
    'path': os.environ.get('STOCKFISH_PATH', ''),
    'limit': 'elo',          # 'none' | 'elo' | 'skill'
    'elo': 1350,
    'skill': 0,
    'movetime': 0.1,
    'games': 10,
    'openings': 'suite',     # 'suite' | 'random'
}
OPENINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                             'openings', 'openings.txt')

BG = (30, 30, 30)
PANEL = (38, 38, 38)
TEXT = (230, 230, 230)
MUTED = (150, 150, 150)
GREEN = (110, 170, 90)
RED = (210, 90, 80)
AMBER = (220, 180, 80)
BUTTON = (70, 70, 70)
BUTTON_ON = (95, 140, 75)


def _display_path(path):
    """Short path for display; relpath fails on Windows across drives."""
    try:
        return os.path.relpath(path)
    except ValueError:
        return os.path.abspath(path)


# ======================================================================
# worker process
# ======================================================================

def match_worker(tasks, events):
    """Play every task in order, reporting moves and results through `events`."""
    os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
    for task in tasks:
        def on_move(board, idx=task['index']):
            last = board.last_move
            events.put(('move', idx, board.fen(), last.uci() if last else None))
        events.put(('game_start', task['index'], task['white_name'], task['black_name']))
        try:
            result = play_single_game(task, on_move=on_move)
        except Exception:
            events.put(('fatal', traceback.format_exc()))
            return
        events.put(('game_end', result))
    events.put(('done',))


# ======================================================================
# GUI
# ======================================================================

class MatchGUI:

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WINDOW_WIDTH, HEIGHT))
        pygame.display.set_caption('Bot vs Stockfish')
        self.clock = pygame.time.Clock()
        self.fonts = {
            'title': pygame.font.SysFont('Arial', 40, bold=True),
            'big': pygame.font.SysFont('Arial', 30, bold=True),
            'huge': pygame.font.SysFont('Arial', 54, bold=True),
            'mid': pygame.font.SysFont('Arial', 22),
            'small': pygame.font.SysFont('Arial', 17),
            'mono': pygame.font.SysFont('Consolas', 16),
        }
        self.settings = self.load_settings()
        self.state = 'setup'          # 'setup' | 'running' | 'finished'
        self.buttons = []
        self.path_focused = False
        self.message = ''
        self.game = Game()
        self.proc = None
        self.events = None

    # ------------------------------------------------------------------
    # settings
    # ------------------------------------------------------------------

    def load_settings(self):
        settings = dict(DEFAULTS)
        try:
            with open(SETTINGS_FILE, encoding='utf-8') as f:
                settings.update(json.load(f))
        except (OSError, ValueError):
            pass
        if not settings.get('path'):
            settings['path'] = os.environ.get('STOCKFISH_PATH', '')
        return settings

    def save_settings(self):
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=1)
        except OSError:
            pass

    def browse(self):
        """Pick the Stockfish executable with a native file dialog."""
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk()
            root.withdraw()
            root.attributes('-topmost', True)
            path = filedialog.askopenfilename(title='Select the Stockfish executable',
                                              filetypes=[('Executable', '*.exe'), ('All files', '*.*')])
            root.destroy()
            if path:
                self.settings['path'] = path
        except Exception as exc:
            self.message = f'File dialog unavailable: {exc}'

    @staticmethod
    def clipboard_text():
        try:
            import tkinter
            root = tkinter.Tk()
            root.withdraw()
            text = root.clipboard_get()
            root.destroy()
            return text
        except Exception:
            return ''

    def adjust(self, key, delta):
        s = self.settings
        limits = {'bot_depth': (1, 12), 'bot_time': (0.1, 30.0), 'elo': (1320, 3190),
                  'skill': (0, 20), 'movetime': (0.01, 10.0), 'games': (2, 1000)}
        lo, hi = limits[key]
        value = s[key] + delta
        value = min(max(value, lo), hi)
        s[key] = round(value, 2) if isinstance(value, float) else value

    # ------------------------------------------------------------------
    # match control
    # ------------------------------------------------------------------

    def engine_path(self):
        return self.settings['path'].strip().strip('"')

    def start_match(self):
        s = self.settings
        path = self.engine_path()
        if not path or not os.path.isfile(path):
            self.message = 'Choose the Stockfish executable first (Browse...)'
            return
        self.save_settings()

        sf_kwargs = {'path': path, 'movetime': s['movetime']}
        sf_name = 'Stockfish'
        if s['limit'] == 'elo':
            sf_kwargs['elo'] = s['elo']
            sf_name += f" {s['elo']}"
        elif s['limit'] == 'skill':
            sf_kwargs['skill'] = s['skill']
            sf_name += f" skill {s['skill']}"
        bot_kwargs = {}
        if s['bot'] in ('v7', 'v8'):
            bot_kwargs = {'time_limit': s['bot_time']}

        self.start_with(resolve_bot(s['bot']), resolve_bot('stockfish'), s['bot'], sf_name,
                        bot_kwargs, sf_kwargs)

    def start_with(self, bot_cls, engine_cls, bot_name, engine_name, bot_kwargs, engine_kwargs):
        """Start a series (separated from start_match so it can be tested with any engine)."""
        s = self.settings
        self.mm = MatchManager(bot_cls, engine_cls, depth=s['bot_depth'],
                               name_a=bot_name, name_b=engine_name,
                               a_kwargs=bot_kwargs, b_kwargs=engine_kwargs,
                               openings_file=OPENINGS_FILE if s['openings'] == 'suite' else None,
                               seed=int(time.time()))
        self.tasks = self.mm.make_tasks(s['games'])
        self.bot_name, self.engine_name = bot_name, engine_name
        self.results = []
        self.current = None           # (index, white, black)
        self.live_board = Board()
        self.live_plies = 0
        self.started_at = time.time()
        self.finished_at = None
        self.saved_files = []
        self.message = ''

        ctx = mp.get_context('spawn')
        self.events = ctx.Queue()
        self.proc = ctx.Process(target=match_worker, args=(self.tasks, self.events), daemon=True)
        self.proc.start()
        self.state = 'running'

    def stop_match(self):
        if self.proc is not None and self.proc.is_alive():
            self.proc.terminate()
            self.proc.join(timeout=2)
        self.proc = None
        self.finish('Stopped')

    def finish(self, note=''):
        self.state = 'finished'
        self.finished_at = time.time()
        self.current = None
        if note:
            self.message = note
        if self.results:
            self.save_results()

    def save_results(self):
        os.makedirs(GAMES_DIR, exist_ok=True)
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        base = os.path.join(GAMES_DIR, f'{self.bot_name}_vs_stockfish_{stamp}')
        self.mm.results = sorted(self.results, key=lambda r: r['index'])
        self.mm.save_pgn(base + '.pgn')
        self.mm.save_csv(base + '.csv')
        self.saved_files = [_display_path(base + '.pgn'), _display_path(base + '.csv')]

    def poll_events(self):
        if self.events is None:
            return
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            kind = ev[0]
            if kind == 'game_start':
                _, idx, white, black = ev
                self.current = (idx, white, black)
                self.live_board = Board()
                self.live_plies = 0
                self.game.flipped = (black == self.bot_name)
            elif kind == 'move':
                _, idx, fen, uci = ev
                board = Board()
                board.load_fen(fen)
                if uci:
                    board.last_move = Move(Square(8 - int(uci[1]), ord(uci[0]) - 97),
                                           Square(8 - int(uci[3]), ord(uci[2]) - 97))
                self.live_board = board
                self.live_plies += 1
            elif kind == 'game_end':
                self.results.append(ev[1])
            elif kind == 'fatal':
                self.message = 'Error: ' + ev[1].strip().splitlines()[-1]
                print(ev[1])
                self.proc = None
                self.finish()
            elif kind == 'done':
                self.proc = None
                self.finish('Match finished')

    # ------------------------------------------------------------------
    # statistics
    # ------------------------------------------------------------------

    def tally(self):
        """(wins, draws, losses, errors) from the bot's point of view."""
        w = d = l = e = 0
        for r in self.results:
            if r['winner'] == 'error':
                e += 1
            elif r['winner'] == 'draw':
                d += 1
            elif (r['white'] if r['winner'] == 'white' else r['black']) == self.bot_name:
                w += 1
            else:
                l += 1
        return w, d, l, e

    def bot_result(self, r):
        if r['winner'] == 'error':
            return 'ERR', AMBER
        if r['winner'] == 'draw':
            return 'DRAW', MUTED
        won = (r['white'] if r['winner'] == 'white' else r['black']) == self.bot_name
        return ('WIN', GREEN) if won else ('LOSS', RED)

    # ==================================================================
    # drawing helpers
    # ==================================================================

    def text(self, s, pos, font='mid', color=TEXT, anchor='topleft'):
        surf = self.fonts[font].render(str(s), True, color)
        rect = surf.get_rect(**{anchor: pos})
        self.screen.blit(surf, rect)
        return rect

    def button(self, rect, label, action, on=False, font='mid', enabled=True):
        color = BUTTON_ON if on else BUTTON
        if not enabled:
            color = (50, 50, 50)
        pygame.draw.rect(self.screen, color, rect, border_radius=6)
        self.text(label, rect.center, font, TEXT if enabled else (100, 100, 100), 'center')
        if enabled:
            self.buttons.append((rect, action))

    def stepper(self, x, y, key, fmt, step):
        """[-] value [+] control."""
        self.button(pygame.Rect(x, y, 40, 40), '-', ('adjust', (key, -step)))
        self.text(fmt.format(self.settings[key]), (x + 110, y + 20), 'mid', TEXT, 'center')
        self.button(pygame.Rect(x + 180, y, 40, 40), '+', ('adjust', (key, step)))

    # ==================================================================
    # screens
    # ==================================================================

    def draw_setup(self):
        s = self.settings
        self.screen.fill(BG)
        self.text('Bot vs Stockfish', (WINDOW_WIDTH // 2, 50), 'title', TEXT, 'center')
        self.text('Pit a bot against Stockfish and count wins, draws and losses',
                  (WINDOW_WIDTH // 2, 92), 'small', MUTED, 'center')

        lx, cx = 90, 330
        y = 140
        # bot choice
        self.text('Bot', (lx, y + 10))
        x = cx
        for name in BOT_CHOICES:
            label = f'{name} (best)' if name == BEST_BOT else name
            w = max(90, self.fonts['mid'].size(label)[0] + 30)
            self.button(pygame.Rect(x, y, w, 40), label, ('set', ('bot', name)), on=s['bot'] == name)
            x += w + 10
        y += 60
        self.text('Bot search depth', (lx, y + 10))
        self.stepper(cx, y, 'bot_depth', '{} plies', 1)
        if s['bot'] in ('v7', 'v8'):
            self.text('Bot time per move', (cx + 260, y + 10))
            self.stepper(cx + 460, y, 'bot_time', '{:.1f} s', 0.5)
        y += 70

        # stockfish path
        self.text('Stockfish executable', (lx, y + 10))
        box = pygame.Rect(cx, y, 560, 40)
        pygame.draw.rect(self.screen, (55, 55, 55), box, border_radius=6)
        pygame.draw.rect(self.screen, GREEN if self.path_focused else (90, 90, 90), box, 2, border_radius=6)
        path = s['path'] or 'click and type / paste a path, or use Browse...'
        shown = path if self.fonts['small'].size(path)[0] < 540 else '...' + path[-60:]
        self.text(shown, (cx + 10, y + 11), 'small', TEXT if s['path'] else MUTED)
        self.buttons.append((box, ('focus_path', None)))
        self.button(pygame.Rect(cx + 570, y, 110, 40), 'Browse...', ('browse', None))
        y += 46
        ok = bool(self.engine_path()) and os.path.isfile(self.engine_path())
        self.text('found' if ok else 'not found - download Stockfish from stockfishchess.org',
                  (cx + 4, y), 'small', GREEN if ok else AMBER)
        y += 40

        # stockfish strength
        self.text('Stockfish strength', (lx, y + 10))
        x = cx
        for key, label in (('none', 'Full strength'), ('elo', 'Limit Elo'), ('skill', 'Skill level')):
            w = self.fonts['mid'].size(label)[0] + 30
            self.button(pygame.Rect(x, y, w, 40), label, ('set', ('limit', key)), on=s['limit'] == key)
            x += w + 10
        y += 56
        if s['limit'] == 'elo':
            self.text('Stockfish Elo', (lx, y + 10))
            self.stepper(cx, y, 'elo', '{}', 50)
            self.text('UCI_Elo range 1320-3190', (cx + 240, y + 12), 'small', MUTED)
            y += 56
        elif s['limit'] == 'skill':
            self.text('Skill level', (lx, y + 10))
            self.stepper(cx, y, 'skill', '{}', 1)
            self.text('0 (weakest) - 20 (full)', (cx + 240, y + 12), 'small', MUTED)
            y += 56
        self.text('Stockfish time per move', (lx, y + 10))
        self.stepper(cx, y, 'movetime', '{:.2f} s', 0.05)
        y += 70

        # match
        self.text('Number of games', (lx, y + 10))
        self.stepper(cx, y, 'games', '{}', 2)
        self.text('colours alternate every game', (cx + 240, y + 12), 'small', MUTED)
        y += 56
        self.text('Openings', (lx, y + 10))
        x = cx
        for key, label in (('suite', 'Opening suite (25 positions)'), ('random', 'Random 4 plies')):
            w = self.fonts['mid'].size(label)[0] + 30
            self.button(pygame.Rect(x, y, w, 40), label, ('set', ('openings', key)), on=s['openings'] == key)
            x += w + 10
        y += 80

        self.button(pygame.Rect(WINDOW_WIDTH // 2 - 130, y, 260, 60), 'Start match', ('start', None),
                    on=True, font='big')
        if self.message:
            self.text(self.message, (WINDOW_WIDTH // 2, y + 80), 'small', AMBER, 'center')

    def draw_match(self):
        self.screen.fill(BG)
        g = self.game
        g.board = self.live_board
        g.show_bg(self.screen)
        g.show_last_move(self.screen)
        g.show_check(self.screen)
        g.show_pieces(self.screen)

        x0 = BOARD_SIZE
        pygame.draw.rect(self.screen, PANEL, (x0, 0, PANEL_WIDTH, HEIGHT))
        x = x0 + 20
        total = len(self.tasks)
        done = len(self.results)
        w, d, l, e = self.tally()

        self.text(f'{self.bot_name} vs {self.engine_name}', (x, 16), 'mid')
        # progress bar
        bar = pygame.Rect(x, 52, PANEL_WIDTH - 40, 14)
        pygame.draw.rect(self.screen, (60, 60, 60), bar, border_radius=7)
        if total:
            fill = bar.copy()
            fill.width = int(bar.width * done / total)
            pygame.draw.rect(self.screen, GREEN, fill, border_radius=7)
        elapsed = (self.finished_at or time.time()) - self.started_at
        eta = ''
        if done and self.state == 'running':
            eta = f'  ETA {elapsed / done * (total - done) / 60:.1f} min'
        self.text(f'{done}/{total} games  -  {elapsed / 60:.1f} min{eta}', (x, 72), 'small', MUTED)

        # W / D / L
        col = (PANEL_WIDTH - 40) // 3
        for i, (label, value, color) in enumerate((('WINS', w, GREEN), ('DRAWS', d, MUTED),
                                                   ('LOSSES', l, RED))):
            cx = x + col * i + col // 2
            self.text(value, (cx, 104), 'huge', color, 'midtop')
            self.text(label, (cx, 166), 'small', MUTED, 'midtop')
        if e:
            self.text(f'{e} game(s) ended in an error', (x, 190), 'small', AMBER)

        played = w + d + l
        y = 214
        if played:
            score = (w + d / 2) / played
            self.text(f'Score {w + d / 2:g}/{played}  ({score:.0%})', (x, y), 'mid')
            elo, margin = elo_difference(w, d, l)
            elo += 0.0  # avoid printing -0
            y += 28
            if abs(elo) == float('inf'):
                self.text('Elo difference: n/a at 0% or 100%', (x, y), 'small', MUTED)
            else:
                self.text(f'Elo vs engine: {elo:+.0f} +/- {margin:.0f}', (x, y), 'small', MUTED)
                if self.settings['limit'] == 'elo' and 'Stockfish ' in self.engine_name \
                        and self.engine_name.split()[-1].isdigit():
                    est = int(self.engine_name.split()[-1]) + elo
                    y += 22
                    self.text(f'Estimated {self.bot_name} Elo: {est:.0f} +/- {margin:.0f}',
                              (x, y), 'small', TEXT)
        y = 290

        # current game
        if self.current:
            idx, white, black = self.current
            self.text(f'Game {idx + 1}: {white} (W) vs {black} (B)', (x, y), 'small')
            self.text(f'ply {self.live_plies}, {self.live_board.next_player} to move',
                      (x, y + 20), 'small', MUTED)
        y += 52

        # results list (latest first)
        self.text('Results', (x, y), 'small', MUTED)
        y += 22
        rows = (HEIGHT - 120 - y) // 20
        for r in sorted(self.results, key=lambda r: -r['index'])[:rows]:
            label, color = self.bot_result(r)
            side = 'W' if r['white'] == self.bot_name else 'B'
            reason = (r['reason'] or '').splitlines()[0][:15]
            self.text(f"{r['index'] + 1:>3}", (x, y), 'mono', MUTED)
            self.text(label, (x + 40, y), 'mono', color)
            self.text(f"as {side}  {reason}  {r['plies']}p", (x + 90, y), 'mono', MUTED)
            y += 20

        # footer
        if self.state == 'running':
            self.button(pygame.Rect(x, HEIGHT - 70, PANEL_WIDTH - 40, 50), 'Stop match', ('stop', None))
        else:
            self.text(self.message, (x, HEIGHT - 150), 'small', AMBER)
            for i, f in enumerate(self.saved_files):
                self.text(f'Saved {os.path.basename(f)}', (x, HEIGHT - 128 + i * 18), 'small', MUTED)
            half = (PANEL_WIDTH - 50) // 2
            self.button(pygame.Rect(x, HEIGHT - 70, half, 50), 'New match', ('setup', None), on=True)
            self.button(pygame.Rect(x + half + 10, HEIGHT - 70, half, 50), 'Run again', ('start', None))

    # ==================================================================
    # main loop
    # ==================================================================

    def run_action(self, action):
        kind, value = action
        self.path_focused = False
        if kind == 'set':
            self.settings[value[0]] = value[1]
        elif kind == 'adjust':
            self.adjust(*value)
        elif kind == 'focus_path':
            self.path_focused = True
        elif kind == 'browse':
            self.browse()
        elif kind == 'start':
            self.start_match()
        elif kind == 'stop':
            self.stop_match()
        elif kind == 'setup':
            self.state = 'setup'
            self.message = ''

    def handle_key(self, event):
        if not self.path_focused:
            return
        path = self.settings['path']
        if event.key == pygame.K_BACKSPACE:
            self.settings['path'] = path[:-1]
        elif event.key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_TAB):
            self.path_focused = False
        elif event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
            self.settings['path'] = path + self.clipboard_text().strip()
        elif event.unicode and event.unicode.isprintable():
            self.settings['path'] = path + event.unicode

    def frame(self):
        self.buttons = []
        self.poll_events()
        if self.state == 'setup':
            self.draw_setup()
        else:
            self.draw_match()

    def mainloop(self):
        try:
            while True:
                self.frame()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        hit = next((a for r, a in self.buttons if r.collidepoint(event.pos)), None)
                        if hit:
                            self.run_action(hit)
                        else:
                            self.path_focused = False
                    elif event.type == pygame.KEYDOWN:
                        self.handle_key(event)
                pygame.display.update()
                self.clock.tick(30)
        finally:
            if self.proc is not None and self.proc.is_alive():
                self.proc.terminate()
            self.save_settings()
            pygame.quit()


if __name__ == '__main__':
    mp.freeze_support()
    MatchGUI().mainloop()
    sys.exit()
