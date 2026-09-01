// user.js — read-only viewer: connects to the same backend stream as the
// admin dashboard, but shows no controls (no start/stop/calibration/camera).
// Admin must press "Start" on the admin page first for data to appear here.

const API_BASE = "http://localhost:8000";
const WS_URL = "ws://localhost:8000/ws/stream";

const el = {
    statusPill: document.getElementById("statusPill"),
    statusText: document.getElementById("statusText"),
    co2Rate: document.getElementById("co2Rate"),
    idlingCount: document.getElementById("idlingCount"),
    co2Total: document.getElementById("co2Total"),
    placeholder: document.getElementById("userPlaceholder"),
};

// ---- Heatmap rendering (same Google-Maps-style gradient as the admin page) ----
const heatmapCanvas = document.getElementById("heatmapCanvas");
const heatmapCtx = heatmapCanvas.getContext("2d");
let heatmapOffscreen = null;
let heatmapOffCtx = null;

const HEATMAP_GRADIENT = (() => {
    const c = document.createElement("canvas");
    c.width = 256;
    c.height = 1;
    const ctx = c.getContext("2d");
    const grad = ctx.createLinearGradient(0, 0, 256, 0);
    grad.addColorStop(0.0, "rgba(59,130,246,0)");
    grad.addColorStop(0.2, "rgba(59,130,246,1)");
    grad.addColorStop(0.45, "rgba(34,197,94,1)");
    grad.addColorStop(0.7, "rgba(234,179,8,1)");
    grad.addColorStop(1.0, "rgba(239,68,68,1)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 256, 1);
    return ctx.getImageData(0, 0, 256, 1).data;
})();

function resizeHeatmapCanvas() {
    const wrap = heatmapCanvas.parentElement;
    const w = wrap.clientWidth;
    const h = wrap.clientHeight;
    heatmapCanvas.width = w;
    heatmapCanvas.height = h;
    heatmapOffscreen = document.createElement("canvas");
    heatmapOffscreen.width = w;
    heatmapOffscreen.height = h;
    heatmapOffCtx = heatmapOffscreen.getContext("2d");
}
window.addEventListener("resize", resizeHeatmapCanvas);

function renderHeatmap(grid) {
    if (!grid || grid.length === 0) return;
    if (!heatmapOffCtx || heatmapCanvas.width !== heatmapCanvas.parentElement.clientWidth) {
        resizeHeatmapCanvas();
    }

    const rows = grid.length;
    const cols = grid[0].length;
    const w = heatmapCanvas.width;
    const h = heatmapCanvas.height;
    const flat = grid.flat();
    const max = Math.max(1, ...flat);

    heatmapOffCtx.clearRect(0, 0, w, h);
    const cellW = w / cols;
    const cellH = h / rows;
    const radius = Math.max(cellW, cellH) * 1.8;

    for (let gy = 0; gy < rows; gy++) {
        for (let gx = 0; gx < cols; gx++) {
            const value = grid[gy][gx];
            if (!value) continue;
            const intensity = Math.min(1, value / max);
            const cx = (gx + 0.5) * cellW;
            const cy = (gy + 0.5) * cellH;

            const blob = heatmapOffCtx.createRadialGradient(cx, cy, 0, cx, cy, radius);
            blob.addColorStop(0, `rgba(0,0,0,${intensity})`);
            blob.addColorStop(1, "rgba(0,0,0,0)");
            heatmapOffCtx.fillStyle = blob;
            heatmapOffCtx.fillRect(cx - radius, cy - radius, radius * 2, radius * 2);
        }
    }

    const imgData = heatmapOffCtx.getImageData(0, 0, w, h);
    const pixels = imgData.data;
    for (let i = 0; i < pixels.length; i += 4) {
        const alpha = pixels[i + 3];
        if (alpha === 0) continue;
        const rampIdx = alpha * 4;
        pixels[i] = HEATMAP_GRADIENT[rampIdx];
        pixels[i + 1] = HEATMAP_GRADIENT[rampIdx + 1];
        pixels[i + 2] = HEATMAP_GRADIENT[rampIdx + 2];
        pixels[i + 3] = Math.min(255, alpha * 1.6);
    }

    heatmapCtx.clearRect(0, 0, w, h);
    heatmapCtx.putImageData(imgData, 0, 0);
}

resizeHeatmapCanvas();

// ---- WebSocket: read-only, never sends start/stop/calibrate commands ----
let ws = null;

function setStatus(connected) {
    el.statusText.textContent = connected ? "LIVE" : "DISCONNECTED";
    el.statusPill.className = "status-pill " + (connected ? "status-ok" : "status-alert");
}

function connect() {
    ws = new WebSocket(WS_URL);

    ws.onopen = () => setStatus(true);
    ws.onclose = () => {
        setStatus(false);
        setTimeout(connect, 1500); // auto-retry, since admin controls start/stop independently
    };
    ws.onerror = () => ws.close();

    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === "error") return;

        el.placeholder.style.display = "none";
        el.co2Rate.textContent = `${data.co2_rate_g_per_min} g/min`;
        el.idlingCount.textContent = data.idling_count;
        el.co2Total.textContent = `${data.co2_grand_total_g} g`;

        if (data.heatmap) renderHeatmap(data.heatmap);
    };
}

connect();