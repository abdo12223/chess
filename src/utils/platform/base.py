"""Platform abstractions for capture and overlay behaviour."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np


class CaptureError(RuntimeError):
    """Raised when a screen capture backend cannot provide a frame."""


@runtime_checkable
class CaptureBackend(Protocol):
    name: str

    def capture(self, rect: tuple[int, int, int, int]) -> np.ndarray: ...

    def monitors(self) -> list[dict]: ...

    def close(self) -> None: ...


@runtime_checkable
class OverlayBackend(Protocol):
    name: str
    needs_hide_during_capture: bool

    def apply(self, window: Any) -> None: ...

    def exclude_from_capture(self, window: Any) -> None: ...

    def restore_capture(self, window: Any) -> None: ...


@dataclass
class Platform:
    name: str
    capture_factory: Callable[[], CaptureBackend]
    overlay_backend: OverlayBackend
    supports_capture: bool = True
    warning: str = ""
    is_mock: bool = False
