"""Bot-vs-bot match runner.

Command line (from the repo root):
    python src/match_manager.py --a v7 --b v6 --games 20 --depth 3
    python src/match_manager.py --a v7 --b v6 --games 40 --workers 4 --pgn out.pgn --csv out.csv
    python src/match_manager.py --a v7 --b random --games 2 --show          # watch live
    python src/match_manager.py --a v7 --b stockfish --b-arg elo=1500       # see stockfish_bot.py
Bots: v1 ... v7, random, stockfish. Extra constructor arguments: --a-arg / --b-arg key=value.

From code:
    MatchManager(BotA, BotB, depth=2).run_series(games=20)
"""
import argparse
import csv
import importlib
import json
import os
import random
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed

os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')

from board import Board
from notation import san as to_san, find_move, pgn, result_string
from stats import elo_difference, sprt, opening_diversity

BOT_SPECS = {
    'v1': ('v1', 'IntelligentBot'),
    'v2': ('v2', 'IntelligentBot'),
    'v3': ('v3_piece_square_table', 'IntelligentBot'),
    'v4': ('v4', 'IntelligentBot'),
    'v5': ('v5_quiesence', 'IntelligentBot'),
    'v6': ('v6', 'IntelligentBot'),
    'v7': ('v7', 'IntelligentBot'),
    'v8': ('v8', 'IntelligentBot'),
    'random': ('random_bot', 'RandomBot'),
    'stockfish': ('stockfish_bot', 'StockfishBot'),
}


def resolve_bot(spec):
    module, cls = BOT_SPECS[spec]
    return getattr(importlib.import_module(module), cls)


def _ask(bot, color, log_eval):
    """Ask a bot for (piece, move, eval or None), whatever its select_move signature."""
    if log_eval:
        try:
            piece, move, score = bot.select_move(color, return_eval=True)
            return piece, move, score
        except TypeError:
            pass
    piece, move = bot.select_move(color)[:2]
    return piece, move, None


def play_single_game(task, on_move=None):
    """Play one game described by `task` (a dict). Top-level so it can run in a
    worker process. Returns a result dict (see the end of the function).

    on_move(board) is called after every move (used by the live view).
    """
    board = Board()
    if task.get('start_fen'):
        board.load_fen(task['start_fen'])
    for uci in task.get('opening', []):
        piece, move = find_move(board, uci)
        board.make_move(piece, move)
        board.next_turn()
    start_fen = board.fen()
    black_starts = board.next_player == 'black'
    start_fullmove = board.fullmove_number

    bots = {
        'white': task['white_cls'](board, depth=task['depth'], **task.get('white_kwargs', {})),
        'black': task['black_cls'](board, depth=task['depth'], **task.get('black_kwargs', {})),
    }
    sans, ucis, times, evals = [], [], [], []
    t_start = time.time()
    winner = reason = None

    while True:
        color = board.next_player
        result = board.game_result(color)
        if result:
            reason, w = result
            winner = w or 'draw'
            break
        if len(sans) >= task['max_moves']:
            winner, reason = 'draw', 'move cap'
            break
        t0 = time.time()
        try:
            piece, move, score = _ask(bots[color], color, task.get('log_eval', False))
        except Exception:
            winner, reason = 'error', f'{color} bot raised: {traceback.format_exc(limit=3)}'
            break
        times.append(time.time() - t0)
        if piece is None or move is None:
            winner, reason = 'error', f'{color} bot returned no move'
            break
        sans.append(to_san(board, piece, move))
        ucis.append(move.uci())
        evals.append(score)
        board.make_move(piece, move)
        board.next_turn()
        if on_move:
            on_move(board)

    for bot in bots.values():
        close = getattr(bot, 'close', None)
        if close:
            close()

    return {
        'index': task['index'],
        'white': task['white_name'],
        'black': task['black_name'],
        'winner': winner,
        'reason': reason,
        'start_fen': start_fen,
        'black_starts': black_starts,
        'start_fullmove': start_fullmove,
        'opening': task.get('opening', []),
        'san': sans,
        'uci': ucis,
        'move_times': times,
        'evals': evals,
        'plies': len(sans),
        'duration': time.time() - t_start,
    }


class LiveView:
    """Optional pygame window showing the board while games are played."""

    def __init__(self):
        import pygame
        from game import Game
        from const import BOARD_SIZE
        self.pygame = pygame
        pygame.init()
        self.screen = pygame.display.set_mode((BOARD_SIZE, BOARD_SIZE))
        pygame.display.set_caption('MatchManager - live')
        self.game = Game()

    def __call__(self, board):
        pg = self.pygame
        for event in pg.event.get():
            if event.type == pg.QUIT:
                raise KeyboardInterrupt('live view closed')
        self.game.board = board
        self.game.show_bg(self.screen)
        self.game.show_last_move(self.screen)
        self.game.show_check(self.screen)
        self.game.show_pieces(self.screen)
        pg.display.update()

    def close(self):
        self.pygame.quit()


class MatchManager:
    def __init__(self, bot_a_cls, bot_b_cls, depth=2, name_a=None, name_b=None,
                 max_moves=200, opening_plies=4, seed=0, verbose=False,
                 a_kwargs=None, b_kwargs=None, openings_file=None, log_eval=False):
        """
        max_moves      ply cap per game (draw when reached)
        opening_plies  random plies played before the bots take over (when no
                       openings_file is given); each opening is played twice,
                       once with each colour assignment
        openings_file  text file with one FEN per line (EPD/FEN; '#' comments)
        log_eval       record each bot's eval per move (if the bot supports it)
        """
        self.bot_a_cls = bot_a_cls
        self.bot_b_cls = bot_b_cls
        self.depth = depth
        self.name_a = name_a or f"{bot_a_cls.__module__}.{bot_a_cls.__name__}"
        self.name_b = name_b or f"{bot_b_cls.__module__}.{bot_b_cls.__name__}"
        self.max_moves = max_moves
        self.opening_plies = opening_plies
        self.rng = random.Random(seed)
        self.verbose = verbose
        self.a_kwargs = a_kwargs or {}
        self.b_kwargs = b_kwargs or {}
        self.log_eval = log_eval
        self.opening_fens = self._read_openings(openings_file) if openings_file else None
        self.results = []
        self.stopped_early = None
        self.sprt_bounds = (0.0, 10.0)   # (elo0, elo1) for the SPRT

    # ------------------------------------------------------------------
    # openings
    # ------------------------------------------------------------------

    @staticmethod
    def _read_openings(path):
        fens = []
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.split('#', 1)[0].strip()
                if line:
                    parts = line.split()
                    # EPD lines have 4 fields; add clocks to make a FEN
                    fens.append(' '.join(parts[:6]) if len(parts) >= 6 else ' '.join(parts[:4]) + ' 0 1')
        if not fens:
            raise ValueError(f'No positions in {path}')
        return fens

    def random_opening(self):
        """A list of random legal plies (UCI) from the start position."""
        board = Board()
        plies = []
        for _ in range(self.opening_plies):
            moves = board.get_all_valid_moves(board.next_player)
            if not moves:
                break
            piece, move = self.rng.choice(moves)
            plies.append(move.uci())
            board.make_move(piece, move)
            board.next_turn()
        return plies

    def make_tasks(self, games):
        tasks = []
        opening, start_fen = [], None
        for g in range(games):
            if g % 2 == 0:
                if self.opening_fens:
                    start_fen = self.opening_fens[(g // 2) % len(self.opening_fens)]
                    opening = []
                else:
                    opening = self.random_opening()
            a_white = g % 2 == 0
            tasks.append({
                'index': g,
                'white_cls': self.bot_a_cls if a_white else self.bot_b_cls,
                'black_cls': self.bot_b_cls if a_white else self.bot_a_cls,
                'white_name': self.name_a if a_white else self.name_b,
                'black_name': self.name_b if a_white else self.name_a,
                'white_kwargs': self.a_kwargs if a_white else self.b_kwargs,
                'black_kwargs': self.b_kwargs if a_white else self.a_kwargs,
                'depth': self.depth,
                'max_moves': self.max_moves,
                'opening': opening,
                'start_fen': start_fen,
                'log_eval': self.log_eval,
            })
        return tasks

    # ------------------------------------------------------------------
    # running
    # ------------------------------------------------------------------

    def run_series(self, games=10, workers=1, show=False, pgn_path=None,
                   csv_path=None, json_path=None, sprt_stop=False):
        """Play `games` games and print a summary. Returns the score dict.

        workers    >1 plays games in parallel processes (not with show=True)
        show       open a pygame window and watch the games live
        sprt_stop  end the series as soon as the SPRT accepts H0 or H1
                   (bounds: self.sprt_bounds); `games` is then the maximum
        """
        tasks = self.make_tasks(games)
        self.results = []
        self.stopped_early = None
        start = time.time()
        print(f"{self.name_a} vs {self.name_b} - {games} games, depth {self.depth}, "
              f"{'%d workers' % workers if workers > 1 else 'sequential'}")
        print('-' * 72)

        if workers > 1:
            if show:
                print('(live view is not available with parallel workers)')
            pool = ProcessPoolExecutor(max_workers=workers)
            try:
                futures = [pool.submit(play_single_game, t) for t in tasks]
                for fut in as_completed(futures):
                    self._record(fut.result(), games, start)
                    if sprt_stop and self._sprt_decided():
                        break
            finally:
                if self.stopped_early:
                    # drop queued games and kill the ones still running
                    for f in futures:
                        f.cancel()
                    for proc in list(getattr(pool, '_processes', {}).values()):
                        proc.terminate()
                    pool.shutdown(wait=False, cancel_futures=True)
                else:
                    pool.shutdown(wait=True)
        else:
            view = LiveView() if show else None
            try:
                for t in tasks:
                    self._record(play_single_game(t, on_move=view), games, start)
                    if sprt_stop and self._sprt_decided():
                        break
            finally:
                if view:
                    view.close()

        self.results.sort(key=lambda r: r['index'])
        score = self.summary(time.time() - start)
        if pgn_path:
            self.save_pgn(pgn_path)
        if csv_path:
            self.save_csv(csv_path)
        if json_path:
            self.save_json(json_path, score)
        return score

    def _sprt_decided(self):
        w, d, l, _ = self._wdl()
        llr, lo, hi, decision = sprt(w, d, l, *self.sprt_bounds)
        if decision != 'continue':
            self.stopped_early = decision
            print(f'SPRT {decision} after {w + d + l} games (llr {llr:.2f}) - stopping early')
            return True
        return False

    def _record(self, r, total, start):
        self.results.append(r)
        done = len(self.results)
        elapsed = time.time() - start
        eta = elapsed / done * (total - done)
        a = self._wdl()
        text = (f"{r['winner']} wins" if r['winner'] in ('white', 'black')
                else 'draw' if r['winner'] == 'draw' else 'ERROR')
        reason = r['reason'].splitlines()[0] if r['reason'] else ''
        print(f"[{done:>3}/{total} {done / total:5.1%}] Game {r['index'] + 1}: "
              f"{r['white']} (W) vs {r['black']} (B): {text} by {reason} "
              f"in {r['plies']} plies, {r['duration']:.1f}s | "
              f"{self.name_a} +{a[0]} ={a[1]} -{a[2]} | elapsed {elapsed:.0f}s, ETA {eta:.0f}s")
        if r['winner'] == 'error' and self.verbose:
            print(r['reason'])

    def _wdl(self):
        """Wins / draws / losses / errors from bot A's point of view."""
        w = d = l = e = 0
        for r in self.results:
            if r['winner'] == 'error':
                e += 1
            elif r['winner'] == 'draw':
                d += 1
            else:
                winner_name = r['white'] if r['winner'] == 'white' else r['black']
                if winner_name == self.name_a:
                    w += 1
                else:
                    l += 1
        return w, d, l, e

    def summary(self, elapsed):
        w, d, l, e = self._wdl()
        played = w + d + l
        reasons = {}
        for r in self.results:
            key = r['reason'].splitlines()[0] if r['reason'] else '?'
            if r['winner'] == 'error':
                key = 'error'
            reasons[key] = reasons.get(key, 0) + 1

        times = {self.name_a: [], self.name_b: []}
        for r in self.results:
            for i, t in enumerate(r['move_times']):
                white_moved = (i % 2 == 0) != r['black_starts']
                times[r['white'] if white_moved else r['black']].append(t)

        elo, margin = elo_difference(w, d, l)
        llr, lo, hi, decision = sprt(w, d, l, *self.sprt_bounds)
        diversity, distinct = opening_diversity([r['uci'] for r in self.results], plies=10)

        def pct(x):
            return f'{x / played * 100:5.1f}%' if played else '   - '

        print('\n' + '=' * 72)
        print('FINAL RESULTS')
        print('=' * 72)
        print(f"{'':24}{'games':>8}{'share':>9}{'avg move time':>16}")
        for name, n in ((self.name_a + ' wins', w), (self.name_b + ' wins', l), ('draws', d)):
            avg = ''
            bot = name[:-5] if name.endswith(' wins') else None
            if bot in times and times[bot]:
                avg = f"{sum(times[bot]) / len(times[bot]):.2f}s"
            print(f'{name:24}{n:>8}{pct(n):>9}{avg:>16}')
        print(f"{'errors':24}{e:>8}")
        print(f"\nScore of {self.name_a}: {w + d / 2:.1f}/{played}")
        print(f"Elo difference: {elo:+.0f} +/- {margin:.0f} (95%)")
        print(f"SPRT [{self.sprt_bounds[0]:g}, {self.sprt_bounds[1]:g}] llr {llr:.2f} (bounds {lo:.2f}, {hi:.2f}): {decision}")
        print(f"Opening diversity (first 10 plies): {distinct} distinct / {len(self.results)} games "
              f"({diversity:.0%})")
        print('Terminations: ' + ', '.join(f'{k}: {v}' for k, v in reasons.items()))
        print(f'Total time: {elapsed:.0f}s')
        return {self.name_a: w, self.name_b: l, 'draws': d, 'errors': e,
                'elo': elo, 'elo_margin': margin, 'sprt_llr': llr, 'sprt': decision,
                'opening_diversity': diversity}

    # ------------------------------------------------------------------
    # output files
    # ------------------------------------------------------------------

    def save_pgn(self, path):
        with open(path, 'w', encoding='utf-8') as f:
            for r in self.results:
                headers = {'Event': f'{self.name_a} vs {self.name_b}', 'Round': str(r['index'] + 1),
                           'White': r['white'], 'Black': r['black'],
                           'Termination': (r['reason'] or '').splitlines()[0]}
                start_fen = r['start_fen'] if r['start_fen'] != Board().fen() else None
                f.write(pgn(r['san'], headers, result_string(r['winner']), start_fen=start_fen,
                            start_fullmove=r['start_fullmove'], black_starts=r['black_starts']))
                f.write('\n')
        print(f'PGN saved to {path}')

    def save_csv(self, path):
        fields = ['game', 'white', 'black', 'result', 'reason', 'plies', 'duration_s',
                  'avg_move_time_s', 'start_fen', 'moves']
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(fields)
            for r in self.results:
                avg = sum(r['move_times']) / len(r['move_times']) if r['move_times'] else 0
                w.writerow([r['index'] + 1, r['white'], r['black'], result_string(r['winner']),
                            (r['reason'] or '').splitlines()[0], r['plies'], f"{r['duration']:.2f}",
                            f'{avg:.3f}', r['start_fen'], ' '.join(r['uci'])])
        print(f'CSV saved to {path}')

    def save_json(self, path, score):
        data = {'bot_a': self.name_a, 'bot_b': self.name_b, 'depth': self.depth,
                'summary': {k: (v if v not in (float('inf'), float('-inf')) else str(v))
                            for k, v in score.items()},
                'games': self.results}
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=1, default=str)
        print(f'JSON saved to {path}')


def _parse_kwargs(pairs):
    out = {}
    for pair in pairs or []:
        key, value = pair.split('=', 1)
        for conv in (int, float):
            try:
                value = conv(value)
                break
            except ValueError:
                pass
        else:
            if value.lower() in ('true', 'false'):
                value = value.lower() == 'true'
            elif value.lower() == 'none':
                value = None
        if key.startswith('eval.'):
            # eval.<name>=value -> eval_params={'<name>': value} (bot v7 tuning)
            out.setdefault('eval_params', {})[key[5:]] = value
        elif key.startswith('feat.'):
            # feat.<name>=false -> features={'<name>': False} (bot v8 ablations)
            out.setdefault('features', {})[key[5:]] = value
        else:
            out[key] = value
    return out


def main():
    p = argparse.ArgumentParser(description='Play a series of bot-vs-bot games.')
    p.add_argument('--a', default='v7', choices=BOT_SPECS)
    p.add_argument('--b', default='v6', choices=BOT_SPECS)
    p.add_argument('--a-arg', action='append',
                   help='constructor argument for bot A, key=value (weights: eval.<name>=value; v8 features: feat.<name>=false)')
    p.add_argument('--b-arg', action='append', help='constructor argument for bot B, key=value')
    p.add_argument('--a-name', help='display name of bot A (default: its spec)')
    p.add_argument('--b-name', help='display name of bot B (needed when both specs are equal)')
    p.add_argument('--games', type=int, default=20)
    p.add_argument('--depth', type=int, default=3)
    p.add_argument('--max-moves', type=int, default=200, help='ply cap per game')
    p.add_argument('--opening-plies', type=int, default=4)
    p.add_argument('--openings', help='file with one FEN/EPD per line')
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--workers', type=int, default=1, help='parallel worker processes')
    p.add_argument('--show', action='store_true', help='watch the games in a window')
    p.add_argument('--log-eval', action='store_true', help='record each bot eval per move (JSON)')
    p.add_argument('--sprt-stop', action='store_true',
                   help='stop as soon as the SPRT accepts H0 or H1 (--games is the maximum)')
    p.add_argument('--sprt-bounds', default='0,10', help='SPRT elo0,elo1 (default 0,10)')
    p.add_argument('--pgn')
    p.add_argument('--csv')
    p.add_argument('--json')
    args = p.parse_args()

    mm = MatchManager(resolve_bot(args.a), resolve_bot(args.b), depth=args.depth,
                      name_a=args.a_name or args.a,
                      name_b=args.b_name or (args.b if args.b != args.a or args.a_name else args.b + "'"),
                      max_moves=args.max_moves,
                      opening_plies=args.opening_plies, seed=args.seed,
                      a_kwargs=_parse_kwargs(args.a_arg), b_kwargs=_parse_kwargs(args.b_arg),
                      openings_file=args.openings, log_eval=args.log_eval)
    mm.sprt_bounds = tuple(float(x) for x in args.sprt_bounds.split(','))
    mm.run_series(args.games, workers=args.workers, show=args.show,
                  pgn_path=args.pgn, csv_path=args.csv, json_path=args.json,
                  sprt_stop=args.sprt_stop)


if __name__ == '__main__':
    main()
