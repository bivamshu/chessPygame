import os

# Board area (square) and side panel
BOARD_SIZE = 800
PANEL_WIDTH = 320

# Screen dimensions
WIDTH = BOARD_SIZE                    # width of the board area
HEIGHT = BOARD_SIZE
WINDOW_WIDTH = BOARD_SIZE + PANEL_WIDTH

# Board dimensions
ROWS = 8
COLS = 8
SQSIZE = BOARD_SIZE // COLS

# Print FENs and engine info to the console
DEBUG = False

# Absolute path to the assets folder, so the game runs from any working directory
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets')

# Folder where the GUI saves PGN files
GAMES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'games')
