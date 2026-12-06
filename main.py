import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from app.main import app

app.frontend("/", directory=str(ROOT / "dist"), check_dir=False)

__all__ = ["app"]
