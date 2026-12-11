from functools import lru_cache

import pygame


@lru_cache(maxsize=None)
def load_texture(path):
    """Load an image from disk once and reuse it for every frame."""
    return pygame.image.load(path)
