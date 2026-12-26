"""Opening lines for the trainer (no pygame here).

openings/openings.tsv holds every named line of the Lichess opening set (CC0);
see tools/import_openings.py.
"""
import os
from collections import namedtuple

LINES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'openings', 'openings.tsv')

# id: the UCI moves as one string
Line = namedtuple('Line', 'id eco family variation moves')

# (family, idea). The first ones make a sound first repertoire.
IDEAS = {
    'Italian Game': 'White aims the bishop at f7, castles fast and prepares c3 and d4 to take the centre. '
                    'Black mirrors the development and waits for a moment to play ...d5.',
    "Queen's Gambit Declined": 'White offers the c-pawn to pull Black away from the centre. Black holds d5 with '
                               '...e6, accepts a slightly passive c8-bishop and frees the game with ...c5 or ...dxc4.',
    'Caro-Kann Defense': 'Black supports ...d5 with the c-pawn, so the c8-bishop can come out before ...e6. '
                         'Solid structure, few early tactics; the later break is ...c5.',
    "Queen's Pawn Game": 'White plays d4 without an early c4. In the London System White sets up Bf4, e3, c3 '
                         'and Nf3 against almost anything, then Bd3 and Ne5 with kingside play. Black '
                         'should challenge with ...c5 and ...Qb6.',
    'Sicilian Defense': 'Black trades a wing pawn for the d-pawn and gets the half-open c-file and a central '
                        'majority. White has a lead in development and attacks, often on the kingside.',
    'French Defense': 'Black lets White have space, then hits the pawn chain with ...c5 and sometimes ...f6. '
                      'The c8-bishop is the problem piece. White uses the space for a kingside attack.',
    'Ruy Lopez': 'White presses the knight that defends e5 and builds slowly with c3 and d4. Black chases the '
                 'bishop with ...a6 and ...b5 and keeps the centre closed or strikes with ...d5.',
    'Scotch Game': 'White opens the centre at once with d4. Black must hit back at e4 with ...Nf6 or ...Bc5 '
                   'before White consolidates the space.',
    'Slav Defense': 'Black defends d5 with ...c6, keeping the c8-bishop free, and can take on c4 when it is '
                    'awkward for White to win the pawn back.',
    "Queen's Gambit Accepted": 'Black takes on c4 without trying to keep the pawn, and uses the time White '
                               'spends regaining it to play ...c5 and develop.',
    "King's Indian Defense": 'Black gives White the centre, castles, then plays ...e5 and storms the kingside '
                             'with ...f5. White breaks through on the queenside with c5.',
    'Nimzo-Indian Defense': 'Black pins the c3-knight to fight for e4 and is ready to double the c-pawns. White '
                            'gets the bishop pair and tries to open the position.',
    "Queen's Indian Defense": 'Black controls e4 from b7 and keeps the structure flexible. White takes space '
                              'and contests the long diagonal with g3.',
    'Grünfeld Defense': "Black lets White build a big centre and attacks it with ...c5 and the g7-bishop. "
                        'White must use the centre before it is worn down.',
    'Scandinavian Defense': 'Black removes the e4-pawn immediately. The queen comes out early and White gains '
                            'time on it; Black gets a Caro-Kann style solid set-up.',
    'Pirc Defense': 'Black develops first and strikes at the centre later with ...e5 or ...c5. White can build '
                    'a broad centre and attack.',
    'Vienna Game': 'White keeps f4 available by developing the queenside knight first. Black answers in the '
                   'centre with ...Nf6 and ...d5.',
    "King's Gambit Accepted": 'White gives a pawn for the f-file and the centre. Black returns it with ...d5 '
                              'or holds it with ...g5, and looks for checks on the weak king.',
    "Petrov's Defense": 'Black attacks e4 instead of defending e5. The position is symmetrical and solid; learn the '
                    'trick after an early ...Nxe4.',
    'Four Knights Game': 'Natural development by both sides. White picks between a quiet Bb5 and an open '
                         'centre with d4.',
    'Philidor Defense': 'Black supports e5 with ...d6: solid but cramped. White opens the centre with d4 and '
                        'uses the extra space.',
    'Dutch Defense': 'Black claims e4 with the f-pawn and plays for a kingside attack, at the cost of a weaker '
                     'king. White prepares e4 with a fianchetto.',
    'Benoni Defense': 'Black accepts a backward d-pawn for active piece play and the queenside majority. White '
                      'aims for e5 and the c4-square for a knight.',
    'Alekhine Defense': 'Black invites the white pawns forward, then attacks them. White keeps the space '
                        'without overextending.',
    'English Opening': 'White controls d5 from the side, often with g3 and Bg2. It can turn into a reversed '
                       "Sicilian or a queen's pawn opening.",
    'Catalan Opening': "White combines the Queen's Gambit with a bishop on g2 that presses down the long "
                       'diagonal. Black takes on c4 or stays solid on d5.',
    'Zukertort Opening': 'White develops flexibly and waits to see the set-up before committing the centre pawns.',
}


class Openings:

    def __init__(self, path=LINES_FILE):
        self.lines = {}
        self.families = {}          # family -> [Line], shortest first
        with open(path, encoding='utf-8') as f:
            for row in f:
                eco, name, moves = row.rstrip('\n').split('\t')
                family, _, variation = name.partition(': ')
                line = Line(moves, eco, family, variation or 'Main line', moves.split())
                self.lines[moves] = line
                self.families.setdefault(family, []).append(line)
        for lines in self.families.values():
            lines.sort(key=lambda x: (len(x.moves), x.id))

    def side_of(self, family):
        """The side that chooses this opening: whoever makes its defining move."""
        return 'white' if len(self.families[family][0].moves) % 2 else 'black'

    def for_side(self, family, side):
        """Lines in which `side` has a move to remember."""
        need = 1 if side == 'white' else 2
        return [x for x in self.families[family] if len(x.moves) >= need]

    def search(self, text=''):
        """Family names: all of them, the ones with an idea first, or those matching text."""
        text = text.lower()
        names = [f for f in self.families if text in f.lower()
                 or (len(text) > 2 and any(text in x.variation.lower() for x in self.families[f]))]
        order = {f: i for i, f in enumerate(IDEAS)}
        return sorted(names, key=lambda f: (order.get(f, 999), -len(self.families[f]), f))
