"""Coordinate mapping between the screen, Qt and the chess board.

There are three coordinate systems:

* physical pixels: what ``mss`` captures and what the calibration stores
* Qt logical pixels: what window geometry and painters use
* board-local pixels: 0..size inside the overlay window

``BoardGeometry`` is the single source of truth for converting a chess square
to a rectangle on the overlay and back. It is deliberately Qt-only but does
not need a ``QApplication`` instance, so it is easy to unit test.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import chess
from PySide6.QtCore import QPointF, QRectF

from src.config.store import BoardCalibration


def find_monitor_for_screen(
    screen_name: str,
    logical_width: float,
    logical_height: float,
    dpr: float,
    monitors: list[dict],
) -> dict | None:
    """Find the mss monitor that belongs to a Qt screen.

    mss reports physical pixels. Qt reports logical pixels, so the expected
    physical size is ``logical * dpr``. Size matching works for normal desktop
    layouts; the output name is used as a tie-breaker when available.
    """
    target_width = round(logical_width * dpr)
    target_height = round(logical_height * dpr)

    candidates = [
        monitor
        for monitor in monitors
        if abs(int(monitor.get("width") or 0) - target_width) <= 1
        and abs(int(monitor.get("height") or 0) - target_height) <= 1
    ]
    if not candidates:
        return None

    if screen_name:
        for monitor in candidates:
            output = str(monitor.get("output") or "")
            if output and (
                screen_name == output or screen_name in output or output in screen_name
            ):
                return monitor
    return candidates[0]


def make_calibration(
    logical_origin: tuple[float, float],
    local_rect: QRectF,
    dpr: float,
    monitor: dict | None,
    screen_name: str,
    orientation: str,
    inset: float = 0.0,
) -> BoardCalibration:
    """Turn a selection inside a fullscreen Qt window into a calibration.

    ``logical_origin`` is the top-left of the screen in Qt global logical
    coordinates. ``local_rect`` is the selection in that window's local
    coordinates. The rectangle is forced to a square because chessboards are
    square; the shorter side wins so the selection never grows outside the
    drag area.
    """
    if local_rect.width() <= 0 or local_rect.height() <= 0:
        raise ValueError("selection must have a positive size")

    side = min(local_rect.width(), local_rect.height())
    x = local_rect.x()
    y = local_rect.y()

    logical_x = logical_origin[0] + x
    logical_y = logical_origin[1] + y
    if monitor is not None:
        physical_x = int(monitor.get("left", 0)) + round(x * dpr)
        physical_y = int(monitor.get("top", 0)) + round(y * dpr)
    else:
        physical_x = round(logical_x * dpr)
        physical_y = round(logical_y * dpr)
    physical_size = max(1, round(side * dpr))

    return BoardCalibration(
        logical_x=logical_x,
        logical_y=logical_y,
        logical_size=side,
        physical_x=physical_x,
        physical_y=physical_y,
        physical_size=physical_size,
        screen_name=screen_name,
        dpr=dpr,
        orientation=orientation,
        inset=inset,
    )


@dataclass(frozen=True)
class BoardGeometry:
    """A calibrated board and its square mapping."""

    logical_rect: QRectF
    physical_rect: tuple[int, int, int, int]
    screen_name: str = ""
    dpr: float = 1.0
    orientation: str = "white"
    inset: float = 0.0

    def __post_init__(self) -> None:
        if self.orientation not in ("white", "black"):
            raise ValueError("orientation must be 'white' or 'black'")
        if self.logical_rect.width() <= 0 or self.logical_rect.height() <= 0:
            raise ValueError("logical rect must be positive")
        if self.physical_rect[2] <= 0 or self.physical_rect[3] <= 0:
            raise ValueError("physical rect must be positive")

    @classmethod
    def from_calibration(cls, calibration: BoardCalibration) -> BoardGeometry:
        return cls(
            logical_rect=QRectF(
                calibration.logical_x,
                calibration.logical_y,
                calibration.logical_size,
                calibration.logical_size,
            ),
            physical_rect=calibration.physical_rect,
            screen_name=calibration.screen_name,
            dpr=calibration.dpr,
            orientation=calibration.orientation,
            inset=calibration.inset,
        )

    @property
    def size(self) -> float:
        return self.logical_rect.width()

    @property
    def cell_size(self) -> float:
        return max(1.0, (self.size - 2 * self.inset) / 8.0)

    def _col_row(self, square: int) -> tuple[int, int]:
        file_index = chess.square_file(square)
        rank_index = chess.square_rank(square)
        if self.orientation == "white":
            return file_index, 7 - rank_index
        return 7 - file_index, rank_index

    def square_rect(self, square: int) -> QRectF:
        """Square rectangle in overlay-local coordinates (0..size)."""
        col, row = self._col_row(square)
        cell = self.cell_size
        return QRectF(
            self.inset + col * cell,
            self.inset + row * cell,
            cell,
            cell,
        )

    def square_center(self, square: int) -> QPointF:
        return self.square_rect(square).center()

    def square_at(self, point: QPointF) -> int | None:
        """Map an overlay-local point back to a chess square."""
        cell = self.cell_size
        if cell <= 0:
            return None
        col = math.floor((point.x() - self.inset) / cell)
        row = math.floor((point.y() - self.inset) / cell)
        if not (0 <= col < 8 and 0 <= row < 8):
            return None
        if self.orientation == "white":
            file_index, rank_index = col, 7 - row
        else:
            file_index, rank_index = 7 - col, row
        return chess.square(file_index, rank_index)
