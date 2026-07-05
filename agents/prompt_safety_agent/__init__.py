import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages" / "shared_types"))

from .agent import run  # noqa: E402

__all__ = ["run"]
