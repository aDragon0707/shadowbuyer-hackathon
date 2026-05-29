"""Pytest path guard for the hackathon repository.

Several local ShadowBuyer workspaces can exist on the same machine. Tests must
exercise this repository's `src/` tree, not an editable install from another
workspace.
"""

from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"

if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
