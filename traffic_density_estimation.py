# ============================================================
# AI-BASED DIGITAL TRAFFIC DENSITY ESTIMATION SYSTEM
# Complete Single-File Project
# Python + OpenCV + YOLO + Flask + HTML + CSS + JavaScript
# ============================================================


# ===================== SECTION 1: IMPORTS ====================

import cv2
import time
import threading
import numpy as np

from datetime import datetime
from collections import deque

from flask import (
    Flask,
    render_template_string,
    Response,
    jsonify
)

from ultralytics import YOLO


# ===================== SECTION 2: CONFIGURATION ===============

app = Flask(__name__)

MODEL_PATH = "yolov8n.pt"

CAMERA_INDEX = 0

# COCO vehicle class IDs
VEHICLE_CLASSES = {
    2: "Car",
    3: "Motorcycle",
    5: "Bus",
    7: "Truck"
}

# Road monitoring region (relative coordinates)
ROAD_ZONE = (0.10, 0.25, 0.90, 0.95)

# Density thresholds
LOW_LIMIT = 40
MODERATE_LIMIT = 70

# Detection configuration
CONFIDENCE = 0.35

# Historical traffic measurements
traffic_history = deque(maxlen=30)

# Shared application data
stats = {
    "vehicles": 0,
    "cars": 0,
    "motorcycles": 0,
    "buses": 0,
    "trucks": 0,
    "density": 0,
    "occupancy": 0,
    "status": "LOW",
    "alert": "Traffic Flow Normal",
    "camera": "Offline",
    "updated": "--"
}

# Thread synchronization
data_lock = threading.Lock()

# Camera controls
camera = None
camera_running = False
camera_thread = None

# Latest processed frame
latest_frame = None


# ===================== SECTION 3: LOAD YOLO MODEL ==============

print("Loading vehicle detection model...")

model = YOLO(MODEL_PATH)

print("YOLO model loaded successfully!")


# ===================== SECTION 4: TRAFFIC CALCULATIONS ==========

def calculate_density(vehicle_count, road_capacity=35):

    if road_capacity <= 0:
        return 0

    density = (vehicle_count / road_capacity) * 100

    return round(min(density, 100), 2)


def calculate_occupancy(frame, boxes):

    height, width = frame.shape[:2]

    x1, y1, x2, y2 = ROAD_ZONE

    zone_area = (
        (x2 - x1) * width *
        (y2 - y1) * height
    )

    if zone_area <= 0:
        return 0

    occupied_area = 0

    for box in boxes:

        bx1, by1, bx2, by2 = box

        occupied_area += max(
            0, bx2 - bx1
        ) * max(
            0, by2 - by1
        )

    occupancy = (
        occupied_area / zone_area
    ) * 100

    return round(min(occupancy, 100), 2)


def get_traffic_status(density):

    if density <= LOW_LIMIT:
        return "LOW", "Traffic Flow Normal"

    elif density <= MODERATE_LIMIT:
        return "MODERATE", "Moderate Traffic Detected"

    return "HIGH", "Congestion Alert! Traffic Density Above 70%"


# ===================== SECTION 5: VEHICLE DETECTION =============

def detect_vehicles(frame):

    results = model(
        frame,
        conf=CONFIDENCE,
        verbose=False
    )

    counts = {
        "Car": 0,
        "Motorcycle": 0,
        "Bus": 0,
        "Truck": 0
    }

    detected_boxes = []

    annotated = frame.copy()

    height, width = frame.shape[:2]

    # Draw road monitoring zone
    zx1, zy1, zx2, zy2 = ROAD_ZONE

    zone = (
        int(zx1 * width),
        int(zy1 * height),
        int(zx2 * width),
        int(zy2 * height)
    )

    cv2.rectangle(
        annotated,
        zone[:2],
        zone[2:],
        (0, 255, 255),
        2
    )

    # Process detections
    for result in results:

        for box in result.boxes:

            class_id = int(box.cls[0])

            if class_id not in VEHICLE_CLASSES:
                continue

            confidence = float(box.conf[0])

            if confidence < CONFIDENCE:
                continue

            vehicle_name = VEHICLE_CLASSES[class_id]

            x1, y1, x2, y2 = map(
                int, box.xyxy[0]
            )

            counts[vehicle_name] += 1

            detected_boxes.append(
                (x1, y1, x2, y2)
            )

            # Vehicle label
            label = (
                f"{vehicle_name} "
                f"{confidence * 100:.1f}%"
            )

            color = {
                "Car": (0, 255, 0),
                "Motorcycle": (255, 255, 0),
                "Bus": (255, 140, 0),
                "Truck": (0, 0, 255)
            }[vehicle_name]

            cv2.rectangle(
                annotated,
                (x1, y1),
                (x2, y2),
                color,
                2
            )

            cv2.putText(
                annotated,
                label,
                (x1, max(20, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color,
                2
            )

    # Total vehicle count
    total = sum(counts.values())

    density = calculate_density(total)

    occupancy = calculate_occupancy(
        frame,
        detected_boxes
    )

    status, alert = get_traffic_status(density)

    # Update shared statistics
    with data_lock:

        stats.update({
            "vehicles": total,
            "cars": counts["Car"],
            "motorcycles": counts["Motorcycle"],
            "buses": counts["Bus"],
            "trucks": counts["Truck"],
            "density": density,
            "occupancy": occupancy,
            "status": status,
            "alert": alert,
            "camera": "Online",
            "updated": datetime.now().strftime(
                "%H:%M:%S"
            )
        })

        traffic_history.append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "density": density,
            "vehicles": total
        })

    # Overlay statistics on camera frame
    cv2.putText(
        annotated,
        f"Vehicles: {total}",
        (15, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (255, 255, 255),
        2
    )

    cv2.putText(
        annotated,
        f"Density: {density}%",
        (15, 65),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 255),
        2
    )

    return annotated


# ===================== SECTION 6: CAMERA MANAGEMENT ============

def camera_loop():

    global camera, camera_running, latest_frame

    while camera_running:

        if camera is None or not camera.isOpened():

            with data_lock:
                stats["camera"] = "Offline"

            time.sleep(1)
            continue

        success, frame = camera.read()

        if not success:
            time.sleep(0.1)
            continue

        try:

            processed = detect_vehicles(frame)

            with data_lock:
                latest_frame = processed

        except Exception as error:

            print("Detection error:", error)

        time.sleep(0.03)


def start_camera():

    global camera
    global camera_running
    global camera_thread

    if camera_running:
        return True

    camera = cv2.VideoCapture(CAMERA_INDEX)

    if not camera.isOpened():

        camera.release()
        camera = None

        return False

    camera_running = True

    camera_thread = threading.Thread(
        target=camera_loop,
        daemon=True
    )

    camera_thread.start()

    return True


def stop_camera():

    global camera
    global camera_running
    global latest_frame

    camera_running = False

    if camera is not None:

        camera.release()
        camera = None

    with data_lock:

        latest_frame = None

        stats["camera"] = "Offline"


# ===================== SECTION 7: VIDEO STREAM =================

def generate_frames():

    while True:

        with data_lock:
            frame = (
                latest_frame.copy()
                if latest_frame is not None
                else None
            )

        if frame is None:

            time.sleep(0.1)
            continue

        success, buffer = cv2.imencode(
            ".jpg",
            frame
        )

        if not success:
            continue

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + buffer.tobytes()
            + b"\r\n"
        )


# ===================== SECTION 8: HTML DASHBOARD ================

HTML_PAGE = """

<!DOCTYPE html>
<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>Digital Traffic Density Estimation System</title>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

<style>

* {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
}

body {
    background: #06152d;
    color: white;
    font-family: Arial, sans-serif;
    padding: 18px;
}

header {
    text-align: center;
    background: #09264b;
    border: 1px solid #00bfff;
    border-radius: 14px;
    padding: 20px;
    margin-bottom: 18px;
}

header h1 {
    color: #00e5ff;
    margin-bottom: 8px;
}

header p {
    color: #b9d8f5;
}

.panel {
    background: #09213d;
    border: 1px solid #168ed0;
    border-radius: 13px;
    padding: 15px;
    margin-bottom: 15px;
}

.panel h2 {
    color: #00d9ff;
    margin-bottom: 14px;
    font-size: 19px;
}

.camera {
    width: 100%;
    background: #000;
    border-radius: 10px;
    min-height: 230px;
    object-fit: contain;
}

.controls {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    margin-top: 12px;
}

button {
    flex: 1;
    min-width: 120px;
    padding: 13px;
    border: none;
    border-radius: 8px;
    font-weight: bold;
    cursor: pointer;
    color: white;
}

.start {
    background: #079c42;
}

.stop {
    background: #dc3545;
}

.reset {
    background: #345a83;
}

.cards {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
}

.stat {
    text-align: center;
    padding: 20px 10px;
    border: 1px solid #168ed0;
    background: #0b3156;
    border-radius: 12px;
}

.stat h3 {
    font-size: 14px;
    color: #b5d9f5;
}

.stat strong {
    display: block;
    font-size: 30px;
    margin-top: 9px;
    color: #00e5ff;
}

.vehicle-list {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px;
}

.vehicle {
    background: #12385d;
    padding: 15px;
    border-radius: 9px;
    text-align: center;
}

.vehicle span {
    display: block;
    color: #00e5ff;
    font-size: 24px;
    font-weight: bold;
    margin-top: 7px;
}

.alert {
    text-align: center;
    padding: 17px;
    border-radius: 10px;
    background: #14502d;
    color: #65ff91;
    font-weight: bold;
}

.alert.high {
    background: #661b22;
    color: #ff7777;
}

.progress {
    background: #17344d;
    height: 18px;
    border-radius: 20px;
    overflow: hidden;
    margin-top: 10px;
}

.progress-bar {
    width: 0%;
    height: 100%;
    background: #00e676;
    transition: width .4s;
}

canvas {
    max-height: 260px;
}

table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}

th, td {
    padding: 11px 6px;
    text-align: center;
    border-bottom: 1px solid #28516d;
}

th {
    color: #00e5ff;
}

footer {
    text-align: center;
    color: #8baac5;
    padding: 15px;
}

</style>

</head>

<body>

<header>

<h1>🚘 Digital Traffic Density Estimation System</h1>

<p>AI-Powered Smart Traffic Monitoring Dashboard</p>

</header>


<!-- CAMERA FEED -->

<section class="panel">

<h2>📷 Traffic Camera Feed</h2>

<img id="cameraFeed"
class="camera"
src="/video_feed"
alt="Camera feed">

<div class="controls">

<button class="start"
onclick="startCamera()">
Start Camera
</button>

<button class="stop"
onclick="stopCamera()">
Stop Camera
</button>

<button class="reset"
onclick="resetSystem()">
Reset
</button>

</div>

<p id="cameraStatus">Camera: Offline</p>

</section>


<!-- VEHICLE STATISTICS -->

<section class="panel">

<h2>🚗 Vehicle Classification</h2>

<div class="vehicle-list">

<div class="vehicle">
Cars
<span id="cars">0</span>
</div>

<div class="vehicle">
Buses
<span id="buses">0</span>
</div>

<div class="vehicle">
Motorcycles
<span id="motorcycles">0</span>
</div>

<div class="vehicle">
Trucks
<span id="trucks">0</span>
</div>

</div>

</section>


<!-- MAIN STATISTICS -->

<section class="panel">

<h2>📊 Traffic Statistics</h2>

<div class="cards">

<div class="stat">
<h3>Total Vehicles</h3>
<strong id="vehicles">0</strong>
</div>

<div class="stat">
<h3>Traffic Density</h3>
<strong id="density">0%</strong>
</div>

<div class="stat">
<h3>Road Occupancy</h3>
<strong id="occupancy">0%</strong>
</div>

<div class="stat">
<h3>Traffic Status</h3>
<strong id="status">LOW</strong>
</div>

</div>

</section>


<!-- DENSITY PROGRESS -->

<section class="panel">

<h2>Traffic Density Level</h2>

<div class="progress">

<div class="progress-bar"
id="densityBar">
</div>

</div>

<p id="densityText">0% density</p>

</section>


<!-- CONGESTION ALERT -->

<section class="panel">

<h2>⚠ Traffic Alert</h2>

<div class="alert" id="alertBox">

Traffic Flow Normal

</div>

</section>


<!-- TRAFFIC TREND -->

<section class="panel">

<h2>📈 Traffic Density Trend</h2>

<canvas id="trafficChart"></canvas>

</section>


<!-- RECENT DETECTIONS -->

<section class="panel">

<h2>🕒 Recent Traffic Measurements</h2>

<table>

<thead>
<tr>
<th>Time</th>
<th>Vehicles</th>
<th>Density</th>
</tr>
</thead>

<tbody id="history">

</tbody>

</table>

</section>


<footer>

AI-Based Digital Traffic Monitoring System

</footer>


<script>

// ================= SECTION 9: CHART CONFIGURATION =============

const chart = new Chart(
    document.getElementById("trafficChart"),
    {
        type: "line",

        data: {
            labels: [],

            datasets: [{
                label: "Traffic Density (%)",
                data: [],
                borderWidth: 3,
                tension: 0.3,
                fill: true
            }]
        },

        options: {
            responsive: true,

            scales: {
                y: {
                    min: 0,
                    max: 100
                }
            }
        }
    }
);


// ================= SECTION 10: UPDATE DASHBOARD ===============

async function updateDashboard() {

    try {

        const response = await fetch("/stats");

        const data = await response.json();

        document.getElementById("vehicles")
            .textContent = data.vehicles;

        document.getElementById("cars")
            .textContent = data.cars;

        document.getElementById("buses")
            .textContent = data.buses;

        document.getElementById("motorcycles")
            .textContent = data.motorcycles;

        document.getElementById("trucks")
            .textContent = data.trucks;

        document.getElementById("density")
            .textContent = data.density + "%";

        document.getElementById("occupancy")
            .textContent = data.occupancy + "%";

        document.getElementById("status")
            .textContent = data.status;

        document.getElementById("cameraStatus")
            .textContent = "Camera: " + data.camera;

        document.getElementById("densityBar")
            .style.width = data.density + "%";

        document.getElementById("densityText")
            .textContent = data.density + "% density";

        const alertBox =
            document.getElementById("alertBox");

        alertBox.textContent = data.alert;

        alertBox.className = "alert";

        if (data.status === "HIGH") {
            alertBox.classList.add("high");
        }

        // Update graph
        chart.data.labels = data.history.map(
            item => item.time
        );

        chart.data.datasets[0].data =
            data.history.map(
                item => item.density
            );

        chart.update();

        // Update history table
        const history = document.getElementById(
            "history"
        );

        history.innerHTML = "";

        [...data.history].reverse().forEach(item => {

            const row = document.createElement("tr");

            [item.time, item.vehicles,
             item.density + "%"].forEach(value => {

                const cell = document.createElement("td");

                cell.textContent = value;

                row.appendChild(cell);

            });

            history.appendChild(row);

        });

    }

    catch(error) {

        console.error("Dashboard update failed:", error);

    }

}


// ================= SECTION 11: CAMERA CONTROLS =================

async function startCamera() {

    const response = await fetch("/start");

    const result = await response.json();

    if (result.success) {

        document.getElementById("cameraFeed").src =
            "/video_feed?time=" + Date.now();

    }

    updateDashboard();

}


async function stopCamera() {

    await fetch("/stop");

    document.getElementById("cameraFeed").removeAttribute(
        "src"
    );

    updateDashboard();

}


async function resetSystem() {

    await fetch("/reset");

    updateDashboard();

}


// Automatically refresh dashboard
setInterval(updateDashboard, 1500);

updateDashboard();

</script>

</body>
</html>
"""


# ===================== SECTION 12: FLASK ROUTES =================


@app.route("/")
def home():

    return render_template_string(HTML_PAGE)


@app.route("/start")
def start():

    success = start_camera()

    return jsonify({
        "success": success,
        "message": (
            "Camera started"
            if success
            else "Camera unavailable"
        )
    })


@app.route("/stop")
def stop():

    stop_camera()

    return jsonify({
        "success": True,
        "message": "Camera stopped"
    })


@app.route("/video_feed")
def video_feed():

    return Response(
        generate_frames(),
        mimetype=(
            "multipart/x-mixed-replace; boundary=frame"
        )
    )


@app.route("/stats")
def get_stats():

    with data_lock:

        current_stats = stats.copy()

        history = list(traffic_history)

    return jsonify({
        **current_stats,
        "history": history
    })


@app.route("/reset")
def reset():

    with data_lock:

        for key in [
            "vehicles",
            "cars",
            "motorcycles",
            "buses",
            "trucks",
            "density",
            "occupancy"
        ]:
            stats[key] = 0

        stats["status"] = "LOW"

        stats["alert"] = "Traffic Flow Normal"

        traffic_history.clear()

    return jsonify({
        "success": True,
        "message": "Statistics reset"
    })


# ===================== SECTION 13: APPLICATION START ============

if __name__ == "__main__":

    print("=" * 55)

    print("AI-BASED TRAFFIC DENSITY ESTIMATION SYSTEM")

    print("=" * 55)

    print("Starting Flask server...")

    print("Open: http://127.0.0.1:5000")

    print("=" * 55)

    try:

        app.run(
            host="127.0.0.1",
            port=5000,
            debug=False,
            threaded=True
        )

    finally:

        stop_camera()
