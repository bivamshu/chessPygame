"""Bot v8: v7 plus the strength roadmap (TODO section 3b).

v7 stays frozen as the baseline; v8 subclasses it and overrides the search and
the evaluation. Every feature can be switched off with `features={...}` so its
value can be measured in matches (see measurements/ELO_HISTORY.md).

Speed
  * quiescence generates captures (and queen promotions) only, from attack
    tables, instead of all moves followed by a filter
  * incremental material + piece-square sums, updated in _make/_unmake;
    lazy evaluation in quiescence uses them to skip the full evaluation
  * evaluation cache (by position key) and pawn-structure cache
  * the transposition-table move is searched before the other moves are
    generated (a cutoff on it skips move generation entirely)

Search
  * static exchange evaluation (SEE): orders captures, and quiescence skips
    captures that lose material
  * delta pruning in quiescence
  * aspiration windows around the previous iteration's score
  * reverse futility pruning (static null move), futility pruning and late
    move pruning near the leaves
  * logarithmic late-move-reduction table
  * mate distance pruning

Evaluation (new terms, weights in DEFAULT_EVAL_PARAMS, tuned with
tools/texel_tune.py)
  * passed pawns: king distances in the endgame, free path, rook behind
  * king safety: king-zone attacks weighted by attacker type and number
"""
import math
import time

from piece import Pawn, Knight, Bishop, Rook, Queen, King
from board import opponent, KNIGHT_TARGETS, KING_TARGETS, DIAG_RAYS, ORTH_RAYS
from move import Move
from square import Square
import v7
from v7 import (MATE_SCORE, MATE_THRESHOLD, INF, EXACT, LOWER, UPPER, VALUE, PHASE_WEIGHT,
                MAX_PHASE, PST_MG, PST_EG, QUIESCENCE_MAX_DEPTH, NULL_MOVE_R, PROMO_ORDER,
                SearchTimeout)

PROMOTION_CLASS = {'queen': Queen, 'rook': Rook, 'bishop': Bishop, 'knight': Knight}

DEFAULT_EVAL_PARAMS = dict(v7.DEFAULT_EVAL_PARAMS)
DEFAULT_EVAL_PARAMS.update({
    'passer_enemy_king_dist': 5,   # endgame, per square the enemy king is away from the stop square, x rank factor
    'passer_own_king_dist': 2,     # endgame, per square our king is away, x rank factor
    'passer_free_path': 10,        # stop square empty, x rank factor
    'rook_behind_passer': 15,
    'king_attack_scale': 1.0,      # multiplies the weighted king-attack penalty
})
# king-zone attack units per attacking piece type, and a multiplier by the
# number of attacking pieces (one lone attacker is rarely dangerous)
KING_ATTACK_UNITS = {Pawn: 1, Knight: 2, Bishop: 2, Rook: 3, Queen: 5}
ATTACKER_FACTOR = [0, 0.5, 1.0, 1.4, 1.7, 1.9, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0]

FEATURES = {
    'qsearch_captures': True, 'lazy_eval': True, 'eval_cache': True, 'tt_move_first': True,
    'see': True, 'delta': True, 'aspiration': True, 'rfp': True, 'futility': True,
    'lmp': True, 'log_lmr': True, 'mdp': True, 'new_eval': True,
}
LAZY_MARGIN = 450          # positional terms rarely exceed this
DELTA_MARGIN = 200
RFP_MARGIN = 100           # per ply
FUTILITY_MARGIN = [0, 150, 300]
LMP_COUNT = [0, 5, 9, 15]  # quiet moves tried before the rest are skipped, by depth
ASPIRATION = 40
EVAL_CACHE_MAX = 300_000
PAWN_CACHE_MAX = 50_000
LMR_TABLE = [[0] * 64 for _ in range(64)]
for _d in range(1, 64):
    for _m in range(1, 64):
        LMR_TABLE[_d][_m] = int(0.75 + math.log(_d) * math.log(_m) / 2.25)
SEE_VALUE = {Pawn: 100, Knight: 320, Bishop: 330, Rook: 500, Queen: 900, King: 20_000}


class IntelligentBot(v7.IntelligentBot):
    def __init__(self, board, depth=4, time_limit=None, use_book=True, randomness=0, seed=None,
                 max_time=None, eval_params=None, features=None):
        unknown = set(features or {}) - set(FEATURES)
        if unknown:
            raise ValueError(f'unknown features: {sorted(unknown)}')
        self.features = dict(FEATURES, **(features or {}))
        self.eval_cache = {}
        self.pawn_cache = {}
        self._inc = [0, 0, 0]        # white-pov middlegame sum, endgame sum, phase
        self._inc_stack = []
        super().__init__(board, depth=depth, time_limit=time_limit, use_book=use_book,
                         randomness=randomness, seed=seed, max_time=max_time,
                         eval_params=eval_params)

    def set_eval_params(self, overrides=None):
        unknown = set(overrides or {}) - set(DEFAULT_EVAL_PARAMS)
        if unknown:
            raise ValueError(f'unknown eval params: {sorted(unknown)}')
        v7_part = {k: v for k, v in (overrides or {}).items() if k in v7.DEFAULT_EVAL_PARAMS}
        super().set_eval_params(v7_part)
        self.eval_params = dict(DEFAULT_EVAL_PARAMS, **(overrides or {}))
        self.eval_cache = {}
        self.pawn_cache = {}

    # ==================================================================
    # public API
    # ==================================================================

    def select_move(self, color, return_eval=False, time_limit=None, max_time=None):
        self._init_material()
        if len(self.eval_cache) > EVAL_CACHE_MAX:
            self.eval_cache.clear()
        if len(self.pawn_cache) > PAWN_CACHE_MAX:
            self.pawn_cache.clear()
        self._prev_score = None
        return super().select_move(color, return_eval=return_eval, time_limit=time_limit,
                                   max_time=max_time)

    def evaluate(self, color=None):
        """Static evaluation of the current board (recomputes the incremental sums)."""
        self._init_material()
        return self._eval(color or self.color or self.board.next_player)

    # ==================================================================
    # incremental material / PST
    # ==================================================================

    def _init_material(self):
        mg = eg = phase = 0
        for r in range(8):
            for c in range(8):
                p = self.board.squares[r][c].piece
                if p is None:
                    continue
                t = type(p)
                if p.color == 'white':
                    mg += VALUE[t] + PST_MG[t][r][c]
                    eg += VALUE[t] + PST_EG[t][r][c]
                else:
                    mg -= VALUE[t] + PST_MG[t][7 - r][c]
                    eg -= VALUE[t] + PST_EG[t][7 - r][c]
                phase += PHASE_WEIGHT.get(t, 0)
        self._inc = [mg, eg, phase]
        self._inc_stack = []

    def _make(self, piece, move):
        """board.make_move + next_turn, keeping the incremental sums."""
        board = self.board
        sq = board.squares
        t = type(piece)
        white = piece.color == 'white'
        fr, fc = move.initial.row, move.initial.col
        tr, tc = move.final.row, move.final.col
        pfr, ptr = (fr, tr) if white else (7 - fr, 7 - tr)
        dmg = PST_MG[t][ptr][tc] - PST_MG[t][pfr][fc]
        deg = PST_EG[t][ptr][tc] - PST_EG[t][pfr][fc]
        dph = 0
        victim = sq[tr][tc].piece
        vr = tr
        if t is Pawn:
            if victim is None and fc != tc:          # en passant
                victim, vr = sq[fr][tc].piece, fr
            if tr == 0 or tr == 7:
                P = PROMOTION_CLASS[move.promotion or 'queen']
                dmg = VALUE[P] + PST_MG[P][ptr][tc] - VALUE[Pawn] - PST_MG[Pawn][pfr][fc]
                deg = VALUE[P] + PST_EG[P][ptr][tc] - VALUE[Pawn] - PST_EG[Pawn][pfr][fc]
                dph += PHASE_WEIGHT.get(P, 0)
        elif t is King and abs(fc - tc) == 2:
            rf, rt = (7, 5) if tc == 6 else (0, 3)
            dmg += PST_MG[Rook][pfr][rt] - PST_MG[Rook][pfr][rf]
            deg += PST_EG[Rook][pfr][rt] - PST_EG[Rook][pfr][rf]
        if victim is not None:
            vt = type(victim)
            pvr = 7 - vr if white else vr      # victim's row from its own side
            dmg += VALUE[vt] + PST_MG[vt][pvr][tc]
            deg += VALUE[vt] + PST_EG[vt][pvr][tc]
            dph -= PHASE_WEIGHT.get(vt, 0)
        if not white:
            dmg, deg = -dmg, -deg
        inc = self._inc
        inc[0] += dmg
        inc[1] += deg
        inc[2] += dph
        self._inc_stack.append((dmg, deg, dph))
        board.make_move(piece, move)
        board.next_turn()

    def _unmake(self):
        board = self.board
        board.prev_turn()
        board.unmake_move()
        dmg, deg, dph = self._inc_stack.pop()
        inc = self._inc
        inc[0] -= dmg
        inc[1] -= deg
        inc[2] -= dph

    def _material(self, color):
        """Tapered material + PST from `color`'s point of view (cheap)."""
        mg, eg, phase = self._inc
        phase = min(phase, MAX_PHASE)
        white = int((mg * phase + eg * (MAX_PHASE - phase)) / MAX_PHASE)   # symmetric rounding
        return white if color == 'white' else -white

    # ==================================================================
    # search
    # ==================================================================

    def _search_root(self, root_moves, depth, color):
        prev = getattr(self, '_prev_score', None)
        if (self.features['aspiration'] and not self.randomness and depth >= 4
                and prev is not None and abs(prev) < MATE_THRESHOLD):
            delta = ASPIRATION
            alpha, beta = prev - delta, prev + delta
            while True:
                piece, move, score = self._root_window(root_moves, depth, color, alpha, beta)
                if score <= alpha:
                    alpha = max(-INF, alpha - delta * 3)
                elif score >= beta:
                    beta = min(INF, beta + delta * 3)
                else:
                    break
                delta *= 3
                if delta > 1000:
                    alpha, beta = -INF, INF
        else:
            piece, move, score = self._root_window(root_moves, depth, color, -INF, INF)
        self._prev_score = score
        return piece, move, score

    def _root_window(self, root_moves, depth, color, alpha, beta):
        alpha_orig = alpha
        scored = []
        best_score = -INF
        for i, (piece, move) in enumerate(root_moves):
            self._make(piece, move)
            try:
                window_alpha = alpha - self.randomness if self.randomness else alpha
                if i == 0:
                    score = -self.negamax(depth - 1, -beta, -window_alpha, opponent(color), 1, True)
                else:
                    score = -self.negamax(depth - 1, -window_alpha - 1, -window_alpha,
                                          opponent(color), 1, True)
                    if window_alpha < score < beta:
                        score = -self.negamax(depth - 1, -beta, -window_alpha, opponent(color), 1, True)
            finally:
                self._unmake()
            scored.append((score, piece, move))
            if score > best_score:
                best_score = score
                if score > alpha_orig or i == 0:
                    self._partial = (piece, move, score)
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break   # fail high: the caller widens the window

        scored.sort(key=lambda t: t[0], reverse=True)
        if self.randomness and abs(best_score) < MATE_THRESHOLD:
            candidates = [t for t in scored if t[0] >= best_score - self.randomness]
            score, piece, move = self.rng.choice(candidates)
            return piece, move, score
        score, piece, move = scored[0]
        return piece, move, score

    def _find_move(self, uci, color):
        """The legal (piece, move) for a TT move string, or None."""
        board = self.board
        fc, fr = ord(uci[0]) - 97, 8 - int(uci[1])
        piece = board.squares[fr][fc].piece
        if piece is None or piece.color != color:
            return None
        board.calc_moves(piece, fr, fc)
        for m in piece.moves:
            if m.uci() == uci:
                return piece, m
        return None

    def negamax(self, depth, alpha, beta, color, ply, allow_null):
        board = self.board
        feat = self.features
        self._check_time()

        if board.halfmove_clock >= 100 or board.repetition_count() >= 2:
            return 0

        if feat['mdp']:
            # mate distance pruning: no line from here beats a shorter mate already found
            alpha = max(alpha, -(MATE_SCORE - ply))
            beta = min(beta, MATE_SCORE - ply - 1)
            if alpha >= beta:
                return alpha

        in_check = board.in_check(color)
        if in_check:
            depth += 1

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

        pv_node = beta - alpha > 1
        static = None
        if not in_check and not pv_node and abs(beta) < MATE_THRESHOLD:
            static = self._eval(color)
            # reverse futility pruning: far above beta even after a margin
            if feat['rfp'] and depth <= 3 and static - RFP_MARGIN * depth >= beta:
                return static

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

        futile = (feat['futility'] and static is not None and depth <= 2
                  and static + FUTILITY_MARGIN[depth] <= alpha)
        lmp_limit = LMP_COUNT[depth] if (feat['lmp'] and not pv_node and not in_check
                                          and depth <= 3) else None

        best_score = -INF
        best_move_uci = None
        searched = 0
        quiets = 0
        first = None
        if tt_move is not None and feat['tt_move_first']:
            first = self._find_move(tt_move, color)

        def moves_iter():
            if first is not None:
                yield first
            moves = board.get_all_valid_moves(color)
            if not moves and first is None:
                return
            self._order(moves, tt_move if first is None else None, ply)
            for pm in moves:
                if first is not None and pm[1] == first[1]:
                    continue
                yield pm

        for piece, move in moves_iter():
            is_tactical = move.final.piece is not None or move.promotion is not None
            killer = move in self.killers.get(ply, ())
            self._make(piece, move)
            try:
                gives_check = board.in_check(opponent(color))
                if searched and not is_tactical and not gives_check and best_score > -MATE_THRESHOLD:
                    # futility pruning / late move pruning of quiet moves
                    if futile or (lmp_limit is not None and quiets >= lmp_limit):
                        quiets += 1
                        continue
                if searched == 0:
                    score = -self.negamax(depth - 1, -beta, -alpha, opponent(color), ply + 1, True)
                else:
                    reduction = 0
                    if depth >= 3 and searched >= 3 and not is_tactical and not in_check and not gives_check:
                        if feat['log_lmr']:
                            reduction = LMR_TABLE[min(depth, 63)][min(searched + 1, 63)]
                            if pv_node or killer:
                                reduction -= 1
                            reduction = max(0, min(reduction, depth - 2))
                        elif searched >= 4:
                            reduction = 1
                    score = -self.negamax(depth - 1 - reduction, -alpha - 1, -alpha,
                                          opponent(color), ply + 1, True)
                    if alpha < score < beta or (reduction and score > alpha):
                        score = -self.negamax(depth - 1, -beta, -alpha, opponent(color), ply + 1, True)
            finally:
                self._unmake()
            searched += 1
            if not is_tactical:
                quiets += 1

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

        if best_score == -INF:
            if searched == 0 and quiets == 0:
                # no legal moves at all
                return -(MATE_SCORE - ply) if in_check else 0
            # every move was pruned: fail low with the static bound
            return alpha_orig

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
        feat = self.features
        self._check_time()
        in_check = board.in_check(color)

        if in_check:
            moves = board.get_all_valid_moves(color)
            if not moves:
                return -(MATE_SCORE - ply)
            if qdepth >= QUIESCENCE_MAX_DEPTH:
                return self._eval(color)
            best = -INF
            self._order(moves, None, ply)
        else:
            if feat['lazy_eval']:
                rough = self._material(color)
                if rough - LAZY_MARGIN >= beta:
                    return rough - LAZY_MARGIN
                if rough + LAZY_MARGIN + 900 <= alpha:
                    # not even winning a queen with a great position gets back to alpha
                    return rough + LAZY_MARGIN
            stand_pat = self._eval(color)
            if stand_pat >= beta or qdepth >= QUIESCENCE_MAX_DEPTH:
                return stand_pat
            if stand_pat > alpha:
                alpha = stand_pat
            best = stand_pat
            if feat['qsearch_captures']:
                moves = self._captures(color)
            else:
                moves = [(p, m) for p, m in board.get_all_valid_moves(color)
                         if m.final.piece is not None or m.promotion == 'queen']
            moves = self._order_captures(moves, stand_pat, alpha)

        for piece, move in moves:
            self._make(piece, move)
            try:
                score = -self.quiescence(-beta, -alpha, opponent(color), ply + 1, qdepth + 1)
            finally:
                self._unmake()
            if score > best:
                best = score
            if score > alpha:
                alpha = score
            if alpha >= beta:
                break
        return best

    # ------------------------------------------------------------------
    # captures, SEE, ordering
    # ------------------------------------------------------------------

    def _order_captures(self, moves, stand_pat, alpha):
        """MVV-LVA order; with SEE drop losing captures, with delta pruning drop
        captures that cannot raise the score to alpha."""
        feat = self.features
        out = []
        for piece, move in moves:
            victim = move.final.piece
            gain = VALUE[type(victim)] if victim is not None else 0
            if move.promotion:
                gain += VALUE[PROMOTION_CLASS[move.promotion]] - 100
            elif feat['delta'] and stand_pat + gain + DELTA_MARGIN <= alpha:
                continue
            if (feat['see'] and victim is not None and not move.promotion
                    and SEE_VALUE[type(piece)] > SEE_VALUE[type(victim)]
                    and self.see(move.initial.row, move.initial.col,
                                 move.final.row, move.final.col) < 0):
                continue
            out.append((gain * 10 - VALUE[type(piece)] // 10, piece, move))
        out.sort(key=lambda t: t[0], reverse=True)
        return [(p, m) for _, p, m in out]

    def _order(self, moves, tt_move, ply):
        if not self.features['see']:
            return super()._order(moves, tt_move, ply)
        killers = self.killers.get(ply, ())
        history = self.history

        def key(pm):
            piece, move = pm
            if tt_move is not None and move.uci() == tt_move:
                return 10_000_000
            victim = move.final.piece
            if move.promotion:
                return 500_000 + PROMO_ORDER[move.promotion]
            if victim is not None:
                mvv = 10 * VALUE[type(victim)] - VALUE[type(piece)]
                if SEE_VALUE[type(piece)] > SEE_VALUE[type(victim)] and self.see(
                        move.initial.row, move.initial.col, move.final.row, move.final.col) < 0:
                    return -100_000 + mvv         # losing capture: after the quiet moves
                return 100_000 + mvv
            if move in killers:
                return 40_000
            return history.get((type(piece), piece.color, move.final.row, move.final.col), 0)

        moves.sort(key=key, reverse=True)

    def _captures(self, color):
        """Legal captures and queen promotions for `color` (not in check)."""
        board = self.board
        sq = board.squares
        out = []
        pinned = board.pinned_squares(color)
        ep = board.ep_square
        forward = -1 if color == 'white' else 1
        last = 0 if color == 'white' else 7

        def push(piece, r, c, tr, tc, victim, promo=None, verify=False):
            move = Move(Square(r, c), Square(tr, tc, victim), promo)
            if verify or (r, c) in pinned:
                board.make_move(piece, move)
                bad = board.in_check(color)
                board.unmake_move()
                if bad:
                    return
            out.append((piece, move))

        for r in range(8):
            row = sq[r]
            for c in range(8):
                p = row[c].piece
                if p is None or p.color != color:
                    continue
                t = type(p)
                if t is Pawn:
                    tr = r + forward
                    if not 0 <= tr < 8:
                        continue
                    promo = 'queen' if tr == last else None
                    for tc in (c - 1, c + 1):
                        if 0 <= tc < 8:
                            q = sq[tr][tc].piece
                            if q is not None and q.color != color:
                                push(p, r, c, tr, tc, q, promo)
                            elif q is None and ep == (tr, tc):
                                target = sq[r][tc].piece
                                if type(target) is Pawn and target.color != color:
                                    push(p, r, c, tr, tc, target, verify=True)
                    if promo and sq[tr][c].piece is None:
                        push(p, r, c, tr, c, None, promo)
                elif t is Knight:
                    for tr, tc in KNIGHT_TARGETS[r][c]:
                        q = sq[tr][tc].piece
                        if q is not None and q.color != color:
                            push(p, r, c, tr, tc, q)
                elif t is King:
                    for tr, tc in KING_TARGETS[r][c]:
                        q = sq[tr][tc].piece
                        if q is not None and q.color != color:
                            push(p, r, c, tr, tc, q, verify=True)
                else:
                    rays = (DIAG_RAYS[r][c] if t is Bishop else ORTH_RAYS[r][c] if t is Rook
                            else DIAG_RAYS[r][c] + ORTH_RAYS[r][c])
                    for ray in rays:
                        for tr, tc in ray:
                            q = sq[tr][tc].piece
                            if q is not None:
                                if q.color != color:
                                    push(p, r, c, tr, tc, q)
                                break
        return out

    def _least_attacker(self, r, c, color, gone):
        """(value, (row, col)) of `color`'s least valuable piece attacking (r, c),
        ignoring the squares in `gone` (pieces already used in the exchange)."""
        sq = self.board.squares
        pr = r + 1 if color == 'white' else r - 1
        if 0 <= pr < 8:
            for pc in (c - 1, c + 1):
                if 0 <= pc < 8 and (pr, pc) not in gone:
                    p = sq[pr][pc].piece
                    if type(p) is Pawn and p.color == color:
                        return SEE_VALUE[Pawn], (pr, pc)
        for tr, tc in KNIGHT_TARGETS[r][c]:
            if (tr, tc) not in gone:
                p = sq[tr][tc].piece
                if type(p) is Knight and p.color == color:
                    return SEE_VALUE[Knight], (tr, tc)
        best = None
        for rays, kinds in ((DIAG_RAYS, (Bishop, Queen)), (ORTH_RAYS, (Rook, Queen))):
            for ray in rays[r][c]:
                for tr, tc in ray:
                    if (tr, tc) in gone:
                        continue
                    p = sq[tr][tc].piece
                    if p is None:
                        continue
                    if p.color == color and type(p) in kinds:
                        v = SEE_VALUE[type(p)]
                        if best is None or v < best[0]:
                            best = (v, (tr, tc))
                    break
        if best is not None:
            return best
        for tr, tc in KING_TARGETS[r][c]:
            if (tr, tc) not in gone:
                p = sq[tr][tc].piece
                if type(p) is King and p.color == color:
                    return SEE_VALUE[King], (tr, tc)
        return None

    def see(self, fr, fc, tr, tc):
        """Static exchange evaluation of the capture (fr, fc) x (tr, tc), in
        centipawns for the side making it (pins are ignored)."""
        sq = self.board.squares
        attacker = sq[fr][fc].piece
        victim = sq[tr][tc].piece
        gains = [SEE_VALUE[type(victim)] if victim is not None else 0]
        on_square = SEE_VALUE[type(attacker)]
        gone = {(fr, fc)}
        side = opponent(attacker.color)
        while True:
            nxt = self._least_attacker(tr, tc, side, gone)
            if nxt is None:
                break
            value, pos = nxt
            gains.append(on_square - gains[-1])
            if max(-gains[-2], gains[-1]) < 0:
                gains.pop()  # this capture would not be made: it loses either way
                break
            on_square = value
            gone.add(pos)
            side = opponent(side)
        while len(gains) > 1:
            last = gains.pop()
            gains[-1] = -max(-gains[-1], last)
        return gains[0]

    # ==================================================================
    # evaluation
    # ==================================================================

    def _eval(self, color):
        key = self.board.key_history[-1] if self.board.key_history else None
        cache = self.eval_cache if self.features['eval_cache'] else None
        if cache is not None and key is not None:
            white = cache.get(key)
            if white is None:
                white = self._eval_white()
                cache[key] = white
        else:
            white = self._eval_white()
        return white if color == 'white' else -white

    def _eval_white(self):
        if not self.features['new_eval']:
            return v7.IntelligentBot.evaluate(self, 'white')
        board = self.board
        squares = board.squares
        ep = self.eval_params
        mobility_weight = self._mobility_weight

        mg0, eg0, phase = self._inc
        mg = [0, 0]
        eg = [0, 0]
        pawns = [[], []]
        bishops = [0, 0]
        kings = [board.find_king('white'), board.find_king('black')]
        rooks = [[], []]
        zones = [set(KING_TARGETS[k[0]][k[1]]) if k else set() for k in kings]
        units = [0, 0]       # attack units against side's king zone
        attackers = [0, 0]   # number of enemy pieces attacking side's king zone

        for r in range(8):
            row = squares[r]
            for c in range(8):
                p = row[c].piece
                if p is None:
                    continue
                t = type(p)
                if t is King:
                    continue
                side = 0 if p.color == 'white' else 1
                if t is Pawn:
                    pawns[side].append((r, c))
                    ar = r - 1 if side == 0 else r + 1
                    enemy_zone = zones[1 - side]
                    if (ar, c - 1) in enemy_zone or (ar, c + 1) in enemy_zone:
                        units[1 - side] += KING_ATTACK_UNITS[Pawn]
                        attackers[1 - side] += 1
                    continue
                if t is Bishop:
                    bishops[side] += 1
                elif t is Rook:
                    rooks[side].append((r, c))
                mob, hits = self._mobility(squares, r, c, t, p.color, zones[1 - side])
                if hits:
                    units[1 - side] += hits * KING_ATTACK_UNITS[t]
                    attackers[1 - side] += 1
                bonus = mob * mobility_weight[t]
                mg[side] += bonus
                eg[side] += bonus

        pmg, peg, passers, pawn_files = self._pawn_structure(pawns)
        mg[0] += pmg[0]
        mg[1] += pmg[1]
        eg[0] += peg[0]
        eg[1] += peg[1]

        for side in (0, 1):
            enemy = 1 - side
            # passed pawns: king distances, free path, rook behind
            own_k, enemy_k = kings[side], kings[enemy]
            for (r, c) in passers[side]:
                stop = (r - 1, c) if side == 0 else (r + 1, c)
                advanced = (6 - r) if side == 0 else (r - 1)       # 0 on the start rank .. 5 on the 7th
                factor = max(advanced - 1, 0)
                if factor:
                    if enemy_k:
                        eg[side] += ep['passer_enemy_king_dist'] * factor * min(
                            max(abs(enemy_k[0] - stop[0]), abs(enemy_k[1] - stop[1])), 5)
                    if own_k:
                        eg[side] -= ep['passer_own_king_dist'] * factor * min(
                            max(abs(own_k[0] - stop[0]), abs(own_k[1] - stop[1])), 5)
                    if 0 <= stop[0] < 8 and squares[stop[0]][stop[1]].piece is None:
                        mg[side] += ep['passer_free_path'] * factor // 2
                        eg[side] += ep['passer_free_path'] * factor
                for (rr, rc) in rooks[side]:
                    if rc == c and ((side == 0 and rr > r) or (side == 1 and rr < r)):
                        mg[side] += ep['rook_behind_passer'] // 2
                        eg[side] += ep['rook_behind_passer']
            if bishops[side] >= 2:
                mg[side] += ep['bishop_pair']
                eg[side] += ep['bishop_pair']
            for (rr, f) in rooks[side]:
                if not pawn_files[side][f]:
                    bonus = ep['rook_open_file'] if not pawn_files[enemy][f] else ep['rook_semi_open_file']
                    mg[side] += bonus
                    eg[side] += bonus // 2
            if kings[side]:
                attack = (ep['king_zone_attack'] * ep['king_attack_scale'] * units[side]
                          * ATTACKER_FACTOR[min(attackers[side], 16)] / 2)
                mg[side] += self._king_safety(kings[side], side, pawn_files) - int(attack)

        phase = min(phase, MAX_PHASE)
        mg_total = mg0 + mg[0] - mg[1]
        eg_total = eg0 + eg[0] - eg[1]
        # truncate toward zero so that a mirrored position gets exactly the negated score
        return int((mg_total * phase + eg_total * (MAX_PHASE - phase)) / MAX_PHASE)

    def _pawn_structure(self, pawns):
        """Doubled / isolated / passed pawn terms, cached by pawn placement.
        Returns (mg[2], eg[2], passers[2], pawn_files[2])."""
        key = (tuple(pawns[0]), tuple(pawns[1]))
        hit = self.pawn_cache.get(key)
        if hit is not None:
            return hit
        ep = self.eval_params
        pawn_files = [[0] * 8, [0] * 8]
        for side in (0, 1):
            for (r, c) in pawns[side]:
                pawn_files[side][c] += 1
        mg = [0, 0]
        eg = [0, 0]
        passers = [[], []]
        for side in (0, 1):
            enemy = 1 - side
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
                    passers[side].append((r, c))
        result = (mg, eg, passers, pawn_files)
        self.pawn_cache[key] = result
        return result
