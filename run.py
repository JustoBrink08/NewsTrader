"""Direct launcher for running from the repo root without installing: `python3 run.py scan`."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from newstrader.cli import main

if __name__ == "__main__":
    main()
