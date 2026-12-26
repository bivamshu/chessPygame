"""Play our bot against Stockfish (any UCI engine) - a series with alternating colours.

Usage (from the repo root):
    python src/bot_vs_stockfish.py --path C:/stockfish/stockfish.exe --games 10 --elo 1500
    STOCKFISH_PATH=... python src/bot_vs_stockfish.py --bot v8 --depth 4 --skill 3 --pgn sf.pgn

Strength limiting: --elo (UCI_Elo, about 1320-3190) or --skill (Skill Level 0-20).
A series against a limited engine gives an Elo estimate for our bot:
    our Elo ~= engine Elo + reported Elo difference.
"""
import argparse
import os

from match_manager import MatchManager, resolve_bot, BOT_SPECS
from stockfish_bot import StockfishBot


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--path', default=os.environ.get('STOCKFISH_PATH'),
                   help='engine executable (default: $STOCKFISH_PATH)')
    p.add_argument('--bot', default='v8', choices=[k for k in BOT_SPECS if k != 'stockfish'])
    p.add_argument('--depth', type=int, default=3, help='our bot depth')
    p.add_argument('--time-limit', type=float, help='our bot seconds per move (v7/v8)')
    p.add_argument('--games', type=int, default=2)
    p.add_argument('--elo', type=int, help='limit engine strength to this Elo')
    p.add_argument('--skill', type=int, help='engine Skill Level 0-20')
    p.add_argument('--movetime', type=float, default=0.1, help='engine seconds per move')
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--show', action='store_true')
    p.add_argument('--pgn')
    p.add_argument('--csv')
    p.add_argument('--json')
    args = p.parse_args()
    if not args.path:
        p.error('give --path or set STOCKFISH_PATH')

    sf_kwargs = {'path': args.path, 'elo': args.elo, 'skill': args.skill, 'movetime': args.movetime}
    bot_kwargs = {'time_limit': args.time_limit} if args.time_limit and args.bot in ('v7', 'v8') else {}
    sf_name = 'stockfish' + (f'@{args.elo}' if args.elo else '') + \
              (f'/skill{args.skill}' if args.skill is not None else '')

    mm = MatchManager(resolve_bot(args.bot), StockfishBot, depth=args.depth,
                      name_a=args.bot, name_b=sf_name, a_kwargs=bot_kwargs, b_kwargs=sf_kwargs)
    score = mm.run_series(args.games, workers=args.workers, show=args.show,
                          pgn_path=args.pgn, csv_path=args.csv, json_path=args.json)
    if args.elo and score['elo'] not in (float('inf'), float('-inf')):
        print(f"\nEstimated {args.bot} Elo: {args.elo + score['elo']:.0f} "
              f"+/- {score['elo_margin']:.0f} (vs engine limited to {args.elo})")


if __name__ == '__main__':
    main()
