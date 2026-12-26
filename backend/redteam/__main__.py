"""python -m redteam runs every attack and prints how it ended. With --write it also updates the two files about it."""

import logging
import os
import sys

from redteam import throwaway_app

os.environ["ANTHROPIC_API_KEY"] = ""  # the AI is a script here, so a real key has no business in this process
logging.disable()

with throwaway_app():
    from redteam import board

    logging.disable(logging.NOTSET)
    logging.getLogger().handlers.clear()
    results = board.run()
    print(board.as_text(results))
    if "--write" in sys.argv:
        board.write(results)
