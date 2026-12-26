"""Endgame ladder: positions, goals and a short lesson for each (no pygame here).

Every result was checked with the Lichess tablebase (7 pieces or fewer) or a long
Stockfish search: tools/check_endgames.py repeats the check.
"""
from collections import namedtuple

# side: the player's colour; goal: 'win' or 'draw'
Endgame = namedtuple('Endgame', 'id stage title fen side goal lesson')

STAGES = ['Basic mates', 'Pawn endings', 'Queen endings', 'Rook endings', 'Minor pieces', 'Advanced']

_DATA = {
    'Basic mates': [
        ('kqk', 'King and queen', '8/8/8/3k4/8/8/8/Q3K3 w - - 0 1', 'white', 'win',
         "Shrink the box: place the queen a knight's move from the king and follow it to the edge. "
         'Then bring your own king. Watch for stalemate.'),
        ('krrk', 'Two rooks', '8/8/8/3k4/8/8/8/R3K2R w - - 0 1', 'white', 'win',
         'The rooks take turns: one guards a rank, the other checks on the next. '
         'If the king attacks a rook, slide it to the far side.'),
        ('krk', 'King and rook', '8/8/8/3k4/8/8/8/R3K3 w - - 0 1', 'white', 'win',
         'Cut the king off with the rook, walk your king opposite it, then check to push it back '
         'a rank. Use a waiting rook move when the kings are not yet opposite.'),
        ('kbbk', 'Two bishops', '8/8/8/3k4/8/8/8/2B1KB2 w - - 0 1', 'white', 'win',
         'Side by side, the bishops build a wall. Centralise them, bring the king up, and drive '
         'the enemy king into a corner.'),
        ('kbnk', 'Bishop and knight', '8/8/8/3k4/8/8/8/2B1K1N1 w - - 0 1', 'white', 'win',
         "Mate only works in a corner of the bishop's colour. Push the king to the edge, then along "
         'it, with the knight taking the squares the bishop cannot. You have 50 moves.'),
    ],
    'Pawn endings': [
        ('kp_sixth', 'King on the sixth', '4k3/8/4K3/4P3/8/8/8/8 w - - 0 1', 'white', 'win',
         'With your king on the sixth rank in front of the pawn you win whoever moves. '
         'Step aside to the side the enemy king leaves open.'),
        ('kp_lead', 'Lead with the king', '4k3/8/8/8/8/8/4P3/4K3 w - - 0 1', 'white', 'win',
         'King first, pawn later. Reach a square two ranks ahead of the pawn and take the '
         'opposition; keep pawn moves in reserve.'),
        ('kp_hold', 'Hold with the opposition', '8/4k3/8/4K3/4P3/8/8/8 w - - 0 1', 'black', 'draw',
         'Stay in front of the pawn, and answer each king step by standing directly opposite. '
         'When the pawn reaches the sixth, retreat straight back.'),
        ('kp_square', 'The square of the pawn', '8/8/8/8/P5k1/8/8/6K1 w - - 0 1', 'white', 'win',
         "Draw a square from the pawn to its promotion rank. If the enemy king can't step into it, "
         'the pawn runs home alone.'),
        ('kp_rook_pawn', 'Rook pawn: reach the corner', '8/2k5/K7/P7/8/8/8/8 b - - 0 1', 'black', 'draw',
         'A rook pawn does not win if your king reaches the corner in front of it, or shuts the '
         'enemy king in ahead of its own pawn.'),
        ('kp_triangle', 'Triangulation', '2k5/8/p1P5/P2K4/8/8/8/8 w - - 0 1', 'white', 'win',
         'You want this position with the opponent to move. Lose a tempo: walk your king around a '
         'triangle while the enemy king has only two squares.'),
        ('kp_reti', "Reti's idea", '7K/8/k1P5/7p/8/8/8/8 w - - 0 1', 'white', 'draw',
         'One king walk, two purposes. A diagonal route chases the h-pawn and approaches your own '
         'c-pawn at the same time.'),
        ('kp_break', 'Breakthrough', '8/ppp5/8/PPP5/8/7k/8/7K w - - 0 1', 'white', 'win',
         'Three against three can still make a passed pawn. Sacrifice, starting with the middle '
         'pawn, so that one of the others gets through.'),
        ('kp_outside', 'Outside passed pawn', '8/5k2/6p1/8/P4K2/6P1/8/8 w - - 0 1', 'white', 'win',
         'The far pawn is a decoy. While the enemy king deals with it, your king wins the pawns on '
         'the other side.'),
    ],
    'Queen endings': [
        ('qp_centre', 'Queen v pawn on the seventh', '8/8/8/Q7/8/8/3pk3/7K w - - 0 1', 'white', 'win',
         'Check and pin until the king must block its own pawn. Each time it does, your king gains '
         'one move towards the pawn.'),
        ('qp_bishop', 'Holding with a bishop pawn', '8/8/8/8/8/1Q6/2pk4/7K b - - 0 1', 'black', 'draw',
         'With a bishop pawn on the seventh and the enemy king far away, run to the corner: taking '
         'the pawn is stalemate.'),
        ('qp_rook', 'Holding with a rook pawn', '8/8/8/8/8/8/pk2Q3/7K b - - 0 1', 'black', 'draw',
         'A rook pawn on the seventh also holds. In the corner your king has no moves, so the queen '
         'has to let go and the attacking king never gets closer.'),
        ('qr', 'Queen v rook (Philidor)', '1k6/1r6/2K5/Q7/8/8/8/8 w - - 0 1', 'white', 'win',
         'With Black to move, the rook must leave its king and then falls to a fork. Lose a move '
         'with a queen triangle to reach that.'),
    ],
    'Rook endings': [
        ('lucena', 'Lucena: build a bridge', '1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1', 'white', 'win',
         'Check the king one file further away, put the rook on your fourth rank, step out, and '
         'block the checks with the rook.'),
        ('philidor', 'Philidor: third-rank defence', '4k3/7R/r7/3KP3/8/8/8/8 b - - 0 1', 'black', 'draw',
         'Keep the rook on the rank in front of the enemy king. The moment the pawn steps onto it, '
         'drop to the far end and check from behind.'),
        ('r_cut', 'Cut the king off', '8/7k/8/8/3KP3/8/r7/6R1 w - - 0 1', 'white', 'win',
         'The rook holds the enemy king away on a file while your king escorts the pawn towards '
         'the Lucena position.'),
        ('vancura', 'Vancura: rook-pawn defence', 'R7/6k1/P4r2/8/8/8/1K6/8 b - - 0 1', 'black', 'draw',
         'Attack the pawn from the side so the enemy rook stays tied to it. Keep your king on g7 or '
         'h7 and check when their king comes to help.'),
        ('rp', 'Rook v pawn', '8/8/8/8/2pk4/8/8/K6R w - - 0 1', 'white', 'win',
         'The rook alone may not be enough: bring your king in front of the pawn, or use the rook '
         'to stop their king from supporting it.'),
        ('r2p', 'Two connected pawns', '8/8/5k2/8/5PP1/6K1/r7/7R w - - 0 1', 'white', 'win',
         'Advance the pawns together with the king close by, and use the rook to shelter the king '
         'from checks.'),
    ],
    'Minor pieces': [
        ('wrong_bishop', 'Wrong rook pawn', '8/2k5/8/P2K4/8/8/3B4/8 b - - 0 1', 'black', 'draw',
         "If the bishop doesn't control the promotion corner, head for that corner and stay there."),
        ('opp_bishops', 'Opposite-coloured bishops', '8/4k3/3b4/3P4/4P3/3BK3/8/8 w - - 0 1', 'black', 'draw',
         'Blockade on the squares their bishop cannot reach. Two extra pawns often do not win if '
         'king and bishop hold those squares.'),
        ('bp_b', 'Bishop and pawn v bishop', '2K5/k1P5/8/8/7b/8/8/4B3 w - - 0 1', 'white', 'win',
         'Drive the defending bishop off its long diagonal by offering an exchange, then use a '
         'waiting move to run it out of squares.'),
        ('n_pawn', 'Knight v rook pawn', '8/8/8/3N4/p7/1k6/8/7K w - - 0 1', 'white', 'draw',
         'A knight stops a pawn by circling: when it cannot stand in front, it needs a check or a '
         'fork ready. Rook pawns are the hardest.'),
        ('np', 'Knight and pawn', '8/3k4/8/3KP3/5N2/8/8/8 w - - 0 1', 'white', 'win',
         'Guard the pawn from behind with the knight, so it cannot be taken, and win the '
         'opposition with a spare knight move.'),
    ],
    'Advanced': [
        ('rb_hold', 'Rook v bishop: safe corner', '6bk/1R6/6K1/8/8/8/8/8 b - - 0 1', 'black', 'draw',
         "Go to the corner the bishop doesn't control. When the rook pins or checks, the bishop "
         'drops in beside the king and stalemate ideas save you.'),
        ('rn_hold', 'Rook v knight', '4k3/4n3/4K3/8/8/8/8/7R b - - 0 1', 'black', 'draw',
         'Keep the knight next to the king and stay out of the corners.'),
        ('rbr_hold', 'Rook and bishop v rook', '8/1r6/8/3k4/8/1K6/3B4/7R w - - 0 1', 'black', 'draw',
         'Stay in the centre as long as you can. On the edge, use the second-rank defence, and set '
         'up pins and stalemates. In a real game you must last 50 moves; 25 pass here.'),
        ('q_v_r_open', 'Queen v rook, open board', '8/8/8/3k4/3r4/8/8/K5Q1 w - - 0 1', 'white', 'win',
         'Use checks and quiet moves to push the king to the edge and force the Philidor position. '
         'Look for forks each time the rook strays.'),
    ],
}

ENDGAMES = [Endgame(id_, stage, *rest) for stage in STAGES for id_, *rest in _DATA[stage]]
