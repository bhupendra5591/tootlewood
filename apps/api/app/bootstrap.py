"""Puts the monorepo's shared packages on sys.path. Import this before anything
that reaches into `pipeline` or `settings` — there's no workspace package
manager wiring these up yet, so this is the seam until there is one."""

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _pkg in ("shared_types", "config"):
    sys.path.insert(0, str(_REPO_ROOT / "packages" / _pkg))
