import asyncio
import base64
import time
from typing import List, Optional

import cv2
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from pipeline import TrafficPipeline
from config import CAMERA, DETECTION, EMISSION

app = FastAPI(title="CALER API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AppState:
    def __init__(self):
        self.pipeline: Optional[TrafficPipeline] = None
        self.running: bool = False


state = AppState()


class StartRequest(BaseModel):
    camera_index: int = CAMERA.default_index
    confidence: float = DETECTION.default_confidence


class CalibrateRequest(BaseModel):
    pixels: List[List[float]]
    meters: List[List[float]]


class ThresholdRequest(BaseModel):
    value: float


@app.post("/api/start")
def start(req: StartRequest):
    if state.pipeline is not None:
        state.pipeline.release_camera()

    state.pipeline = TrafficPipeline(camera_index=req.camera_index, confidence=req.confidence)
    ok = state.pipeline.open_camera()
    if not ok:
        state.pipeline = None
        return {"ok": False, "error": "Could not open camera. Check the index / permissions."}

    state.running = True
    return {"ok": True}


@app.post("/api/stop")
def stop():
    state.running = False
    if state.pipeline is not None:
        state.pipeline.release_camera()
        state.pipeline = None
    return {"ok": True}


@app.post("/api/calibrate")
def calibrate(req: CalibrateRequest):
    if state.pipeline is None:
        return {"ok": False, "error": "Pipeline not running. Call /api/start first."}
    state.pipeline.calibrate_perspective(req.pixels, req.meters)
    return {"ok": True}


@app.post("/api/threshold")
def set_threshold(req: ThresholdRequest):
    if state.pipeline is None:
        return {"ok": False, "error": "Pipeline not running."}
    state.pipeline.set_alert_threshold(req.value)
    return {"ok": True}


@app.get("/api/status")
def status():
    return {"running": state.running}


def _encode_frame_to_base64(frame_rgb) -> str:
    """FrameResult.frame_rgb is RGB (for numpy display) -> convert back to BGR for correct JPEG colors."""
    frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
    ok, buffer = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        return ""
    return base64.b64encode(buffer).decode("utf-8")


@app.websocket("/ws/stream")
async def stream(websocket: WebSocket):
    await websocket.accept()
    loop = asyncio.get_event_loop()

    try:
        while True:
            if not state.running or state.pipeline is None:
                await asyncio.sleep(0.1)
                continue
            result = await loop.run_in_executor(None, state.pipeline.process_next_frame)

            if result is None:
                await websocket.send_json({"type": "error", "message": "No frame from camera."})
                await asyncio.sleep(0.1)
                continue

            payload = {
                "type": "frame",
                "frame_b64": _encode_frame_to_base64(result.frame_rgb),
                "fps": round(result.fps, 1),
                "co2_step_g": round(result.co2_step_g, 3),
                "co2_rate_g_per_min": round(result.co2_rate_g_per_min, 1),
                "co2_grand_total_g": round(result.co2_grand_total_g, 1),
                "idling_count": result.idling_count,
                "vehicle_counts": result.vehicle_counts,
                "co2_by_type": {k: round(v, 1) for k, v in result.co2_by_type.items()},
                "is_alert": result.is_alert,
                "alert_message": result.alert_message,
                "heatmap": state.pipeline.heatmap.tolist(),
                "timestamp": time.time(),
            }
            await websocket.send_json(payload)
            await asyncio.sleep(0.001)

    except WebSocketDisconnect:
        pass
