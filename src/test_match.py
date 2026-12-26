"""Quick v8 vs v7 series. For more options use: python src/match_manager.py --help"""
from match_manager import MatchManager
from v8 import IntelligentBot as BotV8
from v7 import IntelligentBot as BotV7

if __name__ == "__main__":
    manager = MatchManager(BotV8, BotV7, depth=3, name_a='v8', name_b='v7')
    manager.run_series(games=20)
