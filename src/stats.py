"""Match statistics: Elo difference with error margin, SPRT, opening diversity."""
import math


def score_fraction(wins, draws, losses):
    n = wins + draws + losses
    return (wins + 0.5 * draws) / n if n else 0.5


def elo_from_score(s):
    s = min(max(s, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / s - 1)


def elo_difference(wins, draws, losses):
    """(elo, margin95) of player A over player B from A's W/D/L.

    Uses the trinomial per-game variance; the 95% margin is converted to Elo
    with the derivative of the logistic curve. With 0% or 100% scores the
    estimate is unbounded, so +/-inf is returned.
    """
    n = wins + draws + losses
    if n == 0:
        return 0.0, float('inf')
    s = score_fraction(wins, draws, losses)
    if s in (0.0, 1.0):
        return (float('inf') if s == 1.0 else float('-inf')), float('inf')
    var = (wins * (1 - s) ** 2 + draws * (0.5 - s) ** 2 + losses * s ** 2) / n
    stderr = math.sqrt(var / n)
    delo_ds = 400 / (math.log(10) * s * (1 - s))
    return elo_from_score(s), 1.96 * stderr * delo_ds


def _expected(elo):
    return 1 / (1 + 10 ** (-elo / 400))


def sprt(wins, draws, losses, elo0=0.0, elo1=10.0, alpha=0.05, beta=0.05):
    """Sequential probability ratio test (normal approximation).

    H0: A is elo0 stronger than B; H1: A is elo1 stronger.
    Returns (llr, lower_bound, upper_bound, decision) where decision is
    'H1 accepted', 'H0 accepted' or 'continue'.
    """
    lower = math.log(beta / (1 - alpha))
    upper = math.log((1 - beta) / alpha)
    n = wins + draws + losses
    if n == 0:
        return 0.0, lower, upper, 'continue'
    s = score_fraction(wins, draws, losses)
    var = (wins * (1 - s) ** 2 + draws * (0.5 - s) ** 2 + losses * s ** 2) / n
    if var <= 0:
        # all results identical (e.g. a clean sweep): the variance is zero and
        # the test could never decide. Add half a win and half a loss.
        wins, losses = wins + 0.5, losses + 0.5
        n = wins + draws + losses
        s = (wins + 0.5 * draws) / n
        var = (wins * (1 - s) ** 2 + draws * (0.5 - s) ** 2 + losses * s ** 2) / n
    s0, s1 = _expected(elo0), _expected(elo1)
    llr = n * (s1 - s0) * (2 * s - s0 - s1) / (2 * var)
    if llr >= upper:
        decision = 'H1 accepted'
    elif llr <= lower:
        decision = 'H0 accepted'
    else:
        decision = 'continue'
    return llr, lower, upper, decision


def opening_diversity(move_lists, plies=10):
    """Fraction of games whose first `plies` moves are unique in the set (0..1),
    and the number of distinct openings."""
    if not move_lists:
        return 0.0, 0
    prefixes = [tuple(m[:plies]) for m in move_lists]
    distinct = len(set(prefixes))
    return distinct / len(prefixes), distinct
