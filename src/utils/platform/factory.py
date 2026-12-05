"""Choose the capture and overlay backends for the current session."""

from __future__ import annotations

import logging
import os
import sys

from src.utils.platform.base import Platform
from src.utils.platform.capture import MockCapture, MssCapture, NullCapture
from src.utils.platform.overlay import (
    NoopOverlayBackend,
    WaylandOverlayBackend,
    WindowsOverlayBackend,
    X11OverlayBackend,
)

logger = logging.getLogger(__name__)


def _mock_platform() -> Platform:
    return Platform(
        name="mock",
        capture_factory=MockCapture,
        overlay_backend=NoopOverlayBackend(),
        supports_capture=True,
        warning="Demo mode: using a synthetic board and mock model.",
        is_mock=True,
    )


def create_platform(
    force_mock: bool = False, qt_platform: str | None = None
) -> Platform:
    """Create the platform bundle.

    ``qt_platform`` should be ``QGuiApplication.platformName()`` after the
    QApplication exists. It is more reliable than environment variables when
    the user forces ``QT_QPA_PLATFORM=xcb``.
    """
    if force_mock:
        return _mock_platform()

    if sys.platform == "win32":
        return Platform(
            name="windows",
            capture_factory=MssCapture,
            overlay_backend=WindowsOverlayBackend(),
            supports_capture=True,
        )

    if sys.platform.startswith("linux"):
        session = (qt_platform or os.environ.get("XDG_SESSION_TYPE") or "").lower()
        if session == "wayland" or session.startswith("wayland"):
            return Platform(
                name="wayland",
                capture_factory=lambda: NullCapture(
                    "Native Wayland screen capture is not supported. "
                    "Run under X11/XWayland or use demo mode."
                ),
                overlay_backend=WaylandOverlayBackend(),
                supports_capture=False,
                warning=(
                    "Wayland detected: real screen capture is unavailable. "
                    "Demo mode is enabled; use an X11 session for real capture."
                ),
            )
        return Platform(
            name="x11",
            capture_factory=MssCapture,
            overlay_backend=X11OverlayBackend(),
            supports_capture=True,
        )

    return Platform(
        name="unknown",
        capture_factory=lambda: NullCapture("Unsupported platform"),
        overlay_backend=NoopOverlayBackend(),
        supports_capture=False,
        warning="Screen capture is not supported on this platform.",
    )
