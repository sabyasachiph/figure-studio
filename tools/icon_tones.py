"""Print the recolour tones of a colour: python tools/icon_tones.py "#d4a017"."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from figstudio.icons import TONES, tone  # noqa: E402

colour = sys.argv[1] if len(sys.argv) > 1 else "#d4a017"
for name in TONES:
    if name.startswith("main"):
        print(f"{name.replace('main', '<tone>'):14s} {tone(colour, name)}")
