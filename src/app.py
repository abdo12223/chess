"""Qt application bootstrap."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from config.store import ConfigStore
from src.core.controller import AppController
from src.utils.logger import setup_logging

logger = logging.getLogger(__name__)


def _load_stylesheet(app: QApplication) -> None:
    stylesheet = Path(__file__).resolve().parent / "ui" / "theme.qss"
    try:
        app.setStyleSheet(stylesheet.read_text(encoding="utf-8"))
    except OSError:
        logger.warning("Could not load stylesheet: %s", stylesheet)


def run(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    force_mock = "--mock" in args
    args = [arg for arg in args if arg != "--mock"]

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args)
    app.setApplicationName("Chess Assistant")
    app.setApplicationDisplayName("Chess Assistant")
    app.setOrganizationName("ChessAssistant")

    setup_logging()
    _load_stylesheet(app)

    store = ConfigStore()
    controller = AppController(
        store,
        force_mock=force_mock,
        qt_platform=QGuiApplication.platformName(),
    )
    controller.start()
    return app.exec()
