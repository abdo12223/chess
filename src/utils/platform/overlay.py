"""Overlay platform helpers.

The overlay is a transparent, click-through window. Windows has native APIs
for click-through and for excluding a window from screen captures. On Linux
the overlay must be hidden for the duration of a capture instead.
"""

from __future__ import annotations

import ctypes
import logging
import sys

logger = logging.getLogger(__name__)


class NoopOverlayBackend:
    name = "noop"
    needs_hide_during_capture = False

    def apply(self, window) -> None:
        pass

    def exclude_from_capture(self, window) -> None:
        pass

    def restore_capture(self, window) -> None:
        pass


class X11OverlayBackend(NoopOverlayBackend):
    name = "x11"
    needs_hide_during_capture = True


class WaylandOverlayBackend(NoopOverlayBackend):
    name = "wayland"
    needs_hide_during_capture = True


class WindowsOverlayBackend(NoopOverlayBackend):
    name = "windows"
    needs_hide_during_capture = False

    _GWL_EXSTYLE = -20
    _WS_EX_LAYERED = 0x00080000
    _WS_EX_TRANSPARENT = 0x00000020
    _WS_EX_TOOLWINDOW = 0x00000080
    _WS_EX_NOACTIVATE = 0x08000000
    _WDA_EXCLUDEFROMCAPTURE = 0x00000011
    _WDA_NONE = 0x00000000

    def _hwnd(self, window) -> int | None:
        if sys.platform != "win32":
            return None
        try:
            return int(window.winId())
        except Exception:  # noqa: BLE001 - window may not be created yet
            return None

    @staticmethod
    def _user32():
        """Return user32 plus pointer-sized style helpers with correct signatures."""
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
        return user32, get_long, set_long

    def apply(self, window) -> None:
        hwnd = self._hwnd(window)
        if not hwnd:
            return
        try:
            _user32, get_long, set_long = self._user32()
            style = get_long(hwnd, self._GWL_EXSTYLE)
            style |= (
                self._WS_EX_LAYERED
                | self._WS_EX_TRANSPARENT
                | self._WS_EX_TOOLWINDOW
                | self._WS_EX_NOACTIVATE
            )
            set_long(hwnd, self._GWL_EXSTYLE, style)
        except Exception:
            logger.exception("Could not apply native overlay styles")

    def exclude_from_capture(self, window) -> None:
        hwnd = self._hwnd(window)
        if not hwnd:
            return
        try:
            user32, _get_long, _set_long = self._user32()
            if not user32.SetWindowDisplayAffinity(hwnd, self._WDA_EXCLUDEFROMCAPTURE):
                logger.warning(
                    "SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) failed"
                )
        except Exception:
            logger.exception("Could not exclude the overlay from screen capture")

    def restore_capture(self, window) -> None:
        hwnd = self._hwnd(window)
        if not hwnd:
            return
        try:
            user32, _get_long, _set_long = self._user32()
            user32.SetWindowDisplayAffinity(hwnd, self._WDA_NONE)
        except Exception:
            logger.debug("Could not restore overlay capture affinity", exc_info=True)
