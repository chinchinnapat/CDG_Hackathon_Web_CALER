from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass(frozen=True)
class CameraConfig:
    default_index: int = 0
    target_fps: int = 30
    use_dshow_on_windows: bool = True
    fourcc: str = "MJPG"


@dataclass(frozen=True)
class DetectionConfig:
    model_path: str = "yolov8n.pt"
    default_confidence: float = 0.35
    tracker: str = "bytetrack.yaml"
    vehicle_classes: Dict[int, str] = field(default_factory=lambda: {
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck",
    })


@dataclass(frozen=True)
class EmissionConfig:
    idle_speed_threshold_kmh: float = 3.0
    rolling_window_seconds: int = 60
    default_alert_threshold_g_per_min: float = 1500.0
    factors: Dict[str, Dict[str, float]] = field(default_factory=lambda: {
        "motorcycle": {"moving_g_per_km": 90.0,  "idle_g_per_min": 5.0},
        "car":        {"moving_g_per_km": 180.0, "idle_g_per_min": 15.0},
        "bus":        {"moving_g_per_km": 900.0, "idle_g_per_min": 60.0},
        "truck":      {"moving_g_per_km": 700.0, "idle_g_per_min": 45.0},
    })


@dataclass(frozen=True)
class UIConfig:
    page_title: str = "CALER — Carbon Command Center"
    page_icon: str = "🌱"
    layout: str = "wide"
    heatmap_grid: Tuple[int, int] = (20, 20)
    track_history_len: int = 30
    alert_log_path: str = "alerts_log.csv"
    stale_track_seconds: float = 30.0

    color_bg: str = "#0E1117"
    color_panel: str = "#161A23"
    color_border: str = "#262B36"
    color_accent: str = "#22C55E"      
    color_danger: str = "#EF4444"      
    color_warning: str = "#F59E0B"     
    color_text_primary: str = "#F5F5F5"
    color_text_muted: str = "#9CA3AF"
    font_family: str = "'Inter', 'Segoe UI', sans-serif"


CAMERA = CameraConfig()
DETECTION = DetectionConfig()
EMISSION = EmissionConfig()
UI = UIConfig()
