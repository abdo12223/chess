"""Qt application bootstrap."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from src.config.store import ConfigStore
from src.core.controller import AppController
from src.utils.logger import setup_logging

logger = logging.getLogger(__name__)

_PROBE = "from PySide6.QtWidgets import QApplication; QApplication([])"


def _xwayland_available() -> bool:
    """Return True when XWayland can start a Qt ``xcb`` application.

    Native Wayland gives clients no control over window stacking or position,
    so the overlay cannot stay above a browser and calibration coordinates
    drift by the height of the top bar. XWayland is an ordinary X11 client from
    Mutter's point of view: windows keep their requested position and
    always-on-top works. Screen capture still goes through the portal, because
    XWayland cannot see native Wayland windows.
    """
    try:
        result = subprocess.run(
            [sys.executable, "-c", _PROBE],
            env={**os.environ, "QT_QPA_PLATFORM": "xcb"},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _prefer_xwayland() -> None:
    """Use XWayland windows on a Wayland desktop when no platform is forced."""
    if not sys.platform.startswith("linux"):
        return
    if os.environ.get("QT_QPA_PLATFORM"):
        return
    wayland = os.environ.get("XDG_SESSION_TYPE", "").lower().startswith(
        "wayland"
    ) or bool(os.environ.get("WAYLAND_DISPLAY"))
    if not wayland or not os.environ.get("DISPLAY"):
        return
    if _xwayland_available():
        os.environ["QT_QPA_PLATFORM"] = "xcb"
        logger.info("Wayland session detected; using XWayland for window handling")
    else:
        logger.info("XWayland is unavailable; staying on the native Wayland backend")


def _clear_opencv_qt_plugin_path() -> None:
    """Remove OpenCV's bundled Qt plugin path so PySide6 loads its own Qt 6 plugins."""
    plugin_path = os.environ.get("QT_QPA_PLATFORM_PLUGIN_PATH", "")
    if "cv2" in plugin_path:
        os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)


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

    setup_logging()
    _clear_opencv_qt_plugin_path()
    # Must run before QApplication is created: Qt reads QT_QPA_PLATFORM once.
    _prefer_xwayland()

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args)
    app.setApplicationName("Chess Assistant")
    app.setApplicationDisplayName("Chess Assistant")
    app.setOrganizationName("ChessAssistant")

    _load_stylesheet(app)

    store = ConfigStore()
    controller = AppController(
        store,
        force_mock=force_mock,
        qt_platform=QGuiApplication.platformName(),
    )
    controller.start()
    return app.exec()
