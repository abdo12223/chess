import cv2
import numpy as np


class ChangeDetector:
    def __init__(self, threshold=25, min_changed_pixels=300):
        self.threshold = threshold
        self.min_changed_pixels = min_changed_pixels
        self.previous_gray = None

    def _preprocess(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(gray, (5, 5), 0)

    def detect_change(self, current_frame):
        current_gray = self._preprocess(current_frame)
        
        if self.previous_gray is None or self.previous_gray.shape != current_gray.shape:
            self.previous_gray = current_gray
            return False
        
        difference = cv2.absdiff(self.previous_gray, current_gray)
        
        _, threshold_image = cv2.threshold(
            difference,
            self.threshold,
            255,
            cv2.THRESH_BINARY
        )
        
        changed_pixels = np.count_nonzero(threshold_image)
        
        if changed_pixels > self.min_changed_pixels:
            self.previous_gray = current_gray
            return True
        
        return False


    def reset(self):
        self.previous_gray = None