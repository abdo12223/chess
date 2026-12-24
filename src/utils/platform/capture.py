"""Screen capture backends.

``MssCapture`` is used on Windows and X11. ``MockCapture`` lets the whole UI
and pipeline run without a real screen for demo mode and automated tests.
Native Wayland capture is implemented separately in ``portal_capture.py``.
"""

from __future__ import annotations

import logging

import numpy as np

from src.utils.platform.base import CaptureError

logger = logging.getLogger(__name__)


class MssCapture:
    name = "mss"

    def __init__(self) -> None:
        try:
            import mss
        except ImportError as exc:  # pragma: no cover - dependency issue
            raise CaptureError("mss is not installed") from exc

        try:
            self._sct = mss.MSS()
        except Exception as exc:
            raise CaptureError(f"Could not initialise screen capture: {exc}") from exc

    def monitors(self) -> list[dict]:
        return list(self._sct.monitors)

    def capture(self, rect: tuple[int, int, int, int]) -> np.ndarray:
        left, top, width, height = (int(value) for value in rect)
        if width <= 0 or height <= 0:
            raise CaptureError("capture rectangle must have a positive size")

        try:
            shot = self._sct.grab(
                {"left": left, "top": top, "width": width, "height": height}
            )
        except Exception as exc:
            raise CaptureError(f"Screen capture failed: {exc}") from exc

        frame = np.asarray(shot)
        if frame.ndim != 3 or frame.shape[2] < 3:
            raise CaptureError("screen capture returned an unexpected image")
        # mss returns BGRA; the pipeline expects BGR.
        return np.ascontiguousarray(frame[:, :, :3])

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:
            logger.debug("Could not close the capture backend", exc_info=True)


class MockCapture:
    """A synthetic checkerboard used for UI development and tests."""

    name = "mock"

    def __init__(self, size: int = 512) -> None:
        # Keep the synthetic board divisible by 8 so every cell has the same size.
        self.size = max(64, (int(size) // 8) * 8)
        self._frame = self._make_frame()

    def _make_frame(self) -> np.ndarray:
        frame = np.zeros((self.size, self.size, 3), dtype=np.uint8)
        light = np.array((210, 235, 235), dtype=np.uint8)  # BGR
        dark = np.array((90, 150, 120), dtype=np.uint8)  # BGR
        cell = self.size // 8
        for row in range(8):
            for col in range(8):
                frame[
                    row * cell : (row + 1) * cell,
                    col * cell : (col + 1) * cell,
                ] = light if (row + col) % 2 == 0 else dark
        return frame

    def monitors(self) -> list[dict]:
        return [
            {"left": 0, "top": 0, "width": 1920, "height": 1080},
            {
                "left": 0,
                "top": 0,
                "width": 1920,
                "height": 1080,
                "is_primary": True,
                "output": "Mock",
            },
        ]

    def capture(self, rect: tuple[int, int, int, int]) -> np.ndarray:
        return self._frame.copy()

    def close(self) -> None:
        pass


class NullCapture:
    name = "unavailable"

    def __init__(
        self, reason: str = "Screen capture is not available on this platform"
    ) -> None:
        self.reason = reason

    def monitors(self) -> list[dict]:
        return []

    def capture(self, rect: tuple[int, int, int, int]) -> np.ndarray:
        raise CaptureError(self.reason)

    def close(self) -> None:
        pass
