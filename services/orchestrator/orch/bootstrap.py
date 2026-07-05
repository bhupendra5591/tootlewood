"""Puts the monorepo's shared packages, the agents/ namespace, and the video
adapter on sys.path. Import this before anything that reaches into `pipeline`,
`settings`, an agent package, or the video adapter."""

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]

for _pkg in ("shared_types", "config"):
    sys.path.insert(0, str(_REPO_ROOT / "packages" / _pkg))

sys.path.insert(0, str(_REPO_ROOT / "agents"))
sys.path.insert(0, str(_REPO_ROOT / "services" / "video-adapter"))
