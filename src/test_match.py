"""Quick v7 vs v6 series. For more options use: python src/match_manager.py --help"""
from match_manager import MatchManager
from v7 import IntelligentBot as BotV7
from v6 import IntelligentBot as BotV6

if __name__ == "__main__":
    manager = MatchManager(BotV7, BotV6, depth=3, name_a='v7', name_b='v6')
    manager.run_series(games=20)
