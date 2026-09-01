import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, Optional

import cv2
import numpy as np
from ultralytics import YOLO

from config import CAMERA, DETECTION, EMISSION, UI
from emission_model import EmissionCalculator
from calibration import PerspectiveCalibrator


@dataclass
class FrameResult:
    frame_rgb: np.ndarray
    fps: float
    co2_step_g: float
    co2_rate_g_per_min: float
    co2_grand_total_g: float
    idling_count: int
    vehicle_counts: Dict[str, int]
    co2_by_type: Dict[str, float]
    is_alert: bool
    alert_message: str = ""


class TrafficPipeline:

    def __init__(self, camera_index: int = None, confidence: float = None):
        self.camera_index = camera_index if camera_index is not None else CAMERA.default_index
        self.confidence = confidence if confidence is not None else DETECTION.default_confidence

        self.model = self._load_model()
        self.calc = EmissionCalculator()
        self.calibrator = PerspectiveCalibrator()

        self.positions: Dict[int, deque] = defaultdict(
            lambda: deque(maxlen=UI.track_history_len)
        )
        self.co2_history: deque = deque(maxlen=5000)
        self.heatmap = np.zeros(UI.heatmap_grid, dtype=np.float32)

        self.cap: Optional[cv2.VideoCapture] = None
        self._prev_time = time.time()
        self.alert_threshold_g_per_min = EMISSION.default_alert_threshold_g_per_min

    @staticmethod
    def _load_model() -> YOLO:
        return YOLO(DETECTION.model_path)

    def open_camera(self) -> bool:
        backend = cv2.CAP_DSHOW if CAMERA.use_dshow_on_windows else 0
        self.cap = cv2.VideoCapture(self.camera_index, backend)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            return False

        self.cap.set(cv2.CAP_PROP_FPS, CAMERA.target_fps)
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*CAMERA.fourcc))
        return True

    def release_camera(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def calibrate_perspective(self, src_pixels: list, dst_meters: list):
        self.calibrator.calibrate(src_pixels, dst_meters)

    def set_alert_threshold(self, value: float):
        self.alert_threshold_g_per_min = value

    def _update_heatmap(self, x_px: float, y_px: float, frame_w: int, frame_h: int):
        gx = min(int(x_px / frame_w * UI.heatmap_grid[0]), UI.heatmap_grid[0] - 1)
        gy = min(int(y_px / frame_h * UI.heatmap_grid[1]), UI.heatmap_grid[1] - 1)
        self.heatmap[gy, gx] += 1

    def _rolling_co2_rate(self, now: float) -> float:
        cutoff = now - EMISSION.rolling_window_seconds
        recent = [g for (t, g) in self.co2_history if t >= cutoff]
        if not recent:
            return 0.0
        return (sum(recent) / EMISSION.rolling_window_seconds) * 60.0

    def process_next_frame(self) -> Optional[FrameResult]:
        if self.cap is None:
            raise RuntimeError("Camera not opened. Call open_camera() first.")

        ok, frame = self.cap.read()
        if not ok:
            return None

        now = time.time()
        dt = now - self._prev_time
        self._prev_time = now
        h, w = frame.shape[:2]

        results = self.model.track(
            frame,
            persist=True,
            classes=list(DETECTION.vehicle_classes.keys()),
            conf=self.confidence,
            tracker=DETECTION.tracker,
            verbose=False,
        )

        step_co2 = 0.0
        if results and results[0].boxes is not None and results[0].boxes.id is not None:
            boxes = results[0].boxes.xyxy.cpu().numpy()
            ids = results[0].boxes.id.cpu().numpy().astype(int)
            clss = results[0].boxes.cls.cpu().numpy().astype(int)

            for box, vid, cls_id in zip(boxes, ids, clss):
                x1, y1, x2, y2 = box
                cx, cy = float((x1 + x2) / 2), float((y1 + y2) / 2)
                vehicle_type = DETECTION.vehicle_classes.get(cls_id, "car")

                self.positions[vid].append((cx, cy, now))
                self._update_heatmap(cx, cy, w, h)

                speed_kmh = 0.0
                if len(self.positions[vid]) >= 2:
                    px, py, pt = self.positions[vid][-2]
                    d_t = now - pt
                    if d_t > 0:
                        dist_m = self.calibrator.distance_meters((px, py), (cx, cy))
                        speed_kmh = (dist_m / d_t) * 3.6

                co2_step = self.calc.update(int(vid), vehicle_type, speed_kmh, dt, now)
                step_co2 += co2_step

                is_idle = speed_kmh < EMISSION.idle_speed_threshold_kmh
                color = (0, 165, 255) if is_idle else (0, 200, 0)
                cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
                label = f"ID{vid} {vehicle_type} {speed_kmh:.0f}km/h"
                cv2.putText(frame, label, (int(x1), int(y1) - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

        self.calc.prune_stale(now, UI.stale_track_seconds)
        self.co2_history.append((now, step_co2))

        co2_rate = self._rolling_co2_rate(now)
        is_alert = co2_rate > self.alert_threshold_g_per_min
        alert_message = self._build_alert_message(is_alert) if is_alert else ""

        fps = 1.0 / dt if dt > 0 else 0.0
        cv2.putText(frame, f"{fps:.0f} FPS", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        return FrameResult(
            frame_rgb=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
            fps=fps,
            co2_step_g=step_co2,
            co2_rate_g_per_min=co2_rate,
            co2_grand_total_g=self.calc.grand_total_g(),
            idling_count=self.calc.idling_count(),
            vehicle_counts=self.calc.vehicle_count_by_type(),
            co2_by_type=self.calc.totals_by_type(),
            is_alert=is_alert,
            alert_message=alert_message,
        )

    def _build_alert_message(self, is_alert: bool) -> str:
        idling = self.calc.idling_count()
        if idling >= 8:
            return "Heavy idling detected — suggest extending green-light duration for this approach."
        return "CO2 rate above threshold — heavy through-traffic, consider rerouting heavy vehicles."
