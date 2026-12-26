const API_BASE = "http://localhost:8000";
const WS_URL = "ws://localhost:8000/ws/stream";

let ws = null;
let trendChart = null;
let trendData = [];

const MAX_TREND_POINTS = 120;


// ============================================================
// ELEMENTS
// ============================================================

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

    co2ByTypeBody:
        document.getElementById("co2ByTypeBody"),

    heatmapGrid:
        document.getElementById("heatmapGrid")
};


// ============================================================
// VEHICLE ICONS
// ============================================================

const VEHICLE_ICONS = {

    car: "🚗",
    motorcycle: "🏍️",
    truck: "🚚",
    bus: "🚌",
    van: "🚐",

    sedan: "🚗",
    suv: "🚙",

    unknown: "🚘"

};


// ============================================================
// SLIDERS
// ============================================================

el.confidence.addEventListener(
    "input",
    () => {

        el.confVal.textContent =
            el.confidence.value;

    }
);


el.threshold.addEventListener(
    "input",
    () => {

        el.threshVal.textContent =
            el.threshold.value;


        if (
            ws &&
            ws.readyState === WebSocket.OPEN
        ) {

            fetch(
                `${API_BASE}/api/threshold`,
                {
                    method: "POST",

                    headers: {
                        "Content-Type":
                            "application/json"
                    },

                    body: JSON.stringify({
                        value:
                            parseFloat(
                                el.threshold.value
                            )
                    })
                }
            ).catch(() => {});

        }

    }
);


// ============================================================
// TABS
// ============================================================

document
    .querySelectorAll(".tab-btn")
    .forEach((btn) => {

        btn.addEventListener(
            "click",
            () => {

                document
                    .querySelectorAll(".tab-btn")
                    .forEach(
                        b =>
                            b.classList
                                .remove("active")
                    );


                document
                    .querySelectorAll(".tab-content")
                    .forEach(
                        c =>
                            c.classList
                                .remove("active")
                    );


                btn.classList.add("active");


                document
                    .getElementById(
                        `tab-${btn.dataset.tab}`
                    )
                    .classList.add("active");

            }
        );

    });


// ============================================================
// START
// ============================================================

el.startBtn.addEventListener(
    "click",
    async () => {

        setSidebarMsg(
            "Starting…",
            "success"
        );


        try {

            const res =
                await fetch(
                    `${API_BASE}/api/start`,
                    {
                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body:
                            JSON.stringify({

                                camera_index:
                                    parseInt(
                                        el.cameraIndex.value,
                                        10
                                    ),

                                confidence:
                                    parseFloat(
                                        el.confidence.value
                                    )

                            })
                    }
                );


            const data =
                await res.json();


            if (!data.ok) {

                setSidebarMsg(
                    data.error ||
                    "Failed to start.",
                    "error"
                );

                return;

            }


            setSidebarMsg(
                "Started.",
                "success"
            );


            el.videoPlaceholder.style.display =
                "none";


            connectWebSocket();

        }

        catch (error) {

            setSidebarMsg(
                "Could not reach backend at " +
                API_BASE,
                "error"
            );

        }

    }
);


// ============================================================
// STOP
// ============================================================

el.stopBtn.addEventListener(
    "click",
    async () => {

        try {

            await fetch(
                `${API_BASE}/api/stop`,
                {
                    method: "POST"
                }
            );

        }
        catch (error) {}



        if (ws) {

            ws.close();
            ws = null;

        }


        el.videoPlaceholder.style.display =
            "block";


        setStatus(
            false,
            "DISCONNECTED"
        );


        setSidebarMsg(
            "Stopped.",
            "success"
        );


        clearMapHeatmap();

    }
);


// ============================================================
// CALIBRATION
// ============================================================

let pickedPoints = [];
let pickingActive = false;

const ctx2d =
    el.calibCanvas.getContext("2d");


function resizeCanvasToImage() {

    if (!el.videoFrame.naturalWidth)
        return;


    el.calibCanvas.width =
        el.videoFrame.clientWidth;


    el.calibCanvas.height =
        el.videoFrame.clientHeight;


    redrawMarkers();

}


window.addEventListener(
    "resize",
    resizeCanvasToImage
);


el.videoFrame.addEventListener(
    "load",
    resizeCanvasToImage
);


el.pickPointsBtn.addEventListener(
    "click",
    () => {

        pickingActive =
            !pickingActive;


        pickedPoints = [];


        el.calibCanvas.classList.toggle(
            "active",
            pickingActive
        );


        el.pickPointsBtn.classList.toggle(
            "picking",
            pickingActive
        );


        el.applyCalibBtn.disabled = true;


        if (pickingActive) {

            el.pickPointsBtn.textContent =
                "Cancel (0/4 points)";

            el.pickStatus.textContent =
                "0/4 points";

        }

        else {

            el.pickPointsBtn.textContent =
                "Click points on video";

            el.pickStatus.textContent =
                "0/4 points";

        }


        redrawMarkers();

    }
);


el.calibCanvas.addEventListener(
    "click",
    (e) => {

        if (!pickingActive)
            return;


        const rect =
            el.calibCanvas
                .getBoundingClientRect();


        const displayX =
            e.clientX - rect.left;


        const displayY =
            e.clientY - rect.top;


        const scaleX =
            el.videoFrame.naturalWidth /
            el.videoFrame.clientWidth;


        const scaleY =
            el.videoFrame.naturalHeight /
            el.videoFrame.clientHeight;


        const frameX =
            displayX * scaleX;


        const frameY =
            displayY * scaleY;


        pickedPoints.push([
            frameX,
            frameY
        ]);


        redrawMarkers();


        el.pickStatus.textContent =
            `${pickedPoints.length}/4 points`;


        if (pickedPoints.length >= 4) {

            pickingActive = false;


            el.calibCanvas.classList.remove(
                "active"
            );


            el.pickPointsBtn.classList.remove(
                "picking"
            );


            el.pickPointsBtn.textContent =
                "Re-pick points";


            el.applyCalibBtn.disabled =
                false;


            el.pickStatus.textContent =
                "4/4 points set";

        }

        else {

            el.pickPointsBtn.textContent =
                `Cancel (${pickedPoints.length}/4 points)`;

        }

    }
);


function redrawMarkers() {

    ctx2d.clearRect(
        0,
        0,
        el.calibCanvas.width,
        el.calibCanvas.height
    );


    if (pickedPoints.length === 0)
        return;


    const scaleX =
        el.videoFrame.clientWidth /
        (
            el.videoFrame.naturalWidth ||
            el.videoFrame.clientWidth
        );


    const scaleY =
        el.videoFrame.clientHeight /
        (
            el.videoFrame.naturalHeight ||
            el.videoFrame.clientHeight
        );


    ctx2d.strokeStyle =
        "#22C55E";


    ctx2d.fillStyle =
        "#22C55E";


    ctx2d.lineWidth = 2;


    const displayPts =
        pickedPoints.map(
            ([x, y]) => [
                x * scaleX,
                y * scaleY
            ]
        );


    displayPts.forEach(
        ([x, y], i) => {

            ctx2d.beginPath();

            ctx2d.arc(
                x,
                y,
                6,
                0,
                Math.PI * 2
            );

            ctx2d.fill();


            ctx2d.font =
                "bold 13px Inter";


            ctx2d.fillText(
                String(i + 1),
                x + 10,
                y - 10
            );

        }
    );


    if (displayPts.length > 1) {

        ctx2d.beginPath();

        ctx2d.moveTo(
            displayPts[0][0],
            displayPts[0][1]
        );


        for (
            let i = 1;
            i < displayPts.length;
            i++
        ) {

            ctx2d.lineTo(
                displayPts[i][0],
                displayPts[i][1]
            );

        }


        if (displayPts.length === 4)
            ctx2d.closePath();


        ctx2d.stroke();

    }

}


// ============================================================
// CALIBRATION PRESET
// ============================================================

el.calibPreset.addEventListener(
    "change",
    () => {

        el.customSizeRow.style.display =
            el.calibPreset.value === "custom"
                ? "block"
                : "none";

    }
);


// ============================================================
// APPLY CALIBRATION
// ============================================================

el.applyCalibBtn.addEventListener(
    "click",
    async () => {

        if (pickedPoints.length !== 4)
            return;


        let width;
        let length;


        if (
            el.calibPreset.value ===
            "custom"
        ) {

            width =
                parseFloat(
                    el.customWidth.value
                );


            length =
                parseFloat(
                    el.customLength.value
                );

        }

        else {

            [
                width,
                length
            ] =
                el.calibPreset.value
                    .split(",")
                    .map(Number);

        }


        const meters = [

            [0, 0],

            [width, 0],

            [width, length],

            [0, length]

        ];


        try {

            const res =
                await fetch(
                    `${API_BASE}/api/calibrate`,
                    {

                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body:
                            JSON.stringify({

                                pixels:
                                    pickedPoints,

                                meters:
                                    meters

                            })

                    }
                );


            const data =
                await res.json();


            setSidebarMsg(

                data.ok
                    ? "Calibration applied."
                    : data.error,

                data.ok
                    ? "success"
                    : "error"

            );

        }

        catch (error) {

            setSidebarMsg(
                "Could not reach backend.",
                "error"
            );

        }

    }
);


// ============================================================
// SIDEBAR MESSAGE
// ============================================================

function setSidebarMsg(
    text,
    kind
) {

    el.sidebarMsg.textContent =
        text;


    el.sidebarMsg.className =
        `sidebar-msg ${kind}`;

}


// ============================================================
// WEBSOCKET
// ============================================================

function connectWebSocket() {

    if (
        ws &&
        ws.readyState === WebSocket.OPEN
    )
        return;


    ws =
        new WebSocket(WS_URL);


    ws.onopen =
        () => {

            setStatus(
                false,
                "CONNECTED"
            );

        };


    ws.onclose =
        () => {

            setStatus(
                false,
                "DISCONNECTED"
            );

        };


    ws.onerror =
        () => {

            setSidebarMsg(
                "WebSocket error — is the backend running?",
                "error"
            );

        };


    ws.onmessage =
        (event) => {

            try {

                const data =
                    JSON.parse(
                        event.data
                    );


                if (
                    data.type ===
                    "error"
                ) {

                    setSidebarMsg(
                        data.message,
                        "error"
                    );

                    return;

                }


                renderFrame(data);

            }

            catch (error) {

                console.error(
                    "Invalid WebSocket data:",
                    error
                );

            }

        };

}


// ============================================================
// RENDER FRAME
// ============================================================

function renderFrame(data) {

    // -------------------------------
    // VIDEO
    // -------------------------------

    if (data.frame_b64) {

        el.videoFrame.src =
            `data:image/jpeg;base64,${data.frame_b64}`;


        el.videoFrame.style.display =
            "block";


        el.videoPlaceholder.style.display =
            "none";


        resizeCanvasToImage();

    }


    // -------------------------------
    // STATUS
    // -------------------------------

    setStatus(
        data.is_alert,
        data.is_alert
            ? "ALERT — HIGH CARBON ZONE"
            : "SYSTEM NORMAL"
    );


    if (data.is_alert) {

        el.alertBanner.className =
            "alert-banner alert-banner-danger";


        el.alertBanner.textContent =
            `${Number(
                data.co2_rate_g_per_min
            ).toFixed(0)}
            g CO2/min — 
            ${data.alert_message || "High carbon zone"}`;

    }

    else {

        el.alertBanner.className =
            "alert-banner alert-banner-ok";


        el.alertBanner.textContent =
            `Emissions normal — ${
                Number(
                    data.co2_rate_g_per_min || 0
                ).toFixed(0)
            } g CO2/min`;

    }


    // -------------------------------
    // METRICS
    // -------------------------------

    el.co2Rate.textContent =
        `${Number(
            data.co2_rate_g_per_min || 0
        ).toFixed(0)} g/min`;


    el.idlingCount.textContent =
        data.idling_count || 0;


    el.co2Total.textContent =
        `${Number(
            data.co2_grand_total_g || 0
        ).toFixed(0)} g`;


    // -------------------------------
    // VEHICLES
    // -------------------------------

    const vehicleCounts =
        data.vehicle_counts || {};


    el.vehicleChips.innerHTML =
        Object.entries(
            vehicleCounts
        )
        .map(
            ([type, count]) => `

                <div class="chip">

                    <span class="chip-count">
                        ${VEHICLE_ICONS[type] || "🚙"}
                        ${count}
                    </span>

                    <span class="chip-label">
                        ${type}
                    </span>

                </div>

            `
        )
        .join("");


    // -------------------------------
    // CO2 BY TYPE
    // -------------------------------

    const co2ByType =
        data.co2_by_type || {};


    el.co2ByTypeBody.innerHTML =
        Object.entries(
            co2ByType
        )
        .map(
            ([type, value]) => `

                <tr>

                    <td>${type}</td>

                    <td>
                        ${Number(value).toFixed(1)}
                    </td>

                </tr>

            `
        )
        .join("");


    // -------------------------------
    // TREND
    // -------------------------------

    trendData.push({

        t:
            data.timestamp ||
            Date.now(),

        g:
            Number(
                data.co2_step_g || 0
            )

    });


    if (
        trendData.length >
        MAX_TREND_POINTS
    ) {

        trendData.shift();

    }


    updateTrendChart();


    // -------------------------------
    // OLD GRID
    // -------------------------------

    renderHeatmapGrid(
        data.heatmap
    );


    // -------------------------------
    // NEW MAP
    // -------------------------------

    renderMapHeatmap(
        data.heatmap
    );

}


// ============================================================
// STATUS
// ============================================================

function setStatus(
    isAlert,
    text
) {

    el.statusText.textContent =
        text;


    el.statusPill.className =
        `status-pill ${
            isAlert
                ? "status-alert"
                : "status-ok"
        }`;

}


// ============================================================
// CHART
// ============================================================

function initTrendChart() {

    const canvas =
        document
            .getElementById(
                "trendChart"
            );


    if (!canvas)
        return;


    const ctx =
        canvas.getContext("2d");


    trendChart =
        new Chart(
            ctx,
            {

                type: "line",

                data: {

                    labels: [],

                    datasets: [

                        {

                            label:
                                "CO2 (g) per step",

                            data: [],

                            borderColor:
                                "#22C55E",

                            backgroundColor:
                                "rgba(34,197,94,0.1)",

                            tension: 0.3,

                            pointRadius: 0,

                            fill: true

                        }

                    ]

                },


                options: {

                    responsive: true,

                    animation: false,

                    scales: {

                        x: {
                            display: false
                        },

                        y: {

                            ticks: {
                                color: "#9CA3AF"
                            },

                            grid: {
                                color: "#262B36"
                            }

                        }

                    },


                    plugins: {

                        legend: {
                            display: false
                        }

                    }

                }

            }
        );

}


function updateTrendChart() {

    if (!trendChart)
        return;


    trendChart.data.labels =
        trendData.map(
            () => ""
        );


    trendChart.data.datasets[0].data =
        trendData.map(
            d => d.g
        );


    trendChart.update();

}


// ============================================================
// OLD GRID HEATMAP
// ============================================================

let heatmapCells = null;


function initHeatmapGrid(
    rows,
    cols
) {

    if (!el.heatmapGrid)
        return;


    el.heatmapGrid.innerHTML =
        "";


    heatmapCells = [];


    for (
        let i = 0;
        i < rows * cols;
        i++
    ) {

        const cell =
            document.createElement(
                "div"
            );


        cell.className =
            "heatmap-cell";


        el.heatmapGrid.appendChild(
            cell
        );


        heatmapCells.push(
            cell
        );

    }

}


function renderHeatmapGrid(
    grid
) {

    if (
        !grid ||
        grid.length === 0
    )
        return;


    const rows =
        grid.length;


    const cols =
        grid[0].length;


    if (
        !heatmapCells ||
        heatmapCells.length !==
            rows * cols
    ) {

        initHeatmapGrid(
            rows,
            cols
        );

    }


    const flat =
        grid.flat();


    const max =
        Math.max(
            1,
            ...flat
        );


    flat.forEach(
        (value, i) => {

            const intensity =
                Math.min(
                    1,
                    value / max
                );


            heatmapCells[i].style.background =
                `rgba(
                    239,
                    68,
                    68,
                    ${0.05 + intensity * 0.9}
                )`;

        }
    );

}


// ============================================================
// LEAFLET MAP
// ============================================================

let adminMap = null;
let adminHeatLayer = null;


// Bangkok center
const BANGKOK_CENTER = [
    13.7563,
    100.5018
];


function initAdminMap() {

    const mapElement =
        document.getElementById(
            "adminMap"
        );


    if (!mapElement)
        return;


    adminMap =
        L.map(
            "adminMap",
            {
                center:
                    BANGKOK_CENTER,

                zoom: 11,

                minZoom: 9,

                maxZoom: 18

            }
        );


    L.tileLayer(
        "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        {

            attribution:
                '&copy; OpenStreetMap contributors',

            maxZoom: 19

        }
    ).addTo(
        adminMap
    );


    // Bangkok center marker

    L.marker(
        BANGKOK_CENTER
    )
    .addTo(adminMap)
    .bindPopup(
        `
        <b>CALER</b><br>
        Bangkok Carbon Monitoring Center
        `
    );


    setTimeout(
        () => adminMap.invalidateSize(),
        300
    );

}


// ============================================================
// CONVERT GRID TO MAP HEATMAP
// ============================================================

function renderMapHeatmap(
    grid
) {

    if (
        !adminMap ||
        !grid ||
        grid.length === 0
    )
        return;


    const rows =
        grid.length;


    const cols =
        grid[0].length;


    const flat =
        grid.flat();


    const max =
        Math.max(
            1,
            ...flat
        );


    const points = [];


    /*
        IMPORTANT:

        ตอนนี้ heatmap จาก backend
        เป็น grid ของภาพกล้อง

        ดังนั้นเรากระจาย grid
        รอบพื้นที่กรุงเทพฯ
        เพื่อทำ prototype map

        ยังไม่ใช่ GPS จริง
    */


    const latMin =
        13.68;


    const latMax =
        13.82;


    const lngMin =
        100.40;


    const lngMax =
        100.62;


    for (
        let y = 0;
        y < rows;
        y++
    ) {

        for (
            let x = 0;
            x < cols;
            x++
        ) {

            const value =
                Number(
                    grid[y][x] || 0
                );


            if (value <= 0)
                continue;


            const intensity =
                Math.min(
                    1,
                    value / max
                );


            const lat =
                latMax -
                (
                    y / Math.max(
                        1,
                        rows - 1
                    )
                ) *
                (
                    latMax - latMin
                );


            const lng =
                lngMin +
                (
                    x / Math.max(
                        1,
                        cols - 1
                    )
                ) *
                (
                    lngMax - lngMin
                );


            points.push(
                [
                    lat,
                    lng,
                    intensity
                ]
            );

        }

    }


    if (adminHeatLayer) {

        adminMap.removeLayer(
            adminHeatLayer
        );

    }


    adminHeatLayer =
        L.heatLayer(
            points,
            {

                radius: 35,

                blur: 30,

                maxZoom: 15,

                minOpacity: 0.25,

                max: 1

            }
        )
        .addTo(
            adminMap
        );

}


// ============================================================
// CLEAR MAP
// ============================================================

function clearMapHeatmap() {

    if (
        adminMap &&
        adminHeatLayer
    ) {

        adminMap.removeLayer(
            adminHeatLayer
        );


        adminHeatLayer =
            null;

    }

}


// ============================================================
// INIT
// ============================================================

initTrendChart();

initHeatmapGrid(
    20,
    20
);

initAdminMap();