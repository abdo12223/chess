"""Choose the capture and overlay backends for the current session."""

from __future__ import annotations

import logging
import os
import sys

from src.config.settings import CONFIG_DIR
from src.utils.platform.base import Platform
from src.utils.platform.capture import MockCapture, MssCapture, NullCapture
from src.utils.platform.overlay import (
    NoopOverlayBackend,
    WaylandOverlayBackend,
    WindowsOverlayBackend,
    X11OverlayBackend,
)
from src.utils.platform.portal_capture import PortalCapture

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


def session_is_wayland(qt_platform: str | None = None) -> bool:
    """True when the *desktop session* is Wayland.

    This is deliberately independent of ``QGuiApplication.platformName()``:
    the app may run its windows through XWayland (``xcb``) while the desktop
    itself is Wayland. Screen capture must then still use the portal, because
    ``mss``/X11 capture only sees other X11 windows, not the native Wayland
    desktop.
    """
    qpa = (qt_platform or "").lower()
    if qpa.startswith("wayland"):
        return True
    session = (os.environ.get("XDG_SESSION_TYPE") or "").lower()
    if session.startswith("wayland"):
        return True
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def _overlay_for_qt(qt_platform: str | None):
    qpa = (qt_platform or os.environ.get("QT_QPA_PLATFORM") or "").lower()
    if qpa.startswith("wayland"):
        return WaylandOverlayBackend()
    return X11OverlayBackend()


def create_platform(
    force_mock: bool = False, qt_platform: str | None = None
) -> Platform:
    """Create the platform bundle.

    ``qt_platform`` should be ``QGuiApplication.platformName()`` after the
    QApplication exists. It decides how *windows* are managed, while
    ``XDG_SESSION_TYPE``/``WAYLAND_DISPLAY`` decide how the *desktop* is
    captured.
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
        wayland = session_is_wayland(qt_platform)
        if wayland:
            overlay = _overlay_for_qt(qt_platform)
            if PortalCapture.is_available():
                logger.info(
                    "Wayland session detected; using portal capture (Qt platform %s)",
                    qt_platform or os.environ.get("QT_QPA_PLATFORM") or "default",
                )
                return Platform(
                    name="wayland",
                    capture_factory=lambda: PortalCapture(
                        restore_token_path=CONFIG_DIR / "portal_restore_token"
                    ),
                    overlay_backend=overlay,
                    supports_capture=True,
                    warning=(
                        "Wayland: share the monitor with the chessboard when "
                        "the desktop asks for screen-sharing permission."
                    ),
                )
            logger.warning(
                "Wayland session detected, but PortalCapture is unavailable; falling back to demo mode"
            )
            return Platform(
                name="wayland",
                capture_factory=lambda: NullCapture(
                    "Native Wayland screen capture is not supported. "
                    "Install GStreamer (pipewiresrc) and jeepney, "
                    "or run under X11/XWayland."
                ),
                overlay_backend=overlay,
                supports_capture=False,
                warning=(
                    "Wayland detected: real screen capture is unavailable. "
                    "Install GStreamer + jeepney or use an X11 session."
                ),
            )
        logger.info("X11 session detected; using mss capture")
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
