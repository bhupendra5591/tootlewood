import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PACKAGES_DIR = REPO_ROOT / "packages"
for package_dir in PACKAGES_DIR.iterdir():
    if package_dir.is_dir():
        sys.path.insert(0, str(package_dir))

sys.path.insert(0, str(REPO_ROOT / "agents"))
sys.path.insert(0, str(REPO_ROOT / "services" / "video-adapter"))
sys.path.insert(0, str(REPO_ROOT / "services" / "orchestrator"))
