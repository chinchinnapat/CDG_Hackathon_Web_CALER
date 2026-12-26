
import time

from collections import defaultdict, deque

from dataclasses import dataclass

from typing import Dict, Optional

import cv2

import numpy as np

from ultralytics import YOLO

from config import (
    CAMERA,
    DETECTION,
    EMISSION,
    UI,
)

from emission_model import (
    EmissionCalculator,
)

from calibration import (
    PerspectiveCalibrator,
)


# ============================================================
# FRAME RESULT
# ============================================================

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


# ============================================================
# TRAFFIC PIPELINE
# ============================================================

class TrafficPipeline:

    def __init__(
        self,
        camera_index: int = None,
        confidence: float = None,
    ):

        # ====================================================
        # CAMERA
        # ====================================================

        self.camera_index = (

            camera_index

            if camera_index is not None

            else CAMERA.default_index
        )

        # ====================================================
        # CONFIDENCE
        # ====================================================

        self.confidence = (

            confidence

            if confidence is not None

            else DETECTION.default_confidence
        )

        # ====================================================
        # LOAD CUSTOM YOLO MODEL
        # ====================================================

        self.model = self._load_model()

        # ====================================================
        # EMISSION CALCULATOR
        # ====================================================

        self.calc = EmissionCalculator()

        # ====================================================
        # PERSPECTIVE CALIBRATION
        # ====================================================

        self.calibrator = PerspectiveCalibrator()

        # ====================================================
        # TRACK HISTORY
        # ====================================================

        self.positions: Dict[
            int,
            deque
        ] = defaultdict(

            lambda: deque(
                maxlen=UI.track_history_len
            )
        )

        # ====================================================
        # CO2 HISTORY
        # ====================================================

        self.co2_history: deque = deque(
            maxlen=5000
        )

        # ====================================================
        # HEATMAP
        # ====================================================

        self.heatmap = np.zeros(
            UI.heatmap_grid,
            dtype=np.float32,
        )

        # ====================================================
        # CAMERA
        # ====================================================

        self.cap: Optional[
            cv2.VideoCapture
        ] = None

        # ====================================================
        # TIME
        # ====================================================

        self._prev_time = time.time()

        # ====================================================
        # ALERT
        # ====================================================

        self.alert_threshold_g_per_min = (
            EMISSION.default_alert_threshold_g_per_min
        )

    # ========================================================
    # LOAD MODEL
    # ========================================================

    @staticmethod
    def _load_model() -> YOLO:

        print(
            f"[CALER] Loading model: "
            f"{DETECTION.model_path}"
        )

        model = YOLO(
            DETECTION.model_path
        )

        # ----------------------------------------------------
        # แสดง class ที่อยู่ในโมเดล
        # ----------------------------------------------------

        print(
            f"[CALER] Model classes: "
            f"{model.names}"
        )

        return model

    # ========================================================
    # OPEN CAMERA
    # ========================================================

    def open_camera(self) -> bool:

        # ----------------------------------------------------
        # Windows DirectShow
        # ----------------------------------------------------

        if CAMERA.use_dshow_on_windows:

            self.cap = cv2.VideoCapture(
                self.camera_index,
                cv2.CAP_DSHOW,
            )

        else:

            self.cap = cv2.VideoCapture(
                self.camera_index
            )

        # ----------------------------------------------------
        # Fallback
        # ----------------------------------------------------

        if not self.cap.isOpened():

            print(
                "[CALER] DirectShow failed. "
                "Trying default backend..."
            )

            self.cap = cv2.VideoCapture(
                self.camera_index
            )

        # ----------------------------------------------------
        # Failed
        # ----------------------------------------------------

        if not self.cap.isOpened():

            print(
                "[CALER] ERROR: "
                "Cannot open camera."
            )

            self.cap = None

            return False

        # ----------------------------------------------------
        # Camera settings
        # ----------------------------------------------------

        self.cap.set(
            cv2.CAP_PROP_FPS,
            CAMERA.target_fps,
        )

        self.cap.set(
            cv2.CAP_PROP_FOURCC,
            cv2.VideoWriter_fourcc(
                *CAMERA.fourcc
            ),
        )

        self._prev_time = time.time()

        print(
            f"[CALER] Camera {self.camera_index} opened."
        )

        return True

    # ========================================================
    # RELEASE CAMERA
    # ========================================================

    def release_camera(self):

        if self.cap is not None:

            self.cap.release()

            self.cap = None

            print(
                "[CALER] Camera released."
            )

    # ========================================================
    # CALIBRATE
    # ========================================================

    def calibrate_perspective(
        self,
        src_pixels: list,
        dst_meters: list,
    ):

        return self.calibrator.calibrate(
            src_pixels,
            dst_meters,
        )

    # ========================================================
    # SET ALERT
    # ========================================================

    def set_alert_threshold(
        self,
        value: float,
    ):

        self.alert_threshold_g_per_min = max(
            0.0,
            float(value),
        )

    # ========================================================
    # HEATMAP UPDATE
    # ========================================================

    def _update_heatmap(
        self,
        x_px: float,
        y_px: float,
        frame_w: int,
        frame_h: int,
        co2_g: float,
    ):

        if frame_w <= 0 or frame_h <= 0:

            return

        grid_h, grid_w = UI.heatmap_grid

        gx = int(
            x_px
            / frame_w
            * grid_w
        )

        gy = int(
            y_px
            / frame_h
            * grid_h
        )

        gx = max(
            0,
            min(
                gx,
                grid_w - 1,
            ),
        )

        gy = max(
            0,
            min(
                gy,
                grid_h - 1,
            ),
        )

        # เพิ่มค่าตาม CO2
        self.heatmap[
            gy,
            gx
        ] += max(
            0.0,
            co2_g,
        )

    # ========================================================
    # HEATMAP DECAY
    # ========================================================

    def _decay_heatmap(self):

        decay = float(
            UI.heatmap_decay
        )

        decay = max(
            0.0,
            min(
                decay,
                1.0,
            ),
        )

        self.heatmap *= decay

    # ========================================================
    # GET HEATMAP
    # ========================================================

    def get_heatmap(self) -> list:

        maximum = float(
            np.max(
                self.heatmap
            )
        )

        if maximum <= 0:

            normalized = np.zeros_like(
                self.heatmap,
                dtype=np.float32,
            )

        else:

            normalized = (
                self.heatmap
                / maximum
            )

            normalized = np.clip(
                normalized,
                0.0,
                1.0,
            )

        return normalized.tolist()

    # ========================================================
    # ROLLING CO2
    # ========================================================

    def _rolling_co2_rate(
        self,
        now: float,
    ) -> float:

        cutoff = (
            now
            - EMISSION.rolling_window_seconds
        )

        recent = [

            grams

            for timestamp, grams
            in self.co2_history

            if timestamp >= cutoff
        ]

        if not recent:

            return 0.0

        return (
            sum(recent)
            / EMISSION.rolling_window_seconds
        ) * 60.0

    # ========================================================
    # PROCESS FRAME
    # ========================================================

    def process_next_frame(
        self,
    ) -> Optional[FrameResult]:

        if self.cap is None:

            raise RuntimeError(
                "Camera not opened. "
                "Call open_camera() first."
            )

        # ====================================================
        # READ FRAME
        # ====================================================

        ok, frame = self.cap.read()

        if not ok:

            return None

        # ====================================================
        # TIME
        # ====================================================

        now = time.time()

        dt = (
            now
            - self._prev_time
        )

        self._prev_time = now

        dt = max(
            0.001,
            min(
                dt,
                2.0,
            ),
        )

        # ====================================================
        # FRAME SIZE
        # ====================================================

        h, w = frame.shape[:2]

        # ====================================================
        # HEATMAP DECAY
        # ====================================================

        self._decay_heatmap()

        # ====================================================
        # YOLO TRACKING
        # ====================================================

        results = self.model.track(

            source=frame,

            persist=True,

            conf=self.confidence,

            tracker=DETECTION.tracker,

            # ------------------------------------------------
            # สำคัญมาก:
            #
            # ใช้ class ของโมเดลเราเอง
            #
            # 0 = ICE
            # 1 = HEV
            # 2 = EV
            # ------------------------------------------------

            classes=list(
                DETECTION.vehicle_classes.keys()
            ),

            verbose=False,
        )

        # ====================================================
        # CO2 THIS FRAME
        # ====================================================

        step_co2 = 0.0

        # ====================================================
        # CHECK RESULT
        # ====================================================

        if (
            results
            and results[0].boxes is not None
        ):

            boxes_obj = results[0].boxes

            # ------------------------------------------------
            # ถ้าไม่มี tracking ID
            # จะไม่คำนวณ speed/CO2
            # ------------------------------------------------

            if boxes_obj.id is not None:

                boxes = (
                    boxes_obj
                    .xyxy
                    .cpu()
                    .numpy()
                )

                ids = (
                    boxes_obj
                    .id
                    .cpu()
                    .numpy()
                    .astype(int)
                )

                classes = (
                    boxes_obj
                    .cls
                    .cpu()
                    .numpy()
                    .astype(int)
                )

                # =================================================
                # EACH VEHICLE
                # =================================================

                for (
                    box,
                    vehicle_id,
                    class_id
                ) in zip(
                    boxes,
                    ids,
                    classes,
                ):

                    # ------------------------------------------------
                    # CLASS ID
                    # ------------------------------------------------

                    class_id = int(
                        class_id
                    )

                    # ------------------------------------------------
                    # Get ICE / HEV / EV
                    # ------------------------------------------------

                    vehicle_type = (
                        DETECTION
                        .vehicle_classes
                        .get(
                            class_id
                        )
                    )

                    # ------------------------------------------------
                    # Unknown class
                    # ------------------------------------------------

                    if vehicle_type is None:

                        continue

                    # ------------------------------------------------
                    # Bounding box
                    # ------------------------------------------------

                    x1, y1, x2, y2 = box

                    # ------------------------------------------------
                    # Center point
                    # ------------------------------------------------

                    cx = float(
                        (x1 + x2)
                        / 2.0
                    )

                    cy = float(
                        (y1 + y2)
                        / 2.0
                    )

                    # =================================================
                    # SAVE TRACK POSITION
                    # =================================================

                    self.positions[
                        vehicle_id
                    ].append(
                        (
                            cx,
                            cy,
                            now,
                        )
                    )

                    # =================================================
                    # CALCULATE SPEED
                    # =================================================

                    speed_kmh = 0.0

                    history = (
                        self.positions[
                            vehicle_id
                        ]
                    )

                    if len(history) >= 2:

                        px, py, pt = (
                            history[-2]
                        )

                        d_t = (
                            now
                            - pt
                        )

                        if d_t > 0:

                            # ----------------------------------------
                            # Pixel distance -> meter distance
                            # ----------------------------------------

                            distance_m = (
                                self.calibrator
                                .distance_meters(
                                    (px, py),
                                    (cx, cy),
                                )
                            )

                            speed_kmh = (
                                distance_m
                                / d_t
                            ) * 3.6

                    # ------------------------------------------------
                    # Prevent impossible speed
                    # ------------------------------------------------

                    speed_kmh = max(
                        0.0,
                        min(
                            speed_kmh,
                            180.0,
                        ),
                    )

                    # =================================================
                    # CALCULATE CO2
                    # =================================================

                    co2_step = (
                        self.calc.update(

                            vehicle_id=int(
                                vehicle_id
                            ),

                            vehicle_type=(
                                vehicle_type
                            ),

                            speed_kmh=(
                                speed_kmh
                            ),

                            dt_seconds=dt,

                            now=now,
                        )
                    )

                    step_co2 += (
                        co2_step
                    )

                    # =================================================
                    # HEATMAP
                    # =================================================

                    self._update_heatmap(

                        cx,

                        cy,

                        w,

                        h,

                        co2_step,
                    )

                    # =================================================
                    # IDLING
                    # =================================================

                    is_idle = (
                        speed_kmh
                        < EMISSION
                        .idle_speed_threshold_kmh
                    )

                    # Orange = idle
                    # Green = moving

                    if is_idle:

                        box_color = (
                            0,
                            165,
                            255,
                        )

                    else:

                        box_color = (
                            0,
                            200,
                            0,
                        )

                    # =================================================
                    # DRAW BOUNDING BOX
                    # =================================================

                    cv2.rectangle(

                        frame,

                        (
                            int(x1),
                            int(y1),
                        ),

                        (
                            int(x2),
                            int(y2),
                        ),

                        box_color,

                        2,
                    )

                    # =================================================
                    # LABEL
                    # =================================================

                    label = (
                        f"ID{vehicle_id} "
                        f"{vehicle_type} "
                        f"{speed_kmh:.0f} km/h"
                    )

                    cv2.putText(

                        frame,

                        label,

                        (
                            int(x1),
                            max(
                                20,
                                int(y1) - 8,
                            ),
                        ),

                        cv2.FONT_HERSHEY_SIMPLEX,

                        0.5,

                        box_color,

                        2,
                    )

        # ====================================================
        # REMOVE STALE TRACKS
        # ====================================================

        stale_ids = (
            self.calc.prune_stale(
                now,
                UI.stale_track_seconds,
            )
        )

        for vehicle_id in stale_ids:

            self.positions.pop(
                vehicle_id,
                None,
            )

        # ====================================================
        # CO2 HISTORY
        # ====================================================

        self.co2_history.append(
            (
                now,
                step_co2,
            )
        )

        # ====================================================
        # CO2 RATE
        # ====================================================

        co2_rate = (
            self._rolling_co2_rate(
                now
            )
        )

        # ====================================================
        # ALERT
        # ====================================================

        is_alert = (
            co2_rate
            > self.alert_threshold_g_per_min
        )

        if is_alert:

            alert_message = (
                self._build_alert_message()
            )

        else:

            alert_message = ""

        # ====================================================
        # FPS
        # ====================================================

        fps = (
            1.0 / dt
            if dt > 0
            else 0.0
        )

        cv2.putText(

            frame,

            f"{fps:.0f} FPS",

            (
                10,
                25,
            ),

            cv2.FONT_HERSHEY_SIMPLEX,

            0.6,

            (
                255,
                255,
                255,
            ),

            2,
        )

        # ====================================================
        # RETURN
        # ====================================================

        return FrameResult(

            frame_rgb=cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB,
            ),

            fps=fps,

            co2_step_g=step_co2,

            co2_rate_g_per_min=(
                co2_rate
            ),

            co2_grand_total_g=(
                self.calc.grand_total_g()
            ),

            idling_count=(
                self.calc.idling_count()
            ),

            vehicle_counts=(
                self.calc
                .vehicle_count_by_type()
            ),

            co2_by_type=(
                self.calc
                .totals_by_type()
            ),

            is_alert=is_alert,

            alert_message=(
                alert_message
            ),
        )

    # ========================================================
    # ALERT MESSAGE
    # ========================================================

    def _build_alert_message(
        self,
    ) -> str:

        idling = (
            self.calc.idling_count()
        )

        if idling >= 8:

            return (
                "Heavy idling detected."
            )

        return (
            "CO2 rate above threshold."
        )

    # ========================================================
    # RESET
    # ========================================================

    def reset(self):

        self.positions.clear()

        self.co2_history.clear()

        self.heatmap.fill(
            0
        )

        self.calc.reset()

        self._prev_time = (
            time.time()
        )

