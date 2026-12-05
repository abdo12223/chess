"""Split a captured board image into 64 square images.

The board is returned in reading order: top-left first, bottom-right last.
The model does not care about chess orientation; the FEN builder does, so the
splitter stays neutral and the builder applies the orientation.
"""

from __future__ import annotations

import numpy as np


class BoardSplitter:
    def __init__(self, inset_ratio: float = 0.03) -> None:
        if not 0.0 <= inset_ratio < 0.5:
            raise ValueError("inset_ratio must be in [0, 0.5)")
        self.inset_ratio = inset_ratio

    def split(self, board_bgr: np.ndarray) -> list[np.ndarray]:
        if board_bgr is None or board_bgr.ndim != 3 or board_bgr.shape[2] != 3:
            raise ValueError("expected a (H, W, 3) BGR image")

        height, width = board_bgr.shape[:2]
        if height < 8 or width < 8:
            raise ValueError("board image is too small to split into 8x8 squares")

        cell_width = width / 8.0
        cell_height = height / 8.0
        inset_x = cell_width * self.inset_ratio
        inset_y = cell_height * self.inset_ratio

        squares: list[np.ndarray] = []
        for row in range(8):
            for col in range(8):
                x0 = round(col * cell_width + inset_x)
                x1 = round((col + 1) * cell_width - inset_x)
                y0 = round(row * cell_height + inset_y)
                y1 = round((row + 1) * cell_height - inset_y)
                if x1 <= x0 or y1 <= y0:
                    raise ValueError(
                        "board image is too small after applying the inset"
                    )
                squares.append(np.ascontiguousarray(board_bgr[y0:y1, x0:x1]))

        return squares
