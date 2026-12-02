"""Forecast apartment prices of the capital region from subway ridership (data through ~/market-data-hub)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB = ROOT / "web"
sys.path.insert(0, str(Path.home() / "market-data-hub"))
