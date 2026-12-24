"""Detect meaningful visual changes between consecutive board captures."""

from __future__ import annotations

import cv2
import numpy as np


class ChangeDetector:
    """Compare blurred grayscale frames to trigger analysis only on real board changes."""

    def __init__(
        self,
        threshold: int = 25,
        min_changed_pixels: int = 300,
        min_changed_ratio: float = 0.004,
    ) -> None:
        self.threshold = int(threshold)
        self.min_changed_pixels = max(1, int(min_changed_pixels))
        self.min_changed_ratio = max(0.0, float(min_changed_ratio))
        self.previous_gray: np.ndarray | None = None

    def _preprocess(self, frame: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(gray, (5, 5), 0)

    def detect_change(self, current_frame: np.ndarray) -> bool:
        current_gray = self._preprocess(current_frame)

        if self.previous_gray is None or self.previous_gray.shape != current_gray.shape:
            self.previous_gray = current_gray
            return False

        difference = cv2.absdiff(self.previous_gray, current_gray)
        _, threshold_image = cv2.threshold(
            difference,
            self.threshold,
            255,
            cv2.THRESH_BINARY,
        )

        changed_pixels = int(np.count_nonzero(threshold_image))
        min_pixels = max(
            self.min_changed_pixels,
            int(current_gray.size * self.min_changed_ratio),
        )

        if changed_pixels > min_pixels:
            self.previous_gray = current_gray
            return True

        return False

    def reset(self) -> None:
        self.previous_gray = None
