import numpy as np
import cv2


DEFAULT_PIXELS_PER_METER = 20.0


class PerspectiveCalibrator:
    """
    Converts image pixel coordinates into real-world meter coordinates.

    If no perspective calibration has been performed, a simple fallback
    scale of DEFAULT_PIXELS_PER_METER is used.
    """

    def __init__(self):
        self.homography = None

    def calibrate(self, src_pixels: list, dst_meters: list):
        if len(src_pixels) < 4 or len(dst_meters) < 4:
            raise ValueError(
                "Perspective calibration requires at least 4 points."
            )

        if len(src_pixels) != len(dst_meters):
            raise ValueError(
                "src_pixels and dst_meters must contain the same number of points."
            )

        src = np.array(src_pixels, dtype=np.float32)
        dst = np.array(dst_meters, dtype=np.float32)

        self.homography, _ = cv2.findHomography(src, dst)

        if self.homography is None:
            raise ValueError("Could not calculate perspective homography.")

        return self.homography

    def pixel_to_meters(self, x: float, y: float) -> tuple:
        if self.homography is None:
            return (
                x / DEFAULT_PIXELS_PER_METER,
                y / DEFAULT_PIXELS_PER_METER,
            )

        point = np.array([[[x, y]]], dtype=np.float32)

        transformed = cv2.perspectiveTransform(
            point,
            self.homography,
        )

        return (
            float(transformed[0][0][0]),
            float(transformed[0][0][1]),
        )

    def distance_meters(
        self,
        p1_px: tuple,
        p2_px: tuple,
    ) -> float:

        x1, y1 = self.pixel_to_meters(*p1_px)
        x2, y2 = self.pixel_to_meters(*p2_px)

        return float(
            np.hypot(
                x2 - x1,
                y2 - y1,
            )
        )

    def is_calibrated(self) -> bool:
        return self.homography is not None

    def reset(self):
        self.homography = None