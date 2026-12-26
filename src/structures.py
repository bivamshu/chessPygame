"""Pawn structures to play out: how they arise and what each side wants."""
import io
from collections import namedtuple

import chess.pgn

Structure = namedtuple('Structure', 'id name moves white black')

STRUCTURES = [Structure(*row) for row in [
    ('iqp', 'Isolated queen pawn',
     '1. e4 c6 2. d4 d5 3. exd5 cxd5 4. c4 Nf6 5. Nc3 e6 6. Nf3 Be7 7. cxd5 Nxd5 8. Bd3 Nc6 9. O-O O-O',
     'Use the open lines while pieces are on: outpost on e5, pieces aimed at the king, and the break d5. '
     'Avoid trades.',
     'Blockade d5 with a knight, trade minor pieces, then attack the pawn. The endgame favours you.'),
    ('carlsbad', 'Carlsbad: minority attack',
     '1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. cxd5 exd5 5. Bg5 Be7 6. e3 O-O 7. Bd3 Nbd7 8. Qc2 c6 9. Nf3 Re8 10. O-O Nf8',
     'Push b4 and b5 to give Black a weak pawn on c6, then press it down the c-file. The other plan is '
     'f3 and e4.',
     'Use the e-file and the e4 outpost for a kingside attack. Meet b5 calmly; a knight on d6 covers c4 and b5.'),
    ('hanging', 'Hanging pawns',
     '1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O 6. Nf3 h6 7. Bh4 b6 8. cxd5 Nxd5 9. Bxe7 Qxe7 '
     '10. Nxd5 exd5 11. Rc1 Be6 12. Qa4 c5 13. Qa3 Rc8 14. Bb5 a6 15. dxc5 bxc5',
     'Attack the pawns on c5 and d5 so that one must advance, then occupy the square it leaves.',
     'Keep them side by side and active. The push ...d4 at the right moment opens the game for your pieces.'),
    ('french', 'French chain',
     '1. e4 e6 2. d4 d5 3. e5 c5 4. c3 Nc6 5. Nf3 Qb6 6. a3 Nh6',
     'Hold d4, use the kingside space, and gain room on the queenside with b4.',
     'Hit the base at d4 with everything, then break the front with ...f6. Find work for the c8-bishop.'),
    ('kid', "King's Indian: closed centre",
     '1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2 e5 7. O-O Nc6 8. d5 Ne7',
     'Play on the queenside where your chain points: b4, c5, then the c-file. Be faster than the attack.',
     'Play ...Nd7 or ...Nh5, then ...f5 and a pawn storm. Keep the light bishop: the attack needs it.'),
    ('maroczy', 'Maroczy bind',
     '1. e4 c5 2. Nf3 Nc6 3. d4 cxd4 4. Nxd4 g6 5. c4 Nf6 6. Nc3 d6 7. Be2 Nxd4 8. Qxd4 Bg7 9. Be3 O-O',
     'The pawns on c4 and e4 stop ...d5 and ...b5. Avoid trades and squeeze slowly; Nd5 often comes.',
     'You are short of space, so exchange pieces. Prepare ...b5 or ...f5 and use the c5-square.'),
    ('stonewall', 'Stonewall',
     '1. d4 f5 2. g3 Nf6 3. Bg2 e6 4. Nf3 d5 5. O-O Bd6 6. c4 c6',
     'The hole is e5: put a knight there and trade the dark-squared bishops with b3 and Ba3.',
     'Own e4 with a knight and attack on the kingside. Improve the c8-bishop through d7 and e8.'),
    ('hedgehog', 'Hedgehog',
     '1. c4 c5 2. Nf3 Nf6 3. Nc3 e6 4. g3 b6 5. Bg2 Bb7 6. O-O Be7 7. d4 cxd4 8. Qxd4 d6 9. Rd1 a6 10. b3 Nbd7',
     'You have the space. Watch the breaks, press d6, and do not overextend.',
     'Stay compact and wait for ...b5 or ...d5. When a break works, your pieces spring to life.'),
    ('scheveningen', 'Sicilian small centre',
     '1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6 6. Be2 e6 7. O-O Be7 8. f4 O-O',
     'Attack the king with f5 or e5, the queen on e1 to g3, and the rook on f3. Mind your e4-pawn.',
     'Use the c-file and ...b5, hit e4, and break with ...d5 or ...e5 when White is not ready.'),
    ('benoni', 'Benoni',
     '1. d4 Nf6 2. c4 c5 3. d5 e6 4. Nc3 exd5 5. cxd5 d6 6. e4 g6 7. Nf3 Bg7 8. Be2 O-O 9. O-O Re8',
     'Use the central majority: a knight on c4, then f4 and e5. Hold back ...b5 with a4.',
     'Press e4 on the e-file and advance the queenside majority with ...a6 and ...b5. Activity comes first.'),
    ('ruy', 'Ruy Lopez: the tension',
     '1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O',
     'Prepare d4 with h3, bring the b1-knight round to g3, and keep the tension until it suits you.',
     'Gain space on the queenside, choose a square for the c6-knight, and aim for ...d5 or ...c5.'),
    ('caro', 'Caro-Kann: space',
     '1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Bf5 5. Ng3 Bg6 6. h4 h6 7. Nf3 Nd7',
     'Use the space: h5, trade light bishops, castle long, and get a knight to e5.',
     'Finish developing safely, then break with ...c5. With few weaknesses, simple positions suit you.'),
]]


def position(structure):
    """FEN after the structure's opening moves."""
    game = chess.pgn.read_game(io.StringIO(structure.moves))
    assert not game.errors, (structure.id, game.errors)
    return game.end().board().fen()
