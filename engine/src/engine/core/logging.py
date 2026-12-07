import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(level: str, logs_dir: Path) -> None:
    """Log to stderr (captured by the desktop shell) and a rotating file.

    stdout is reserved for the readiness handshake line, so nothing else may
    write to it.
    """
    logs_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    stderr = logging.StreamHandler(sys.stderr)
    stderr.setFormatter(fmt)
    file = RotatingFileHandler(logs_dir / "engine.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    file.setFormatter(fmt)

    root = logging.getLogger()
    root.handlers[:] = [stderr, file]
    root.setLevel(level.upper())
