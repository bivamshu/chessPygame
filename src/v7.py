"""Bot v7.

Search: iterative deepening with a time limit, principal variation search
(negamax + alpha-beta), transposition table (Zobrist keys from Board),
check extension, null-move pruning, late move reductions, repetition / 50-move
draw detection, quiescence search on captures and promotions that searches all
evasions when in check.

Move ordering: transposition-table move, MVV-LVA captures, promotions, killer
moves, history heuristic.

Evaluation (tapered between middlegame and endgame by material phase):
material, piece-square tables (separate endgame king table), pawn structure
(doubled / isolated / passed), bishop pair, mobility, rooks on open files,
king safety (pawn shield, open files, attacked king-zone squares; middlegame
only).

Extras: small opening book (book.py), optional randomness among near-best
moves.
"""
import random
import time

from piece import Pawn, Knight, Bishop, Rook, Queen, King
from board import opponent, KNIGHT_TARGETS, KING_TARGETS, DIAG_RAYS, ORTH_RAYS

MATE_SCORE = 1_000_000
MATE_THRESHOLD = MATE_SCORE - 1000
INF = float('inf')

EXACT, LOWER, UPPER = 0, 1, 2
TT_MAX_ENTRIES = 500_000
QUIESCENCE_MAX_DEPTH = 6
NULL_MOVE_R = 2

VALUE = {Pawn: 100, Knight: 320, Bishop: 330, Rook: 500, Queen: 900, King: 0}
PHASE_WEIGHT = {Knight: 1, Bishop: 1, Rook: 2, Queen: 4}
MAX_PHASE = 24

# Piece-square tables from white's point of view (row 0 = rank 8).
PAWN_PST = [
    [0, 0, 0, 0, 0, 0, 0, 0],
    [50, 50, 50, 50, 50, 50, 50, 50],
    [10, 10, 20, 30, 30, 20, 10, 10],
    [5, 5, 10, 25, 25, 10, 5, 5],
    [0, 0, 0, 20, 20, 0, 0, 0],
    [5, -5, -10, 0, 0, -10, -5, 5],
    [5, 10, 10, -20, -20, 10, 10, 5],
    [0, 0, 0, 0, 0, 0, 0, 0]]
PAWN_PST_EG = [
    [0, 0, 0, 0, 0, 0, 0, 0],
    [80, 80, 80, 80, 80, 80, 80, 80],
    [50, 50, 50, 50, 50, 50, 50, 50],
    [30, 30, 30, 30, 30, 30, 30, 30],
    [20, 20, 20, 20, 20, 20, 20, 20],
    [10, 10, 10, 10, 10, 10, 10, 10],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0]]
KNIGHT_PST = [
    [-50, -40, -30, -30, -30, -30, -40, -50],
    [-40, -20, 0, 0, 0, 0, -20, -40],
    [-30, 0, 10, 15, 15, 10, 0, -30],
    [-30, 5, 15, 20, 20, 15, 5, -30],
    [-30, 0, 15, 20, 20, 15, 0, -30],
    [-30, 5, 10, 15, 15, 10, 5, -30],
    [-40, -20, 0, 5, 5, 0, -20, -40],
    [-50, -40, -30, -30, -30, -30, -40, -50]]
BISHOP_PST = [
    [-20, -10, -10, -10, -10, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 10, 10, 5, 0, -10],
    [-10, 5, 5, 10, 10, 5, 5, -10],
    [-10, 0, 10, 10, 10, 10, 0, -10],
    [-10, 10, 10, 10, 10, 10, 10, -10],
    [-10, 5, 0, 0, 0, 0, 5, -10],
    [-20, -10, -10, -10, -10, -10, -10, -20]]
ROOK_PST = [
    [0, 0, 0, 0, 0, 0, 0, 0],
    [5, 10, 10, 10, 10, 10, 10, 5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [0, 0, 0, 5, 5, 0, 0, 0]]
QUEEN_PST = [
    [-20, -10, -10, -5, -5, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 5, 5, 5, 0, -10],
    [-5, 0, 5, 5, 5, 5, 0, -5],
    [0, 0, 5, 5, 5, 5, 0, -5],
    [-10, 5, 5, 5, 5, 5, 0, -10],
    [-10, 0, 5, 0, 0, 0, 0, -10],
    [-20, -10, -10, -5, -5, -10, -10, -20]]
KING_PST_MG = [
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-20, -30, -30, -40, -40, -30, -30, -20],
    [-10, -20, -20, -20, -20, -20, -20, -10],
    [20, 20, 0, 0, 0, 0, 20, 20],
    [20, 30, 10, 0, 0, 10, 30, 20]]
KING_PST_EG = [
    [-50, -40, -30, -20, -20, -30, -40, -50],
    [-30, -20, -10, 0, 0, -10, -20, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -30, 0, 0, 0, 0, -30, -30],
    [-50, -30, -30, -30, -30, -30, -30, -50]]

PST_MG = {Pawn: PAWN_PST, Knight: KNIGHT_PST, Bishop: BISHOP_PST, Rook: ROOK_PST,
          Queen: QUEEN_PST, King: KING_PST_MG}
PST_EG = {Pawn: PAWN_PST_EG, Knight: KNIGHT_PST, Bishop: BISHOP_PST, Rook: ROOK_PST,
          Queen: QUEEN_PST, King: KING_PST_EG}

PASSED_PAWN_BONUS_MG = [0, 60, 40, 25, 15, 10, 5, 0]   # index = ranks to go (row for white)
PASSED_PAWN_BONUS_EG = [0, 150, 100, 60, 35, 20, 10, 0]
DOUBLED_PAWN = 15
ISOLATED_PAWN = 12
BISHOP_PAIR = 30
ROOK_OPEN_FILE = 20
ROOK_SEMI_OPEN_FILE = 10
MOBILITY_WEIGHT = {Knight: 4, Bishop: 4, Rook: 2, Queen: 1}

# Tunable evaluation weights (centipawns). Override per bot with
# IntelligentBot(..., eval_params={'king_zone_attack': 15}) to A/B test them.
DEFAULT_EVAL_PARAMS = {
    'doubled_pawn': DOUBLED_PAWN,
    'isolated_pawn': ISOLATED_PAWN,
    'bishop_pair': BISHOP_PAIR,
    'rook_open_file': ROOK_OPEN_FILE,
    'rook_semi_open_file': ROOK_SEMI_OPEN_FILE,
    'mobility_scale': 1.0,          # multiplies MOBILITY_WEIGHT
    'passed_pawn_scale': 1.0,       # multiplies the passed-pawn tables
    'king_zone_attack': 10,         # per attacked square next to the king
    'king_shield_near': 20,         # own pawn directly in front of the king
    'king_shield_far': 10,          # own pawn two squares in front
    'king_shield_missing': 15,      # no shield pawn on a file next to the king
    'king_open_file': 25,
    'king_semi_open_file': 15,
}
PROMO_ORDER = {'queen': 9000, 'knight': 300, 'rook': 200, 'bishop': 100}


class SearchTimeout(Exception):
    pass


class IntelligentBot:
    def __init__(self, board, depth=4, time_limit=None, use_book=True, randomness=0, seed=None,
                 max_time=None, eval_params=None):
        """
        depth       maximum search depth (plies)
        time_limit  target seconds per move (None = no limit, search to `depth`).
                    Time management decides when to stop between iterations:
                    stable best move -> stop early, changing best move -> use more.
        max_time    hard limit in seconds (default: time_limit). Set it above
                    time_limit to let unstable positions overrun the target.
        use_book    play from the opening book when possible
        randomness  centipawns: pick randomly among root moves within this margin
                    of the best move (0 = deterministic)
        """
        self.board = board
        self.depth = depth
        self.time_limit = time_limit
        self.max_time = max_time
        self.set_eval_params(eval_params)
        self.use_book = use_book
        self.randomness = randomness
        self.rng = random.Random(seed)
        self.color = None
        self.tt = {}
        self.killers = {}
        self.history = {}
        self.nodes = 0
        self.deadline = None
        self.last_info = {}
        self._partial = None

    # ==================================================================
    # public API
    # ==================================================================

    def select_move(self, color, return_eval=False, time_limit=None, max_time=None):
        self.color = color
        board = self.board
        start = time.perf_counter()
        limit = time_limit if time_limit is not None else self.time_limit
        hard = max_time if max_time is not None else self.max_time
        hard = max(hard, limit) if (hard and limit) else (hard or limit)
        self.deadline = start + hard if hard else None
        self.nodes = 0
        self.killers = {}
        self.history = {}
        if len(self.tt) > TT_MAX_ENTRIES:
            self.tt.clear()

        if self.use_book:
            from book import book_move
            piece, move = book_move(board, self.rng)
            if move is not None:
                self.last_info = {'depth': 0, 'score': 0, 'nodes': 0, 'book': True,
                                  'time': time.perf_counter() - start}
                return (piece, move, 0) if return_eval else (piece, move)

        root_moves = board.get_all_valid_moves(color)
        if not root_moves:
            return (None, None, 0) if return_eval else (None, None)
        if len(root_moves) == 1:
            # forced move: no need to think
            self.last_info = {'depth': 0, 'score': 0, 'nodes': 0, 'book': False,
                              'time': time.perf_counter() - start, 'forced': True}
            piece, move = root_moves[0]
            return (piece, move, 0) if return_eval else (piece, move)

        best = (root_moves[0][0], root_moves[0][1])
        best_score = 0
        completed_depth = 0
        stable = 0            # consecutive iterations with the same best move
        changes = 0           # best-move changes so far
        partial_used = False
        for depth in range(1, self.depth + 1):
            self._partial = None
            try:
                piece, move, score = self._search_root(root_moves, depth, color)
            except SearchTimeout:
                # use the best move of the unfinished iteration if at least the
                # previous best (searched first) has been fully re-searched
                if self._partial is not None:
                    piece, move, score = self._partial
                    if move != best[1]:
                        partial_used = True
                    best, best_score = (piece, move), score
                break
            if depth > 1:
                if move == best[1]:
                    stable += 1
                else:
                    stable = 0
                    changes += 1
            best, best_score, completed_depth = (piece, move), score, depth
            # move the best move to the front for the next iteration
            root_moves.sort(key=lambda pm: pm[1] != move)
            if abs(score) >= MATE_THRESHOLD:
                break  # forced mate found, deeper search cannot improve
            if limit and self._should_stop(time.perf_counter() - start, limit, stable, changes):
                break

        self.last_info = {'depth': completed_depth, 'score': best_score, 'nodes': self.nodes,
                          'book': False, 'time': time.perf_counter() - start,
                          'best_move_changes': changes, 'partial_iteration_used': partial_used}
        if return_eval:
            return best[0], best[1], best_score
        return best

    def set_eval_params(self, overrides=None):
        unknown = set(overrides or {}) - set(DEFAULT_EVAL_PARAMS)
        if unknown:
            raise ValueError(f'unknown eval params: {sorted(unknown)}')
        p = dict(DEFAULT_EVAL_PARAMS, **(overrides or {}))
        self.eval_params = p
        self._mobility_weight = {t: w * p['mobility_scale'] for t, w in MOBILITY_WEIGHT.items()}
        self._passed_mg = [round(v * p['passed_pawn_scale']) for v in PASSED_PAWN_BONUS_MG]
        self._passed_eg = [round(v * p['passed_pawn_scale']) for v in PASSED_PAWN_BONUS_EG]

    @staticmethod
    def _should_stop(elapsed, limit, stable, changes):
        """Decide between iterations whether to start another one.

        The next iteration usually takes several times longer than the last
        one, so by default we stop once half the target time is used. A best
        move that keeps changing earns more time; a stable one stops earlier.
        """
        factor = 0.5
        if stable >= 3:
            factor = 0.3
        elif stable >= 2:
            factor = 0.4
        if changes and stable == 0:
            factor = 0.75        # best move just changed: look deeper
        return elapsed > limit * factor

    # ==================================================================
    # search
    # ==================================================================

    def _check_time(self):
        self.nodes += 1
        if self.deadline and (self.nodes & 127) == 0 and time.perf_counter() > self.deadline:
            raise SearchTimeout()

    def _search_root(self, root_moves, depth, color):
        board = self.board
        alpha, beta = -INF, INF
        scored = []
        best_score = -INF
        for i, (piece, move) in enumerate(root_moves):
            board.make_move(piece, move)
            board.next_turn()
            try:
                window_alpha = alpha - self.randomness if self.randomness else alpha
                if i == 0:
                    score = -self.negamax(depth - 1, -beta, -window_alpha, opponent(color), 1, True)
                else:
                    score = -self.negamax(depth - 1, -window_alpha - 1, -window_alpha,
                                          opponent(color), 1, True)
                    if window_alpha < score:
                        score = -self.negamax(depth - 1, -beta, -window_alpha, opponent(color), 1, True)
            finally:
                board.prev_turn()
                board.unmake_move()
            scored.append((score, piece, move))
            if score > best_score:
                self._partial = (piece, move, score)
                best_score = score
            if score > alpha:
                alpha = score

        scored.sort(key=lambda t: t[0], reverse=True)
        if self.randomness and abs(best_score) < MATE_THRESHOLD:
            candidates = [t for t in scored if t[0] >= best_score - self.randomness]
            score, piece, move = self.rng.choice(candidates)
            return piece, move, score
        score, piece, move = scored[0]
        return piece, move, score

    def negamax(self, depth, alpha, beta, color, ply, allow_null):
        board = self.board
        self._check_time()

        # draws by repetition (one repetition is enough inside the search) / 50 moves
        if board.halfmove_clock >= 100 or board.repetition_count() >= 2:
            return 0

        in_check = board.in_check(color)
        if in_check:
            depth += 1  # check extension

        if depth <= 0:
            return self.quiescence(alpha, beta, color, ply, 0)

        key = board.key_history[-1]
        alpha_orig = alpha
        tt_move = None
        entry = self.tt.get(key)
        if entry is not None:
            e_depth, e_score, e_flag, e_move = entry
            tt_move = e_move
            if e_depth >= depth:
                e_score = self._score_from_tt(e_score, ply)
                if e_flag == EXACT:
                    return e_score
                if e_flag == LOWER and e_score >= beta:
                    return e_score
                if e_flag == UPPER and e_score <= alpha:
                    return e_score

        # null-move pruning
        if (allow_null and not in_check and depth >= 3 and beta < MATE_THRESHOLD
                and self._has_non_pawn_material(color)):
            board.make_null_move()
            board.next_turn()
            try:
                score = -self.negamax(depth - 1 - NULL_MOVE_R, -beta, -beta + 1,
                                      opponent(color), ply + 1, False)
            finally:
                board.prev_turn()
                board.unmake_null_move()
            if score >= beta:
                return beta

        moves = board.get_all_valid_moves(color)
        if not moves:
            return -(MATE_SCORE - ply) if in_check else 0
        self._order(moves, tt_move, ply)

        best_score = -INF
        best_move_uci = None
        for i, (piece, move) in enumerate(moves):
            is_tactical = move.final.piece is not None or move.promotion is not None
            board.make_move(piece, move)
            board.next_turn()
            try:
                if i == 0:
                    score = -self.negamax(depth - 1, -beta, -alpha, opponent(color), ply + 1, True)
                else:
                    # late move reduction for quiet moves searched late
                    reduction = 1 if (depth >= 3 and i >= 4 and not is_tactical and not in_check) else 0
                    score = -self.negamax(depth - 1 - reduction, -alpha - 1, -alpha,
                                          opponent(color), ply + 1, True)
                    if alpha < score < beta or (reduction and score > alpha):
                        score = -self.negamax(depth - 1, -beta, -alpha, opponent(color), ply + 1, True)
            finally:
                board.prev_turn()
                board.unmake_move()

            if score > best_score:
                best_score = score
                best_move_uci = move.uci()
            if score > alpha:
                alpha = score
            if alpha >= beta:
                if not is_tactical:
                    self._store_killer(move, ply)
                    hk = (type(piece), piece.color, move.final.row, move.final.col)
                    self.history[hk] = self.history.get(hk, 0) + depth * depth
                break

        if best_score <= alpha_orig:
            flag = UPPER
        elif best_score >= beta:
            flag = LOWER
        else:
            flag = EXACT
        self.tt[key] = (depth, self._score_to_tt(best_score, ply), flag, best_move_uci)
        return best_score

    def quiescence(self, alpha, beta, color, ply, qdepth):
        board = self.board
        self._check_time()
        in_check = board.in_check(color)

        if in_check:
            # no stand-pat while in check: every evasion must be considered
            moves = board.get_all_valid_moves(color)
            if not moves:
                return -(MATE_SCORE - ply)
            if qdepth >= QUIESCENCE_MAX_DEPTH:
                return self.evaluate(color)
            best = -INF
        else:
            stand_pat = self.evaluate(color)
            if stand_pat >= beta or qdepth >= QUIESCENCE_MAX_DEPTH:
                return stand_pat
            if stand_pat > alpha:
                alpha = stand_pat
            best = stand_pat
            moves = [(p, m) for p, m in board.get_all_valid_moves(color)
                     if m.final.piece is not None or m.promotion == 'queen']
        self._order(moves, None, ply)

        for piece, move in moves:
            board.make_move(piece, move)
            board.next_turn()
            try:
                score = -self.quiescence(-beta, -alpha, opponent(color), ply + 1, qdepth + 1)
            finally:
                board.prev_turn()
                board.unmake_move()
            if score > best:
                best = score
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break
        return best

    # ------------------------------------------------------------------
    # move ordering
    # ------------------------------------------------------------------

    def _order(self, moves, tt_move, ply):
        killers = self.killers.get(ply, ())
        history = self.history

        def key(pm):
            piece, move = pm
            if tt_move is not None and move.uci() == tt_move:
                return 10_000_000
            score = 0
            if move.final.piece is not None:
                score += 100_000 + 10 * VALUE[type(move.final.piece)] - VALUE[type(piece)]
            if move.promotion:
                score += 50_000 + PROMO_ORDER[move.promotion]
            if score:
                return score
            if move in killers:
                return 40_000
            return history.get((type(piece), piece.color, move.final.row, move.final.col), 0)

        moves.sort(key=key, reverse=True)

    def _store_killer(self, move, ply):
        k = self.killers.setdefault(ply, [])
        if move not in k:
            k.insert(0, move)
            del k[2:]

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _score_to_tt(score, ply):
        if score >= MATE_THRESHOLD:
            return score + ply
        if score <= -MATE_THRESHOLD:
            return score - ply
        return score

    @staticmethod
    def _score_from_tt(score, ply):
        if score >= MATE_THRESHOLD:
            return score - ply
        if score <= -MATE_THRESHOLD:
            return score + ply
        return score

    def _has_non_pawn_material(self, color):
        for row in self.board.squares:
            for sq in row:
                p = sq.piece
                if p is not None and p.color == color and isinstance(p, (Knight, Bishop, Rook, Queen)):
                    return True
        return False

    # ==================================================================
    # evaluation
    # ==================================================================

    def evaluate(self, color=None):
        """Static evaluation in centipawns from `color`'s point of view."""
        color = color or self.color
        board = self.board
        squares = board.squares
        ep = self.eval_params
        mobility_weight = self._mobility_weight

        mg = [0, 0]   # index 0 = white, 1 = black
        eg = [0, 0]
        phase = 0
        pawn_files = [[0] * 8, [0] * 8]
        pawns = [[], []]
        bishops = [0, 0]
        kings = [board.find_king('white'), board.find_king('black')]
        rooks = [[], []]
        # squares next to each king; zone_hits[side] = enemy attacks on side's king zone
        zones = [set(KING_TARGETS[k[0]][k[1]]) if k else set() for k in kings]
        zone_hits = [0, 0]

        for r in range(8):
            row = squares[r]
            for c in range(8):
                p = row[c].piece
                if p is None:
                    continue
                side = 0 if p.color == 'white' else 1
                t = type(p)
                pr = r if side == 0 else 7 - r  # row from this side's point of view
                v = VALUE[t]
                mg[side] += v + PST_MG[t][pr][c]
                eg[side] += v + PST_EG[t][pr][c]
                phase += PHASE_WEIGHT.get(t, 0)
                if t is Pawn:
                    pawn_files[side][c] += 1
                    pawns[side].append((r, c))
                    ar = r - 1 if side == 0 else r + 1
                    enemy_zone = zones[1 - side]
                    if (ar, c - 1) in enemy_zone or (ar, c + 1) in enemy_zone:
                        zone_hits[1 - side] += 1
                elif t is not King:
                    if t is Bishop:
                        bishops[side] += 1
                    elif t is Rook:
                        rooks[side].append(c)
                    mob, hits = self._mobility(squares, r, c, t, p.color, zones[1 - side])
                    zone_hits[1 - side] += hits
                    mg[side] += mob * mobility_weight[t]
                    eg[side] += mob * mobility_weight[t]

        for side in (0, 1):
            enemy = 1 - side
            # pawn structure
            for f in range(8):
                n = pawn_files[side][f]
                if n > 1:
                    mg[side] -= ep['doubled_pawn'] * (n - 1)
                    eg[side] -= ep['doubled_pawn'] * (n - 1)
                if n:
                    left = pawn_files[side][f - 1] if f > 0 else 0
                    right = pawn_files[side][f + 1] if f < 7 else 0
                    if not left and not right:
                        mg[side] -= ep['isolated_pawn'] * n
                        eg[side] -= ep['isolated_pawn'] * n
            for (r, c) in pawns[side]:
                if self._is_passed(pawns[enemy], r, c, side):
                    to_go = r if side == 0 else 7 - r
                    mg[side] += self._passed_mg[to_go]
                    eg[side] += self._passed_eg[to_go]
            # bishop pair
            if bishops[side] >= 2:
                mg[side] += ep['bishop_pair']
                eg[side] += ep['bishop_pair']
            # rooks on open / semi-open files
            for f in rooks[side]:
                if not pawn_files[side][f]:
                    bonus = ep['rook_open_file'] if not pawn_files[enemy][f] else ep['rook_semi_open_file']
                    mg[side] += bonus
                    eg[side] += bonus // 2
            # king safety (middlegame term only)
            if kings[side]:
                mg[side] += (self._king_safety(kings[side], side, pawn_files)
                             - ep['king_zone_attack'] * zone_hits[side])

        phase = min(phase, MAX_PHASE)
        white = ((mg[0] - mg[1]) * phase + (eg[0] - eg[1]) * (MAX_PHASE - phase)) // MAX_PHASE
        return white if color == 'white' else -white

    @staticmethod
    def _is_passed(enemy_pawns, r, c, side):
        for (er, ec) in enemy_pawns:
            if abs(ec - c) <= 1:
                if side == 0 and er < r:
                    return False
                if side == 1 and er > r:
                    return False
        return True

    @staticmethod
    def _mobility(squares, r, c, t, color, enemy_zone):
        """(number of reachable squares, number of attacked enemy king-zone squares)."""
        count = hits = 0
        if t is Knight:
            for rr, cc in KNIGHT_TARGETS[r][c]:
                q = squares[rr][cc].piece
                if q is None or q.color != color:
                    count += 1
                if (rr, cc) in enemy_zone:
                    hits += 1
            return count, hits
        if t is Bishop:
            rays = DIAG_RAYS[r][c]
        elif t is Rook:
            rays = ORTH_RAYS[r][c]
        else:
            rays = DIAG_RAYS[r][c] + ORTH_RAYS[r][c]
        for ray in rays:
            for rr, cc in ray:
                if (rr, cc) in enemy_zone:
                    hits += 1
                q = squares[rr][cc].piece
                if q is None:
                    count += 1
                else:
                    if q.color != color:
                        count += 1
                    break
        return count, hits

    def _king_safety(self, king_pos, side, pawn_files):
        board = self.board
        ep = self.eval_params
        kr, kc = king_pos
        color = 'white' if side == 0 else 'black'
        forward = -1 if side == 0 else 1
        score = 0
        for dc in (-1, 0, 1):
            c = kc + dc
            if not 0 <= c < 8:
                continue
            # pawn shield: own pawn one or two squares in front of the king
            shield = False
            for dist in (1, 2):
                r = kr + forward * dist
                if 0 <= r < 8:
                    p = board.squares[r][c].piece
                    if isinstance(p, Pawn) and p.color == color:
                        score += ep['king_shield_near'] if dist == 1 else ep['king_shield_far']
                        shield = True
                        break
            if not shield:
                score -= ep['king_shield_missing']
            # open / semi-open files next to the king
            if not pawn_files[side][c]:
                score -= ep['king_open_file'] if not pawn_files[1 - side][c] else ep['king_semi_open_file']
        return score
