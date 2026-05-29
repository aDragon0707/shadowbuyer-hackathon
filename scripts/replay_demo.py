"""Run the offline ShadowBuyer demo replay from a source checkout."""

from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_ROOT))

from shadowbuyer.demo_replay import main  # noqa: E402


if __name__ == "__main__":
    main()
