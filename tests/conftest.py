import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/Volumes/PyEnv/config/matplotlib")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("FIGSTUDIO_NO_PROMPTS", "1")
