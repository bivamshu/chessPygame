"""Scripted play-test of both GUIs: feeds real mouse/keyboard events into the
unmodified main loops (src/main.py and src/match_gui.py) and saves screenshots.

Usage (from the repo root):
    python tools/gui_playtest.py [--stockfish PATH] [--out DIR] [--headless]

Without --headless the windows are visible while the script plays. Screenshots
go to DIR (default: playtest_screens/). The script exits non-zero if a check fails.
"""
import argparse
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')


class Driver:
    """Replaces pygame.event.get with a scripted sequence of steps.

    Each step is a callable(app) -> list of events (or None to wait a frame and
    call the same step again; True to advance without events).
    """

    def __init__(self, pygame, app, steps, out_dir, timeout=600):
        self.pg = pygame
        self.app = app
        self.steps = list(steps)
        self.out = out_dir
        self.deadline = time.time() + timeout
        self.real_get = pygame.event.get
        self.failures = []

    def get(self, *args, **kwargs):
        self.real_get()                       # keep the OS window responsive
        if time.time() > self.deadline:
            self.failures.append('timeout in step: ' + getattr(self.steps[0], '__name__', '?'))
            return [self.pg.event.Event(self.pg.QUIT)]
        if not self.steps:
            return [self.pg.event.Event(self.pg.QUIT)]
        try:
            result = self.steps[0](self.app)
        except AssertionError as exc:
            self.failures.append(f'{getattr(self.steps[0], "__name__", "?")}: {exc}')
            return [self.pg.event.Event(self.pg.QUIT)]
        if result is None:
            return []
        self.steps.pop(0)
        return [] if result is True else result

    # ---- event helpers ----
    def click(self, pos):
        pg = self.pg
        return [pg.event.Event(pg.MOUSEBUTTONDOWN, pos=pos, button=1),
                pg.event.Event(pg.MOUSEBUTTONUP, pos=pos, button=1)]

    def key(self, key, mod=0, unicode=''):
        return [self.pg.event.Event(self.pg.KEYDOWN, key=key, mod=mod, unicode=unicode)]

    def button(self, app, action):
        for rect, a in app.buttons:
            if a == action:
                return self.click(rect.center)
        raise AssertionError(f'button {action} not on screen')

    def shot(self, name):
        def step(app):
            self.pg.image.save(app.screen, os.path.join(self.out, name + '.png'))
            print('  screenshot', name)
            return True
        step.__name__ = 'shot_' + name
        return step


def square_center(game, row, col):
    return game.square_center(row, col)


def sq(name):
    """'e2' -> (row, col)"""
    return 8 - int(name[1]), ord(name[0]) - 97


# ======================================================================
# main GUI
# ======================================================================

def play_main(pygame, out):
    import main
    import puzzles
    main.GAMES_DIR = out            # keep test files out of games/
    puzzles.PROGRESS_DB = os.path.join(out, 'training.sqlite')   # not the player's progress
    if os.path.exists(puzzles.PROGRESS_DB):
        os.remove(puzzles.PROGRESS_DB)
    app = main.Main()
    d = Driver(pygame, app, [], out)
    pg = pygame
    state = {}

    def drag(frm, to):
        def step(app):
            g = app.game
            a, b = square_center(g, *sq(frm)), square_center(g, *sq(to))
            return [pg.event.Event(pg.MOUSEBUTTONDOWN, pos=a, button=1),
                    pg.event.Event(pg.MOUSEMOTION, pos=b, rel=(0, 0), buttons=(1, 0, 0)),
                    pg.event.Event(pg.MOUSEBUTTONUP, pos=b, button=1)]
        step.__name__ = f'drag_{frm}{to}'
        return step

    def right_drag(frm, to):
        def step(app):
            g = app.game
            return [pg.event.Event(pg.MOUSEBUTTONDOWN, pos=square_center(g, *sq(frm)), button=3),
                    pg.event.Event(pg.MOUSEBUTTONUP, pos=square_center(g, *sq(to)), button=3)]
        return step

    def click_square(name):
        def step(app):
            return d.click(square_center(app.game, *sq(name)))
        step.__name__ = 'click_' + name
        return step

    def press(action):
        def step(app):
            return d.button(app, action)
        step.__name__ = f'button_{action}'
        return step

    def wait_bot(app):
        if app.is_bot_turn() and not app.result_text:
            return None
        return True

    def expect(cond, msg):
        def step(app):
            assert cond(app), msg
            print('  ok:', msg)
            return True
        step.__name__ = 'expect'
        return step

    def wait(seconds):
        def step(app):
            state.setdefault(id(step), time.time())
            return True if time.time() - state[id(step)] > seconds else None
        return step

    def load(fen):
        def step(app):
            app.game.board.load_fen(fen)
            app.san_moves = []
            return True
        return step

    def wait_puzzle(app):
        return True if app.mode.can_move() or app.mode.finished else None

    def solve(app):
        """Drag the next solution move; stay on this step until the puzzle is over."""
        pm = app.mode
        if pm.finished:
            return True
        if app.pending_promotion:
            want = {'q': 'queen', 'r': 'rook', 'b': 'bishop', 'n': 'knight'}[pm.puzzle.moves[pm.index][4]]
            pos = [r for r, n in app.promo_rects if n == want][0].center
            app.handle_board_down(pos)
        elif pm.can_move():
            uci = pm.puzzle.moves[pm.index]
            for event in drag(uci[:2], uci[2:4])(app):
                if event.type == pg.MOUSEBUTTONDOWN:
                    app.handle_board_down(event.pos)
                elif event.type == pg.MOUSEBUTTONUP:
                    app.handle_board_up(event.pos)
        return None

    puzzle_steps = [
        press(('open', 'hub')),
        d.shot('12a_training_hub'),
        press(('open', 'puzzles')),
        d.shot('12_puzzle_menu'),
        press(('mode', ('theme', 'fork'))),
        wait_puzzle,
        d.shot('13_puzzle_start'),
        solve,
        expect(lambda a: a.mode.outcome is True and a.mode.store.rating > 1000,
               'puzzle solved, rating went up'),
        d.shot('14_puzzle_solved'),
        press(('mode', ('next', None))),
        wait_puzzle,
        press(('mode', ('hint', None))),
        press(('mode', ('hint', None))),
        d.shot('15_puzzle_hint'),
        press(('mode', ('solution', None))),
        lambda a: True if a.mode.finished else None,
        expect(lambda a: a.mode.outcome is False, 'hint and solution count as a miss'),
        d.shot('16_puzzle_missed'),
        press(('mode', ('menu', None))),
        d.shot('17_puzzle_menu_stats'),
        press(('mode', ('home', None))),
        press(('menu', None)),
        expect(lambda a: a.state == 'home', 'back to the home screen'),
    ]

    steps = [
        wait(0.3),
        d.shot('01_home'),
        press(('set', ('mode', 'bot'))), press(('set', ('color', 'black'))),
        press(('set', ('difficulty', 'easy'))), press(('set', ('time', '3+2'))),
        d.shot('02_home_configured'),
        press(('start', None)),
        expect(lambda a: a.game.flipped and a.bot_color == 'white', 'playing black: board flipped, bot is white'),
        wait_bot,
        expect(lambda a: len(a.san_moves) == 1, 'bot (white) made the first move'),
        d.shot('03_bot_opened_flipped'),
        click_square('e7'),
        d.shot('04_selected_e7_click_to_move'),
        click_square('e5'),
        expect(lambda a: a.san_moves[1] == 'e5', 'click-to-move played e5'),
        wait_bot,
        drag('d7', 'd6'),
        expect(lambda a: a.san_moves[3] == 'd6', 'drag played d6'),
        wait_bot,
        d.shot('05_after_moves_panel'),
        wait(1.2),
        press(('undo', None)),
        expect(lambda a: len(a.san_moves) == 3 and a.game.next_player == 'black', 'undo took back 2 plies'),
        press(('flip', None)),
        expect(lambda a: not a.game.flipped, 'flip button'),
        d.shot('06_after_undo_flipped'),
        press(('flip', None)),
        press(('save', None)),
        expect(lambda a: a.status.startswith('Saved'), 'save PGN'),
        press(('resign', None)),
        expect(lambda a: a.result_code == '1-0', 'resign as black -> 1-0'),
        d.shot('07_resigned_overlay'),
        click_square('e4'),
        expect(lambda a: a.show_overlay, 'clicking the result card itself keeps it open'),
        press(('review', None)),
        expect(lambda a: not a.show_overlay, 'Review closes the result card'),
        press(('nav', 'first')),
        expect(lambda a: a.view_ply == 0, 'review: jump to the start'),
        press(('nav', 'next')),
        d.shot('07b_review_mode'),
        expect(lambda a: a.view_ply == 1 and not a.human_can_move(), 'review: step forward, board locked'),
        click_square('e4'),
        expect(lambda a: a.view_ply is None, 'board click returns to the live position'),
        press(('menu', None)),

        # ---- PvP: check marker, promotion picker, castling, mate ----
        press(('set', ('mode', 'pvp'))), press(('set', ('time', 'none'))),
        press(('start', None)),
        load('r3k3/1P6/8/8/8/8/8/R3K2R w KQq - 0 1'),
        drag('e1', 'g1'),
        expect(lambda a: a.san_moves[-1] == 'O-O', 'castling by drag'),
        drag('e8', 'd8'),
        drag('b7', 'a8'),
        expect(lambda a: a.pending_promotion is not None, 'promotion picker opened'),
        d.shot('08_promotion_picker'),
        lambda a: d.click([r for r, n in a.promo_rects if n == 'rook'][0].center),
        expect(lambda a: a.san_moves[-1] == 'bxa8=R+', 'underpromotion to rook with check'),
        d.shot('09_check_marker'),
        press(('menu', None)),
        press(('start', None)),
        right_drag('e2', 'e4'), right_drag('d5', 'd5'),
        expect(lambda a: a.game.arrows == {(sq('e2'), sq('e4'))} and a.game.marks == {sq('d5')},
               'right-drag arrow and right-click mark'),
        d.shot('09b_arrow_and_mark'),
        drag('f2', 'f3'), drag('e7', 'e5'), drag('g2', 'g4'), drag('d8', 'h4'),
        expect(lambda a: a.result_text == 'Checkmate - Black wins', "fool's mate detected"),
        d.shot('10_checkmate'),
        lambda a: d.key(pg.K_t),
        press(('review', None)),
        expect(lambda a: not a.show_overlay, 'result card closed'),
        d.shot('11_final_position_theme'),
        press(('menu', None)),
    ]
    if os.path.exists(puzzles.PUZZLE_DB):
        steps += puzzle_steps
    else:
        print('  puzzle steps skipped (library not built)')
    d.steps = steps
    pygame.event.get = d.get
    try:
        app.mainloop()
    finally:
        pygame.event.get = d.real_get
    return d.failures


# ======================================================================
# training modes (openings, endgames, strategy, review)
# ======================================================================

def play_training(pygame, out, stockfish):
    import main
    import puzzles
    import review_mode
    main.GAMES_DIR = review_mode.GAMES_DIR = out
    puzzles.PROGRESS_DB = os.path.join(out, 'training2.sqlite')
    if os.path.exists(puzzles.PROGRESS_DB):
        os.remove(puzzles.PROGRESS_DB)
    if stockfish:
        os.environ['STOCKFISH_PATH'] = stockfish
    with open(os.path.join(out, 'sample.pgn'), 'w') as f:
        f.write('[White "Human"]\n[Black "Bot"]\n[Result "0-1"]\n\n'
                '1. e4 e5 2. Nf3 Nc6 3. Bc4 Nd4 4. Nxe5 Qg5 5. Nxf7 Qxg2 6. Rf1 Qxe4+ 7. Be2 Nf3# 0-1\n')
    app = main.Main()
    d = Driver(pygame, app, [], out, timeout=120)
    pg = pygame

    def press(name, value=None):
        def step(app):
            return d.button(app, (name, value))
        step.__name__ = f'press_{name}_{value}'
        return step

    def mode(name, value=None):
        return press('mode', (name, value))

    def expect(cond, msg):
        def step(app):
            assert cond(app.mode), msg
            print('  ok:', msg)
            return True
        return step

    def until(cond):
        step = lambda app: True if cond(app.mode) else None    # noqa: E731
        step.__name__ = 'until'
        return step

    def drag(app, uci):
        a, b = (app.game.square_center(*sq(uci[i:i + 2])) for i in (0, 2))
        return [pg.event.Event(pg.MOUSEBUTTONDOWN, pos=a, button=1),
                pg.event.Event(pg.MOUSEBUTTONUP, pos=b, button=1)]

    def move(uci):
        def step(app):
            return drag(app, uci) if app.mode.can_move() else None
        step.__name__ = 'move_' + uci
        return step

    def type_text(text):
        return lambda app: [e for ch in text for e in d.key(0, unicode=ch)]

    italian = 'e2e4 e7e5 g1f3 b8c6 f1c4'
    d.steps = [
        press('open', 'hub'), press('open', 'openings'),
        d.shot('30_openings'),
        type_text('italian game'),
        mode('family', 'Italian Game'),
        d.shot('31_opening_family'),
        mode('line', italian),
        expect(lambda m: m.learning, 'a new line is shown first'),
        move('e2e4'), move('g1f3'),
        until(lambda m: m.can_move()), d.shot('32_opening_learn'),
        move('f1c4'),
        until(lambda m: not m.learning),
        move('e2e4'), move('f1c4'),
        expect(lambda m: m.missed, 'a wrong move in the recall is a miss'),
        d.shot('33_opening_wrong'),
        move('g1f3'), move('f1c4'),
        expect(lambda m: m.done, 'line finished'),
        mode('back'),
        expect(lambda m: m.boxes['white'][italian] == (0, True), 'the missed line is due again'),
        mode('families'), press('open', 'hub'),

        press('open', 'strategy'),
        d.shot('34_strategy'),
        mode('structure', 'carlsbad'),
        d.shot('35_structure'),
        mode('back'),
    ]
    if stockfish:
        def guess(app):
            return drag(app, app.mode.next_node().move.uci()) if app.mode.can_move() else None

        d.steps += [
            mode('random'),
            guess,
            expect(lambda m: m.points == 3, 'the game move scores 3'),
            until(lambda m: m.can_move()),
            lambda app: drag(app, next(u for u in (x.uci() for x in app.mode.node.board().legal_moves)
                                       if len(u) == 4 and u != app.mode.next_node().move.uci())),
            until(lambda m: m.possible == 6),
            d.shot('36_guess'),
            mode('back'), press('open', 'hub'),

            press('open', 'endgames'),
            d.shot('37_endgames'),
            mode('stage', 'Pawn endings'), mode('start', 'kp_sixth'),
            until(lambda m: m.can_move() and m.best_move()),
            d.shot('38_endgame'),
            move('e6d5'),
            until(lambda m: m.outcome == 'slip'),
            d.shot('39_endgame_slip'),
            mode('takeback'),
            until(lambda m: m.can_move()), mode('hint'),
            expect(lambda m: m.app.game.arrows and not m.clean, 'take back, then a hint'),
            mode('back'), press('open', 'hub'),

            press('open', 'review'),
            lambda app: d.button(app, ('mode', ('file', os.path.join(out, 'sample.pgn')))),
            until(lambda m: m.screen == 'result'),
            d.shot('40_review'),
            expect(lambda m: m.errors_of('white') and m.puzzle_errors(), 'mistakes found'),
            mode('add'),
            expect(lambda m: m.added > 0, 'mistakes added to the puzzle queue'),
            mode('back'), press('open', 'hub'), press('open', 'puzzles'),
            expect(lambda m: m.due > 0, 'they are due for review'),
            mode('review'),
            until(lambda m: m.can_move()),
            d.shot('41_own_mistake'),
            lambda app: drag(app, app.mode.puzzle.moves[1]),
            until(lambda m: m.finished),
            expect(lambda m: m.outcome is True, 'own mistake solved'),
            mode('menu'), mode('home'),
        ]
    else:
        print('  engine steps skipped (no --stockfish / STOCKFISH_PATH)')
        d.steps += [press('open', 'hub')]
    d.steps += [
        press('open', 'strategy'), mode('structure', 'iqp'), mode('play', 'white'),
        lambda app: drag(app, 'f1e1'),
        lambda app: True if len(app.san_moves) >= 2 else None,
        press('resign', None),
        d.shot('42_structure_game'),
    ]
    if stockfish:
        d.steps += [press('analyse', None), until(lambda m: m.screen == 'result'),
                    d.shot('43_review_from_position')]
    pygame.event.get = d.get
    try:
        app.mainloop()
    finally:
        pygame.event.get = d.real_get
    return d.failures


# ======================================================================
# match GUI
# ======================================================================

def play_match_gui(pygame, out, stockfish):
    import match_gui
    match_gui.SETTINGS_FILE = os.path.join(out, 'match_gui_settings.json')
    match_gui.GAMES_DIR = out
    app = match_gui.MatchGUI()
    d = Driver(pygame, app, [], out, timeout=900)
    pg = pygame

    def press(action):
        def step(app):
            return d.button(app, action)
        step.__name__ = f'button_{action}'
        return step

    def type_path(app):
        events = d.click([r for r, a in app.buttons if a == ('focus_path', None)][0].center)
        for _ in range(len(app.settings['path']) + 1):
            events += d.key(pg.K_BACKSPACE)
        for ch in stockfish:
            events += d.key(0, unicode=ch)
        events += d.key(pg.K_RETURN)
        return events

    def wait_finished(app):
        if app.state == 'running':
            if app.live_plies == 20 and not os.path.exists(os.path.join(out, '21_match_running.png')):
                pg.image.save(app.screen, os.path.join(out, '21_match_running.png'))
                print('  screenshot 21_match_running')
            return None
        return True

    def expect(cond, msg):
        def step(app):
            assert cond(app), msg
            print('  ok:', msg)
            return True
        return step

    def configure(app):
        app.settings.update(bot='v7', bot_depth=4, bot_time=0.5, limit='elo', elo=1320,
                            movetime=0.05, games=2, openings='suite')
        return True

    d.steps = [
        configure,
        type_path,
        expect(lambda a: a.settings['path'] == stockfish, 'typed the Stockfish path'),
        d.shot('20_match_setup'),
        press(('start', None)),
        expect(lambda a: a.state == 'running', 'match started'),
        wait_finished,
        expect(lambda a: len(a.results) == 2 and sum(a.tally()[:3]) == 2, '2 games tallied'),
        d.shot('22_match_finished'),
    ]
    pygame.event.get = d.get
    try:
        app.mainloop()
    finally:
        pygame.event.get = d.real_get
    if not d.failures:
        w, dr, l, e = app.tally()
        print(f'  v7 vs Stockfish 1320: +{w} ={dr} -{l} (errors {e}); saved {app.saved_files}')
    return d.failures


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--stockfish', default=os.environ.get('STOCKFISH_PATH'))
    p.add_argument('--out', default=os.path.join(ROOT, 'playtest_screens'))
    p.add_argument('--headless', action='store_true')
    p.add_argument('--part', choices=['main', 'training', 'match'], help='run only this part')
    args = p.parse_args()
    if args.headless:
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
    os.makedirs(args.out, exist_ok=True)
    sys.path.insert(0, SRC)
    os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    import pygame

    failures = []
    if args.part in (None, 'main'):
        print('main GUI play-test')
        failures += play_main(pygame, args.out)
    if args.part in (None, 'training'):
        print('training modes play-test')
        failures += play_training(pygame, args.out, args.stockfish)
    if args.part not in (None, 'match'):
        pass
    elif args.stockfish:
        print('match GUI play-test (real Stockfish)')
        failures += play_match_gui(pygame, args.out, args.stockfish)
    else:
        print('match GUI play-test skipped (no --stockfish / STOCKFISH_PATH)')
    if failures:
        print('FAILED:\n  ' + '\n  '.join(failures))
        sys.exit(1)
    print('PLAY-TEST PASSED')


if __name__ == '__main__':
    main()
