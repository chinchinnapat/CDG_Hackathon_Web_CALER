# CALER: Carbon Assessment & Live Emission Response

CALER watches road traffic through a camera, detects and tracks vehicles, and estimates their CO2 emissions in real time. Built for the CDG Hackathon.

> **Prototype:** This is a hackathon prototype for demonstration and learning. It is not ready for production use. Parts are unfinished, and its CO2 figures are rough estimates that have not been validated.

## Features

- Detects cars, motorcycles, buses and trucks with YOLOv8 and tracks them with ByteTrack
- Estimates speed and CO2 for moving and idling vehicles
- Raises an alert when the CO2 rate passes a set threshold
- Calibrates distance from four points on the road (perspective transform)
- Streams video and metrics to the browser over WebSocket
- Admin dashboard (controls, video, trend chart, heatmap) and read-only viewer page (heatmap and totals)

> The admin dashboard does not currently run. See [Known issues](#known-issues).

## Tech stack

| Part | Tools |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn |
| Vision | Ultralytics YOLOv8, OpenCV, NumPy |
| Frontend | HTML, CSS, JavaScript, Chart.js |

## Project structure

```
backend/
  main.py             API and WebSocket server
  pipeline.py         Camera, detection, tracking, alerts
  emission_model.py   CO2 calculation
  calibration.py      Pixel-to-metre conversion
  config.py           Settings and emission factors
  requirements.txt
frontend/
  index.html, admin.js    Admin dashboard
  user.html, user.js      Viewer page
  style.css
```

## Getting started

You need Python 3, a webcam and a modern browser.

### 1. Start the backend

```bash
git clone https://github.com/chinchinnapat/CDG_Hackathon_Web_CALER.git
cd CDG_Hackathon_Web_CALER/backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --port 8000
```

The YOLO model file `yolov8n.pt` is downloaded on first use if it is missing.

### 2. Serve the frontend

In a second terminal, from the project root:

```bash
cd frontend
python -m http.server 5500
```

### 3. Start the camera and open the viewer

```bash
curl -X POST http://localhost:8000/api/start \
  -H "Content-Type: application/json" \
  -d '{"camera_index": 0, "confidence": 0.35}'
```

On Windows PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/start -ContentType "application/json" -Body '{"camera_index": 0, "confidence": 0.35}'
```

Then open <http://localhost:5500/user.html>.

## API

| Method | Path | Body | Purpose |
| --- | --- | --- | --- |
| POST | `/api/start` | `{"camera_index": 0, "confidence": 0.35}` | Open the camera |
| POST | `/api/stop` | none | Release the camera |
| POST | `/api/calibrate` | `{"pixels": [[x,y] x4], "meters": [[x,y] x4]}` | Set the perspective |
| POST | `/api/threshold` | `{"value": 1500}` | Set the alert level (g CO2/min) |
| GET | `/api/status` | none | Check whether it is running |
| WS | `/ws/stream` | none | Live frames and metrics |

## How CO2 is estimated

A vehicle slower than 3 km/h counts as idling.

| Vehicle | Moving (g/km) | Idling (g/min) |
| --- | --- | --- |
| Motorcycle | 90 | 5 |
| Car | 180 | 15 |
| Bus | 900 | 60 |
| Truck | 700 | 45 |

These factors are fixed values set in `backend/config.py`. They give estimates, not measurements. Without calibration, speed assumes 20 pixels per metre.

## Known issues

- `index.html` loads `app.js`, but the script is named `admin.js`.
- `admin.js` uses page elements that `index.html` lacks (`calibCanvas`, `pickStatus`, `customSizeRow`, `customWidth`, `customLength`) and an undefined `VEHICLE_ICONS`. Renaming the script alone will not fix the dashboard.
- "Cumulative CO2" is not a full total: a vehicle's CO2 is removed 30 seconds after it was last seen.
- Each open WebSocket page reads frames from the same camera, so several viewers split the frames and can skew the numbers.
- The API has no authentication and allows all origins. Use it only on a trusted local machine.

## License

The code in this repository is released under the [MIT License](LICENSE).

It depends on [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics), which is licensed separately under AGPL-3.0 or an Ultralytics Enterprise License. The MIT License does not cover Ultralytics or its models, and their terms still apply when you use or distribute this project.