"""Build strategy/master_games.pgn for "Guess the move" from Lichess broadcast games.

Download monthly files from https://database.lichess.org/#broadcasts (CC BY-SA 4.0), then:
    python tools/import_games.py <lichess_db_broadcast_*.pgn.zst> ...

Keeps decisive, well-played, slow games between strong players, spread over openings.
"""
import io
import os
import random
import re
import sys

import chess.pgn
import zstandard

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'strategy', 'master_games.pgn')
MIN_ELO, PER_ECO_LETTER = 2600, 60
KEEP = ['Event', 'Site', 'Date', 'Round', 'White', 'Black', 'Result', 'WhiteElo', 'BlackElo',
        'ECO', 'Opening', 'GameURL']


def games(path):
    """(headers, movetext) of every game, without parsing the moves."""
    with open(path, 'rb') as f:
        text = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(f), encoding='utf-8')
        headers, moves = {}, []
        for line in text:
            m = re.match(r'\[(\w+) "(.*)"\]', line)
            if m:
                if moves:
                    yield headers, ' '.join(moves)
                    headers, moves = {}, []
                headers[m[1]] = m[2]
            elif line.strip():
                moves.append(line.strip())
        if moves:
            yield headers, ' '.join(moves)


def wanted(h, moves):
    if h.get('Variant', 'Standard') != 'Standard' or 'FEN' in h or h.get('Result') not in ('1-0', '0-1'):
        return False
    elos = [h.get(k, '') for k in ('WhiteElo', 'BlackElo')]
    if not all(e.isdigit() and int(e) >= MIN_ELO for e in elos):
        return False
    if re.search(r'blitz|rapid|bullet|armageddon|freestyle|960', h.get('Event', '') + h.get('BroadcastName', ''), re.I):
        return False
    numbers = re.findall(r'(\d+)\. ', moves)
    if not numbers or not 24 <= int(numbers[-1]) <= 45 or '%eval' not in moves:
        return False
    return len(re.findall('Blunder', moves)) <= 1 and len(re.findall('Mistake', moves)) <= 2


def main():
    pools, seen = {}, set()
    for path in sys.argv[1:]:
        for h, moves in games(path):
            key = (h.get('White'), h.get('Black'), h.get('Date'))
            if key not in seen and wanted(h, moves):
                seen.add(key)
                pools.setdefault(h.get('ECO', '?')[0], []).append((h, moves))
    rng = random.Random(1)
    count = 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        for letter in 'ABCDE':
            pool = pools.get(letter, [])
            for h, moves in rng.sample(pool, min(PER_ECO_LETTER, len(pool))):
                game = chess.pgn.read_game(io.StringIO(re.sub(r'\{[^}]*\}', '', moves)))
                if game.errors:
                    continue
                game.headers.clear()
                for k in KEEP:
                    if k in h:
                        game.headers[k] = h[k]
                print(game.accept(chess.pgn.StringExporter(variations=False, comments=False)),
                      end='\n\n', file=f)
                count += 1
    print({k: len(v) for k, v in pools.items()}, count, 'games written')


if __name__ == '__main__':
    main()
