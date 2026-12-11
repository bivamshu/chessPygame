from match_manager import MatchManager
from v6 import IntelligentBot as BotV6
from v4 import IntelligentBot as BotV4

if __name__ == "__main__":
    manager = MatchManager(BotV6, BotV4, depth=2, name_a='v6', name_b='v4')
    manager.run_series(games=20)
