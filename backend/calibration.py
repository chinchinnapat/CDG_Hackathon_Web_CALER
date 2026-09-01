import numpy as np
import cv2

DEFAULT_PIXELS_PER_METER = 20.0


class PerspectiveCalibrator:
    def __init__(self):
        self.homography = None

    def calibrate(self, src_pixels: list, dst_meters: list):
        src = np.array(src_pixels, dtype=np.float32)
        dst = np.array(dst_meters, dtype=np.float32)
        self.homography, _ = cv2.findHomography(src, dst)
        return self.homography

    def pixel_to_meters(self, x: float, y: float) -> tuple:
        if self.homography is None:
            return x / DEFAULT_PIXELS_PER_METER, y / DEFAULT_PIXELS_PER_METER
        point = np.array([[[x, y]]], dtype=np.float32)
        transformed = cv2.perspectiveTransform(point, self.homography)
        return float(transformed[0][0][0]), float(transformed[0][0][1])

    def distance_meters(self, p1_px: tuple, p2_px: tuple) -> float:
        x1, y1 = self.pixel_to_meters(*p1_px)
        x2, y2 = self.pixel_to_meters(*p2_px)
        return float(np.hypot(x2 - x1, y2 - y1))

    def is_calibrated(self) -> bool:
        return self.homography is not None
