"""Build puzzles/puzzles.sqlite from the Lichess puzzle database (CC0).

Download lichess_db_puzzle.csv.zst from https://database.lichess.org/#puzzles, then:
    python tools/import_puzzles.py <lichess_db_puzzle.csv.zst>

Needs the `zstandard` and `chess` packages. Takes well-tested, well-liked puzzles
and samples them evenly over rating bands and themes, so every theme has material
at every level where Lichess has any. The player's progress is a separate file and
is never touched.
"""
import argparse
import csv
import io
import os
import random
import sqlite3
import sys

import chess
import zstandard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from puzzles import LIBRARY_SCHEMA, PUZZLE_DB, THEMES  # noqa: E402

MAX_DEVIATION, MIN_POPULARITY, MIN_PLAYS = 90, 85, 500


def valid(row):
    board = chess.Board(row['FEN'])
    moves = row['Moves'].split()
    if len(moves) < 2 or len(moves) % 2 or not board.is_valid():
        return False
    for uci in moves:
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            return False
        board.push(move)
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('source')
    p.add_argument('--out', default=PUZZLE_DB)
    p.add_argument('--per-theme', type=int, default=80, help='puzzles per theme and 100-point band')
    p.add_argument('--per-band', type=int, default=1000, help='extra puzzles of any theme per band')
    args = p.parse_args()

    rng = random.Random(1)
    samples, seen = {}, {}          # (band, theme) -> reservoir sample / count
    total = kept = 0
    with open(args.source, 'rb') as f:
        text = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(f), encoding='utf-8', newline='')
        for row in csv.DictReader(text):
            total += 1
            if (int(row['RatingDeviation']) > MAX_DEVIATION or int(row['Popularity']) < MIN_POPULARITY
                    or int(row['NbPlays']) < MIN_PLAYS):
                continue
            kept += 1
            band = int(row['Rating']) // 100
            for theme in ['*'] + [t for t in row['Themes'].split() if t in THEMES]:
                key = (band, theme)
                size = args.per_band if theme == '*' else args.per_theme
                seen[key] = seen.get(key, 0) + 1
                pool = samples.setdefault(key, [])
                if len(pool) < size:
                    pool.append(row)
                else:
                    i = rng.randrange(seen[key])
                    if i < size:
                        pool[i] = row

    chosen = {row['PuzzleId']: row for pool in samples.values() for row in pool}
    rows = [r for r in chosen.values() if valid(r)]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    tmp = args.out + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript(LIBRARY_SCHEMA)
    with db:
        db.executemany('INSERT INTO puzzles VALUES (?, ?, ?, ?, ?, ?)',
                       [(r['PuzzleId'], r['FEN'], r['Moves'], int(r['Rating']), r['Themes'], r['GameUrl'])
                        for r in rows])
        db.executemany('INSERT INTO puzzle_themes VALUES (?, ?, ?)',
                       [(t, int(r['Rating']), r['PuzzleId'])
                        for r in rows for t in set(r['Themes'].split()) if t in THEMES])
    db.execute('VACUUM')
    db.close()
    os.replace(tmp, args.out)
    print(f'{total} read, {kept} passed the quality filter, {len(chosen)} sampled, '
          f'{len(chosen) - len(rows)} invalid, {len(rows)} written to {args.out} '
          f'({os.path.getsize(args.out) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
