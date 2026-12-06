import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app.main import app

app.frontend("/", directory="dist", check_dir=False)

__all__ = ["app"]
