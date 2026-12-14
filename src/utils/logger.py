"""Application logging setup.

One rotating file in ``logs/`` plus console output. Call ``setup_logging()``
once from the entry point, before creating the main window.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.config.settings import LOG_DIR

_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def setup_logging(
    level: int = logging.INFO, log_dir: Path | None = None
) -> logging.Logger:
    root = logging.getLogger()
    if getattr(root, "_chess_assistant_configured", False):
        return logging.getLogger("chess_assistant")

    directory = Path(log_dir) if log_dir is not None else LOG_DIR
    directory.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(_FORMAT)

    file_handler = RotatingFileHandler(
        directory / "chess_assistant.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(level)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(level)

    root.setLevel(level)
    root.addHandler(file_handler)
    root.addHandler(console_handler)
    root._chess_assistant_configured = True  # type: ignore[attr-defined]

    logger = logging.getLogger("chess_assistant")
    logger.info("Logging to %s", directory / "chess_assistant.log")
    return logger
