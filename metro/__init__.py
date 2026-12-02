"""Forecast apartment prices of the capital region: (a) from subway ridership, (b) with money, supply and rules too."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB = ROOT / "web"
sys.path.insert(0, str(Path.home() / "market-data-hub"))
