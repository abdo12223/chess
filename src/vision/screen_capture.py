import cv2
import mss
import numpy as np


class ScreenCapture:
    def __init__(self):
        self.sct = mss.mss()


    def get_monitors(self):
        return self.sct.monitors


    def _to_bgr(self, screenshot):
        image = np.array(screenshot)
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)


    def capture_screen(self, monitor_number=1):
        if monitor_number < 0 or monitor_number >= len(self.sct.monitors):
            raise ValueError("Invalid monitor number")
        
        screenshot = self.sct.grab(self.sct.monitors[monitor_number])
        return self._to_bgr(screenshot)


    def capture_region(self, left, top, width, height):
        if width <= 0 or height <= 0:
            raise ValueError("Width and height must be positive")
        
        region = {
            "left": left,
            "top": top,
            "width": width,
            "height": height
        }
        
        screenshot = self.sct.grab(region)
        return self._to_bgr(screenshot)


    def save_screenshot(self, image, path):
        if image is None:
            raise ValueError("Image is empty")
        cv2.imwrite(path, image)


    def close(self):
        self.sct.close()


    def __enter__(self):
        return self


    def __exit__(self, exc_type, exc_value, traceback):
        self.close()