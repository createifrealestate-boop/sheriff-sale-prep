"""The market (city) this run is for: MARKET environment variable, default pittsburgh. Settings: reference/markets.json."""
import json, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALL = {k: v for k, v in json.load(open(ROOT / "reference" / "markets.json")).items() if not k.startswith("_")}
KEY = (os.environ.get("MARKET") or "pittsburgh").strip().lower()
if KEY not in ALL:
    raise SystemExit(f"unknown MARKET {KEY!r}; known: {', '.join(ALL)}")
M = ALL[KEY]
DEFAULT = KEY == "pittsburgh"
STATE_DIR = ROOT / "state" / M["folder"]
