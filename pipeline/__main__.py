"""python -m pipeline: build everything from the sources, in order."""

from __future__ import annotations

import subprocess
import sys

STEPS = [
    ("Download the sources", ["pipeline.fetch"]),
    ("Read the gradings in the printed editions", ["pipeline.primary"]),
    ("Read the rulings that scholars wrote into their editions of the Sunan and the anthologies", ["pipeline.printed"]),
    ("Cross-check narrators against a second dataset", ["pipeline.cross_check"]),
    ("Build the collections", ["pipeline.build_core"]),
    ("Write narrators' names in Latin letters", ["pipeline.names"]),
    ("Index the Arabic library", ["pipeline.build_library"]),
    ("Index the collections and place explanations", ["pipeline.build_search"]),
    ("Read the fatwas, and find where they quote a hadith", ["pipeline.build_fatwas"]),
    ("Match the Urdu translations to the entries", ["pipeline.urdu"]),
    ("Turn the texts into vectors (the long step: about three hours on a laptop CPU the first time)", ["pipeline.embed_corpus"]),
    ("Take out the Urdu translations that do not fit their entry", ["pipeline.urdu", "check"]),
    ("Tie each quotation in a fatwa to its narration", ["pipeline.link"]),
]

if __name__ == "__main__":
    for title, args in STEPS:
        print(f"\n== {title}", flush=True)
        subprocess.run([sys.executable, "-m", *args], check=True)
    print("\nDone. Start the site with: uv run python -m app")
