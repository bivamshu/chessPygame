import chess
import chess.engine
from board_adapter import BoardAdapter
from v4 import IntelligentBot

# Load Stockfish engine
engine = chess.engine.SimpleEngine.popen_uci(r"D:\stockfish\stockfish-windows-x86-64-avx2.exe")  # Change path!

# Initialize chess board
board = chess.Board()

# Create your own board representation and bot
adapter = BoardAdapter()
bot = IntelligentBot(adapter, depth=2)

# Set your bot's color (white or black)
bot_color = 'white'

def select_legal_move(bot, adapter, board, color):
    adapter.set_fen(board.fen())

    while True:
        piece, move = bot.select_move(color)

        if not move:
            print("Bot failed to produce a move.")
            return None

        from_square = chess.square(move.initial.col, 7 - move.initial.row)
        to_square = chess.square(move.final.col, 7 - move.final.row)
        chess_move = chess.Move(from_square, to_square)

        if chess_move in board.legal_moves:
            return chess_move
        else:
            print(f"Illegal move tried: {chess_move}. Retrying...")


while not board.is_game_over():
    print(board)
    print()

    if (board.turn == chess.WHITE and bot_color == 'white') or (board.turn == chess.BLACK and bot_color == 'black'):
        # Get legal move from bot
        move = select_legal_move(bot, adapter, board, bot_color)

        if move is None:
            print("Bot has no legal moves. Game over?")
            break

        board.push(move)

    else:
        # Stockfish plays
        result = engine.play(board, chess.engine.Limit(time=0.1))
        board.push(result.move)

# Show result
print("Game Over.")
print(board.result())
engine.quit()
