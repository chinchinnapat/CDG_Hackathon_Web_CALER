import asyncio
import base64
import time
from typing import List, Optional

import cv2

from fastapi import (
    FastAPI,
    WebSocket,
    WebSocketDisconnect,
)

from fastapi.middleware.cors import CORSMiddleware

from pydantic import BaseModel, Field

from pipeline import TrafficPipeline

from config import (
    CAMERA,
    DETECTION,
)


# ============================================================
# FASTAPI
# ============================================================

app = FastAPI(
    title="CALER API",
    version="1.0.0",
)


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,

    allow_origins=["*"],

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],
)


# ============================================================
# GLOBAL APPLICATION STATE
# ============================================================

class AppState:

    def __init__(self):

        self.pipeline: Optional[
            TrafficPipeline
        ] = None

        self.running: bool = False


state = AppState()


# ============================================================
# REQUEST MODELS
# ============================================================

class StartRequest(BaseModel):

    camera_index: int = Field(
        default=CAMERA.default_index,
        ge=0,
    )

    confidence: float = Field(
        default=DETECTION.default_confidence,
        ge=0.05,
        le=1.0,
    )


class CalibrateRequest(BaseModel):

    pixels: List[List[float]]

    meters: List[List[float]]


class ThresholdRequest(BaseModel):

    value: float = Field(
        ge=0.0
    )


# ============================================================
# START
# ============================================================

@app.post("/api/start")
def start(req: StartRequest):

    # Stop previous pipeline.
    if state.pipeline is not None:

        state.pipeline.release_camera()

        state.pipeline = None

    try:

        pipeline = TrafficPipeline(
            camera_index=req.camera_index,
            confidence=req.confidence,
        )

    except Exception as exc:

        state.running = False

        return {
            "ok": False,
            "error": (
                "Could not load YOLO model: "
                f"{str(exc)}"
            ),
        }

    # Open camera.
    ok = pipeline.open_camera()

    if not ok:

        state.running = False

        return {
            "ok": False,
            "error": (
                "Could not open camera. "
                "Check the camera index / "
                "camera permissions."
            ),
        }

    state.pipeline = pipeline

    state.running = True

    return {
        "ok": True,
        "camera_index": req.camera_index,
        "confidence": req.confidence,
    }


# ============================================================
# STOP
# ============================================================

@app.post("/api/stop")
def stop():

    state.running = False

    if state.pipeline is not None:

        state.pipeline.release_camera()

        state.pipeline = None

    return {
        "ok": True
    }


# ============================================================
# CALIBRATE
# ============================================================

@app.post("/api/calibrate")
def calibrate(
    req: CalibrateRequest,
):

    if state.pipeline is None:

        return {
            "ok": False,
            "error": (
                "Pipeline not running. "
                "Call /api/start first."
            ),
        }

    if len(req.pixels) < 4:

        return {
            "ok": False,
            "error": (
                "At least 4 pixel points "
                "are required."
            ),
        }

    if len(req.pixels) != len(req.meters):

        return {
            "ok": False,
            "error": (
                "pixels and meters must contain "
                "the same number of points."
            ),
        }

    try:

        state.pipeline.calibrate_perspective(
            req.pixels,
            req.meters,
        )

    except Exception as exc:

        return {
            "ok": False,
            "error": str(exc),
        }

    return {
        "ok": True
    }


# ============================================================
# THRESHOLD
# ============================================================

@app.post("/api/threshold")
def set_threshold(
    req: ThresholdRequest,
):

    if state.pipeline is None:

        return {
            "ok": False,
            "error": "Pipeline not running.",
        }

    state.pipeline.set_alert_threshold(
        req.value
    )

    return {
        "ok": True,
        "threshold_g_per_min": req.value,
    }


# ============================================================
# STATUS
# ============================================================

@app.get("/api/status")
def status():

    pipeline_exists = (
        state.pipeline is not None
    )

    return {
        "running": state.running,
        "pipeline": pipeline_exists,
    }


# ============================================================
# FRAME ENCODING
# ============================================================

def _encode_frame_to_base64(
    frame_rgb,
) -> str:

    """
    FrameResult.frame_rgb is RGB.

    OpenCV JPEG encoding expects BGR,
    so convert RGB -> BGR first.
    """

    frame_bgr = cv2.cvtColor(
        frame_rgb,
        cv2.COLOR_RGB2BGR,
    )

    ok, buffer = cv2.imencode(
        ".jpg",
        frame_bgr,
        [
            cv2.IMWRITE_JPEG_QUALITY,
            80,
        ],
    )

    if not ok:

        return ""

    return base64.b64encode(
        buffer
    ).decode("utf-8")


# ============================================================
# WEBSOCKET STREAM
# ============================================================

@app.websocket("/ws/stream")
async def stream(
    websocket: WebSocket,
):

    await websocket.accept()

    loop = asyncio.get_running_loop()

    try:

        while True:

            # ------------------------------------------------
            # PIPELINE NOT RUNNING
            # ------------------------------------------------

            if (
                not state.running
                or state.pipeline is None
            ):

                await websocket.send_json({
                    "type": "status",
                    "running": False,
                })

                await asyncio.sleep(
                    0.25
                )

                continue

            # ------------------------------------------------
            # PROCESS FRAME
            # ------------------------------------------------

            pipeline = state.pipeline

            result = await loop.run_in_executor(
                None,
                pipeline.process_next_frame,
            )

            # ------------------------------------------------
            # CAMERA ERROR
            # ------------------------------------------------

            if result is None:

                await websocket.send_json({
                    "type": "error",
                    "message": (
                        "No frame from camera."
                    ),
                })

                await asyncio.sleep(
                    0.1
                )

                continue

            # ------------------------------------------------
            # HEATMAP
            # ------------------------------------------------

            heatmap = (
                pipeline.get_heatmap()
            )

            # ------------------------------------------------
            # PAYLOAD
            # ------------------------------------------------

            payload = {

                "type": "frame",

                "frame_b64": (
                    _encode_frame_to_base64(
                        result.frame_rgb
                    )
                ),

                "fps": round(
                    result.fps,
                    1,
                ),

                "co2_step_g": round(
                    result.co2_step_g,
                    3,
                ),

                "co2_rate_g_per_min": round(
                    result.co2_rate_g_per_min,
                    1,
                ),

                "co2_grand_total_g": round(
                    result.co2_grand_total_g,
                    1,
                ),

                "idling_count": (
                    result.idling_count
                ),

                "vehicle_counts": (
                    result.vehicle_counts
                ),

                "co2_by_type": {
                    key: round(
                        value,
                        1,
                    )
                    for key, value
                    in result.co2_by_type.items()
                },

                "is_alert": (
                    result.is_alert
                ),

                "alert_message": (
                    result.alert_message
                ),

                # 20 x 20 normalized heatmap.
                "heatmap": heatmap,

                "timestamp": time.time(),
            }

            await websocket.send_json(
                payload
            )

            # Small yield to event loop.
            await asyncio.sleep(
                0.001
            )

    except WebSocketDisconnect:

        pass

    except Exception:

        # Client may disconnect while
        # the server is sending data.
        try:

            await websocket.close()

        except Exception:

            pass