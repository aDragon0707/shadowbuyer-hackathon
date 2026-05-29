"""Run the live audit CLI with this repository's src package first."""

from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"

sys.path.insert(0, str(SRC_ROOT))

from shadowbuyer.main import main  # noqa: E402


if __name__ == "__main__":
    main()
