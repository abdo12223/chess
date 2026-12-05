import cv2


class BoardDetector:
    def __init__(self):
        self.window_name = "Select Chess Board"
        self.roi = None
        self.image = None
        self.clone = None
        self.drawing = False
        self.start_point = None


    def _clamp(self, x, y):
        h, w = self.image.shape[:2]
        return max(0, min(x, w)), max(0, min(y, h))


    def mouse_callback(self, event, x, y, flags, param):
        x, y = self._clamp(x, y)
        
        if event == cv2.EVENT_LBUTTONDOWN:
            self.drawing = True
            self.start_point = (x, y)
            
        elif event == cv2.EVENT_MOUSEMOVE and self.drawing:
            self.clone = self.image.copy()
            cv2.rectangle(self.clone, self.start_point, (x, y), (0, 255, 0), 2)
            cv2.imshow(self.window_name, self.clone)
            
        elif event == cv2.EVENT_LBUTTONUP:
            self.drawing = False
            
            x1, y1 = self.start_point
            x2, y2 = x, y
            
            left = min(x1, x2)
            top = min(y1, y2)
            width = abs(x2 - x1)
            height = abs(y2 - y1)
            
            if width > 0 and height > 0:
                self.roi = (left, top, width, height)
                
            self.clone = self.image.copy()
            cv2.rectangle(
                self.clone,
                (left, top),
                (left + width, top + height),
                (0, 255, 0),
                2
            )
            cv2.imshow(self.window_name, self.clone)


    def select_board(self, image):
        self.image = image.copy()
        self.clone = image.copy()
        self.roi = None
        
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(
            self.window_name,
            cv2.WND_PROP_FULLSCREEN,
            cv2.WINDOW_FULLSCREEN
        )
        cv2.setMouseCallback(self.window_name, self.mouse_callback)
        cv2.imshow(self.window_name, self.clone)
        
        while True:
            key = cv2.waitKey(1) & 0xFF
            
            if cv2.getWindowProperty(self.window_name, cv2.WND_PROP_VISIBLE) < 1:
                self.roi = None
                break
            
            if key == 13 and self.roi is not None:
                break
            elif key == 27:
                self.roi = None
                break
            
        cv2.destroyAllWindows()
        return self.roi


    def crop_board(self, image):
        if self.roi is None:
            return None
        x, y, width, height = self.roi
        return image[y:y + height, x:x + width]