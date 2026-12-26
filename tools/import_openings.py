"""Build openings/openings.tsv (eco, name, UCI moves) from the Lichess opening names (CC0).

Download a.tsv ... e.tsv from https://github.com/lichess-org/chess-openings, then:
    python tools/import_openings.py <folder with the .tsv files>
"""
import csv
import glob
import io
import os
import sys

import chess.pgn

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'openings', 'openings.tsv')


def main():
    lines = {}
    for path in sorted(glob.glob(os.path.join(sys.argv[1], '?.tsv'))):
        with open(path, encoding='utf-8', newline='') as f:
            for row in csv.DictReader(f, delimiter='\t'):
                game = chess.pgn.read_game(io.StringIO(row['pgn']))
                assert not game.errors, row
                lines[' '.join(m.uci() for m in game.mainline_moves())] = (row['eco'], row['name'])
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        for moves, (eco, name) in sorted(lines.items(), key=lambda x: (x[1][1], len(x[0]), x[0])):
            f.write(f'{eco}\t{name}\t{moves}\n')
    print(len(lines), 'lines written to', os.path.normpath(OUT))


if __name__ == '__main__':
    main()
