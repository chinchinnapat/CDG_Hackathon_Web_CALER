const API_BASE = "http://localhost:8000";
const WS_URL = "ws://localhost:8000/ws/stream";

let ws = null;
let trendChart = null;
let trendData = []; // {t, g}
const MAX_TREND_POINTS = 120;

const el = {
    cameraIndex: document.getElementById("cameraIndex"),
    confidence: document.getElementById("confidence"),
    confVal: document.getElementById("confVal"),
    threshold: document.getElementById("threshold"),
    threshVal: document.getElementById("threshVal"),
    startBtn: document.getElementById("startBtn"),
    stopBtn: document.getElementById("stopBtn"),
    pickPointsBtn: document.getElementById("pickPointsBtn"),
    pickStatus: document.getElementById("pickStatus"),
    calibPreset: document.getElementById("calibPreset"),
    customSizeRow: document.getElementById("customSizeRow"),
    customWidth: document.getElementById("customWidth"),
    customLength: document.getElementById("customLength"),
    applyCalibBtn: document.getElementById("applyCalibBtn"),
    sidebarMsg: document.getElementById("sidebarMsg"),

    calibCanvas: document.getElementById("calibCanvas"),

    statusPill: document.getElementById("statusPill"),
    statusText: document.getElementById("statusText"),
    alertBanner: document.getElementById("alertBanner"),

    videoFrame: document.getElementById("videoFrame"),
    videoPlaceholder: document.getElementById("videoPlaceholder"),

    co2Rate: document.getElementById("co2Rate"),
    idlingCount: document.getElementById("idlingCount"),
    co2Total: document.getElementById("co2Total"),
    vehicleChips: document.getElementById("vehicleChips"),
    co2ByTypeBody: document.getElementById("co2ByTypeBody"),
    heatmapGrid: document.getElementById("heatmapGrid"),
};

el.confidence.addEventListener("input", () => (el.confVal.textContent = el.confidence.value));
el.threshold.addEventListener("input", () => {
    el.threshVal.textContent = el.threshold.value;
    // Push threshold updates live if a session is running
    if (ws && ws.readyState === WebSocket.OPEN) {
        fetch(`${API_BASE}/api/threshold`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ value: parseFloat(el.threshold.value) }),
        });
    }
});


document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
});

el.startBtn.addEventListener("click", async () => {
    setSidebarMsg("Starting…", "success");
    try {
        const res = await fetch(`${API_BASE}/api/start`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                camera_index: parseInt(el.cameraIndex.value, 10),
                confidence: parseFloat(el.confidence.value),
            }),
        });
        const data = await res.json();
        if (!data.ok) {
            setSidebarMsg(data.error || "Failed to start.", "error");
            return;
        }
        setSidebarMsg("Started.", "success");
        el.videoPlaceholder.style.display = "none";
        connectWebSocket();
    } catch (e) {
        setSidebarMsg("Could not reach backend at " + API_BASE, "error");
    }
});

el.stopBtn.addEventListener("click", async () => {
    await fetch(`${API_BASE}/api/stop`, { method: "POST" });
    if (ws) ws.close();
    el.videoPlaceholder.style.display = "block";
    setStatus(false, "DISCONNECTED");
    setSidebarMsg("Stopped.", "success");
});


let pickedPoints = [];
let pickingActive = false;
const ctx2d = el.calibCanvas.getContext("2d");

function resizeCanvasToImage() {
    el.calibCanvas.width = el.videoFrame.clientWidth;
    el.calibCanvas.height = el.videoFrame.clientHeight;
    redrawMarkers();
}
window.addEventListener("resize", resizeCanvasToImage);
el.videoFrame.addEventListener("load", resizeCanvasToImage);

el.pickPointsBtn.addEventListener("click", () => {
    pickingActive = !pickingActive;
    pickedPoints = [];
    el.calibCanvas.classList.toggle("active", pickingActive);
    el.pickPointsBtn.classList.toggle("picking", pickingActive);
    el.pickPointsBtn.textContent = pickingActive
        ? " Cancel (0/4 points)"
        : " Click points on video";
    el.applyCalibBtn.disabled = true;
    redrawMarkers();
});

el.calibCanvas.addEventListener("click", (e) => {
    if (!pickingActive) return;

    const rect = el.calibCanvas.getBoundingClientRect();
    const displayX = e.clientX - rect.left;
    const displayY = e.clientY - rect.top;

    const scaleX = el.videoFrame.naturalWidth / el.videoFrame.clientWidth;
    const scaleY = el.videoFrame.naturalHeight / el.videoFrame.clientHeight;
    const frameX = displayX * scaleX;
    const frameY = displayY * scaleY;

    pickedPoints.push([frameX, frameY]);
    redrawMarkers();

    if (pickedPoints.length < 4) {
        el.pickPointsBtn.textContent = ` Cancel (${pickedPoints.length}/4 points)`;
    } else {
        pickingActive = false;
        el.calibCanvas.classList.remove("active");
        el.pickPointsBtn.classList.remove("picking");
        el.pickPointsBtn.textContent = " Re-pick points";
        el.applyCalibBtn.disabled = false;
        el.pickStatus.textContent = "4 points set — choose a size preset, then Apply.";
    }
});

function redrawMarkers() {
    ctx2d.clearRect(0, 0, el.calibCanvas.width, el.calibCanvas.height);
    if (pickedPoints.length === 0) return;

    const scaleX = el.videoFrame.clientWidth / (el.videoFrame.naturalWidth || el.videoFrame.clientWidth);
    const scaleY = el.videoFrame.clientHeight / (el.videoFrame.naturalHeight || el.videoFrame.clientHeight);

    ctx2d.strokeStyle = "#22C55E";
    ctx2d.fillStyle = "#22C55E";
    ctx2d.lineWidth = 2;

    const displayPts = pickedPoints.map(([x, y]) => [x * scaleX, y * scaleY]);

    displayPts.forEach(([x, y], i) => {
        ctx2d.beginPath();
        ctx2d.arc(x, y, 6, 0, Math.PI * 2);
        ctx2d.fill();
        ctx2d.font = "bold 13px Inter";
        ctx2d.fillText(String(i + 1), x + 10, y - 10);
    });

    if (displayPts.length > 1) {
        ctx2d.beginPath();
        ctx2d.moveTo(displayPts[0][0], displayPts[0][1]);
        for (let i = 1; i < displayPts.length; i++) ctx2d.lineTo(displayPts[i][0], displayPts[i][1]);
        if (displayPts.length === 4) ctx2d.closePath();
        ctx2d.stroke();
    }
}

el.calibPreset.addEventListener("change", () => {
    el.customSizeRow.style.display = el.calibPreset.value === "custom" ? "block" : "none";
});

el.applyCalibBtn.addEventListener("click", async () => {
    if (pickedPoints.length !== 4) return;

    let width, length;
    if (el.calibPreset.value === "custom") {
        width = parseFloat(el.customWidth.value);
        length = parseFloat(el.customLength.value);
    } else {
        [width, length] = el.calibPreset.value.split(",").map(Number);
    }

    const meters = [[0, 0], [width, 0], [width, length], [0, length]];

    try {
        const res = await fetch(`${API_BASE}/api/calibrate`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ pixels: pickedPoints, meters }),
        });
        const data = await res.json();
        setSidebarMsg(data.ok ? "Calibration applied." : data.error, data.ok ? "success" : "error");
    } catch (e) {
        setSidebarMsg("Could not reach backend.", "error");
    }
});

function setSidebarMsg(text, kind) {
    el.sidebarMsg.textContent = text;
    el.sidebarMsg.className = `sidebar-msg ${kind}`;
}

function connectWebSocket() {
    ws = new WebSocket(WS_URL);

    ws.onopen = () => setStatus(false, "CONNECTED");
    ws.onclose = () => setStatus(false, "DISCONNECTED");
    ws.onerror = () => setSidebarMsg("WebSocket error — is the backend running?", "error");

    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.type === "error") {
            setSidebarMsg(data.message, "error");
            return;
        }
        renderFrame(data);
    };
}

function renderFrame(data) {
    // Video
    el.videoFrame.src = `data:image/jpeg;base64,${data.frame_b64}`;
    el.videoFrame.style.display = "block";
    el.videoPlaceholder.style.display = "none";
    if (el.calibCanvas.width !== el.videoFrame.clientWidth) resizeCanvasToImage();

    // Status + alert
    setStatus(data.is_alert, data.is_alert ? "ALERT — HIGH CARBON ZONE" : "SYSTEM NORMAL");
    if (data.is_alert) {
        el.alertBanner.className = "alert-banner alert-banner-danger";
        el.alertBanner.textContent = `${data.co2_rate_g_per_min.toFixed(0)} g CO2/min — ${data.alert_message}`;
    } else {
        el.alertBanner.className = "alert-banner alert-banner-ok";
        el.alertBanner.textContent = `Emissions normal — ${data.co2_rate_g_per_min.toFixed(0)} g CO2/min`;
    }

    // Metrics
    el.co2Rate.textContent = `${data.co2_rate_g_per_min.toFixed(0)} g/min`;
    el.idlingCount.textContent = data.idling_count;
    el.co2Total.textContent = `${data.co2_grand_total_g.toFixed(0)} g`;

    // Vehicle chips
    el.vehicleChips.innerHTML = Object.entries(data.vehicle_counts)
        .map(([type, count]) => `
            <div class="chip">
                <span class="chip-count">${VEHICLE_ICONS[type] || "🚙"} ${count}</span>
                <span class="chip-label">${type}</span>
            </div>
        `).join("");

    el.co2ByTypeBody.innerHTML = Object.entries(data.co2_by_type)
        .map(([type, g]) => `<tr><td>${type}</td><td>${g.toFixed(1)}</td></tr>`).join("");

    trendData.push({ t: data.timestamp, g: data.co2_step_g });
    if (trendData.length > MAX_TREND_POINTS) trendData.shift();
    updateTrendChart();

    // Heatmap
    renderHeatmap(data.heatmap);
}

function setStatus(isAlert, text) {
    el.statusText.textContent = text;
    el.statusPill.className = `status-pill ${isAlert ? "status-alert" : "status-ok"}`;
}

function initTrendChart() {
    const ctx = document.getElementById("trendChart").getContext("2d");
    trendChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: [],
            datasets: [{
                label: "CO2 (g) per step",
                data: [],
                borderColor: "#22C55E",
                backgroundColor: "rgba(34,197,94,0.1)",
                tension: 0.3,
                pointRadius: 0,
                fill: true,
            }],
        },
        options: {
            responsive: true,
            animation: false,
            scales: {
                x: { display: false },
                y: { ticks: { color: "#9CA3AF" }, grid: { color: "#262B36" } },
            },
            plugins: { legend: { display: false } },
        },
    });
}

function updateTrendChart() {
    if (!trendChart) return;
    trendChart.data.labels = trendData.map((d) => "");
    trendChart.data.datasets[0].data = trendData.map((d) => d.g);
    trendChart.update();
}
let heatmapCells = null;

function initHeatmapGrid(rows, cols) {
    el.heatmapGrid.innerHTML = "";
    heatmapCells = [];
    for (let i = 0; i < rows * cols; i++) {
        const cell = document.createElement("div");
        cell.className = "heatmap-cell";
        el.heatmapGrid.appendChild(cell);
        heatmapCells.push(cell);
    }
}

function renderHeatmap(grid) {
    if (!grid || grid.length === 0) return;
    const rows = grid.length;
    const cols = grid[0].length;
    if (!heatmapCells || heatmapCells.length !== rows * cols) {
        initHeatmapGrid(rows, cols);
    }
    const flat = grid.flat();
    const max = Math.max(1, ...flat);
    flat.forEach((value, i) => {
        const intensity = Math.min(1, value / max);
        heatmapCells[i].style.background = `rgba(239, 68, 68, ${0.05 + intensity * 0.9})`;
    });
}

initTrendChart();
initHeatmapGrid(20, 20);
