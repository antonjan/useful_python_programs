# ==============================================================
# DIGITAL FIRE AND FLAME RECOGNITION SYSTEM
# Python + OpenCV + NumPy + Flask + HTML + CSS + JavaScript
# ==============================================================


# -------------------- SECTION 1: IMPORT LIBRARIES ----------------

import cv2
import numpy as np
import threading
import time

from datetime import datetime
from flask import Flask, jsonify, Response, render_template_string


# -------------------- SECTION 2: APPLICATION SETUP ----------------

app = Flask(__name__)

camera = cv2.VideoCapture(0)

camera_lock = threading.Lock()
data_lock = threading.Lock()

fire_detected = False
confidence = 0.0
camera_status = camera.isOpened()

detection_history = []
activity_data = []

last_history_time = 0
last_activity_time = 0

MAX_HISTORY = 30


# -------------------- SECTION 3: FIRE DETECTION -------------------

def detect_fire(frame):

    # Convert image into HSV colour space
    hsv = cv2.cvtColor(
        frame, cv2.COLOR_BGR2HSV
    )

    # Orange and yellow flame colour ranges
    lower_fire = np.array([5, 100, 150])
    upper_fire = np.array([40, 255, 255])

    mask = cv2.inRange(
        hsv, lower_fire, upper_fire
    )

    # Include red colour range
    lower_red = np.array([0, 120, 150])
    upper_red = np.array([10, 255, 255])

    red_mask1 = cv2.inRange(
        hsv, lower_red, upper_red
    )

    lower_red2 = np.array([170, 120, 150])
    upper_red2 = np.array([179, 255, 255])

    red_mask2 = cv2.inRange(
        hsv, lower_red2, upper_red2
    )

    mask = cv2.bitwise_or(
        mask,
        cv2.bitwise_or(red_mask1, red_mask2)
    )

    # Remove small noise
    kernel = np.ones((5, 5), np.uint8)

    mask = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, kernel
    )

    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE, kernel
    )

    # Find flame-coloured regions
    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    frame_area = frame.shape[0] * frame.shape[1]

    detected = False
    score = 0.0
    fire_box = None

    largest_area = 0

    for contour in contours:

        area = cv2.contourArea(contour)

        if area > largest_area:
            largest_area = area

            x, y, w, h = cv2.boundingRect(contour)

            fire_box = (x, y, w, h)

    # Filter very small coloured regions
    if largest_area > 800:

        detected = True

        ratio = largest_area / frame_area

        # Heuristic score, not an AI probability
        score = min(
            99.0,
            60.0 + ratio * 2000
        )

    return detected, score, fire_box, mask


# -------------------- SECTION 4: HISTORY MANAGEMENT ---------------

def update_history(detected, score):

    global last_history_time

    current_time = time.time()

    # Save a new record every 3 seconds
    if current_time - last_history_time >= 3:

        status = (
            "Fire Detected"
            if detected else "No Fire"
        )

        record = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "status": status,
            "confidence": round(score, 1)
        }

        with data_lock:

            detection_history.insert(0, record)

            del detection_history[MAX_HISTORY:]

        last_history_time = current_time


# -------------------- SECTION 5: ACTIVITY MONITORING ---------------

def update_activity(detected):

    global last_activity_time

    current_time = time.time()

    if current_time - last_activity_time >= 5:

        activity_data.append({
            "time": datetime.now().strftime("%H:%M"),
            "value": 100 if detected else 0
        })

        if len(activity_data) > 12:
            activity_data.pop(0)

        last_activity_time = current_time


# -------------------- SECTION 6: VIDEO PROCESSING -----------------

def process_frame(frame):

    global fire_detected, confidence

    detected, score, box, mask = detect_fire(frame)

    display = frame.copy()

    if detected:

        fire_detected = True
        confidence = score

        if box:

            x, y, w, h = box

            cv2.rectangle(
                display,
                (x, y),
                (x + w, y + h),
                (0, 0, 255),
                3
            )

            cv2.putText(
                display,
                "POTENTIAL FIRE",
                (x, max(25, y - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 255),
                2
            )

        cv2.putText(
            display,
            "FIRE ALERT",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 0, 255),
            3
        )

    else:

        fire_detected = False
        confidence = 0.0

        cv2.putText(
            display,
            "NO FIRE DETECTED",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

    update_history(detected, score)
    update_activity(detected)

    return display


# -------------------- SECTION 7: LIVE CAMERA STREAM ---------------

def generate_frames():

    global camera_status

    while True:

        with camera_lock:

            if not camera.isOpened():
                camera_status = False
                time.sleep(0.5)
                continue

            success, frame = camera.read()

        if not success:
            camera_status = False
            time.sleep(0.1)
            continue

        camera_status = True

        display = process_frame(frame)

        # Encode processed frame as JPEG
        success, buffer = cv2.imencode(
            ".jpg", display
        )

        if not success:
            continue

        frame_bytes = buffer.tobytes()

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + frame_bytes +
            b"\r\n"
        )


# -------------------- SECTION 8: HTML DASHBOARD -------------------

HTML_PAGE = """

<!DOCTYPE html>

<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>Digital Fire Detection System</title>

<style>

/* GENERAL DESIGN */

* {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
}

body {
    background: #07121f;
    color: white;
    font-family: Arial, sans-serif;
    padding: 15px;
}

.container {
    max-width: 1100px;
    margin: auto;
}

header {
    background: #101d30;
    border: 2px solid #ff9d00;
    border-radius: 14px;
    padding: 22px;
    text-align: center;
    margin-bottom: 15px;
}

header h1 {
    color: #ffdf35;
    font-size: 27px;
}

header p {
    margin-top: 10px;
    color: #b7c8d9;
}

.live {
    color: #37ed67;
    margin-top: 12px;
    font-weight: bold;
}

/* DASHBOARD PANELS */

.panel {
    background: #0d1d30;
    border: 1px solid #ff9d00;
    border-radius: 12px;
    padding: 16px;
    margin-bottom: 15px;
}

.panel h2 {
    color: #ffd83d;
    font-size: 19px;
    margin-bottom: 13px;
}

/* CAMERA */

.camera-frame {
    position: relative;
    width: 100%;
    background: #020912;
    border: 2px solid #e68b00;
    border-radius: 10px;
    overflow: hidden;
}

.camera-frame img {
    display: block;
    width: 100%;
    min-height: 200px;
    object-fit: contain;
}

.camera-label {
    position: absolute;
    top: 10px;
    left: 10px;
    background: #b51e1e;
    padding: 9px 13px;
    border-radius: 7px;
    font-weight: bold;
}

/* ALERT PANEL */

.alert {
    background: #241012;
    border: 2px solid #ff2828;
    border-radius: 12px;
    padding: 22px;
    text-align: center;
    margin-bottom: 15px;
}

.alert h2 {
    color: #ff3838;
    font-size: 25px;
}

.alert p {
    margin-top: 8px;
    color: #ffdf42;
}

.safe {
    border-color: #20c76b;
    background: #0d241a;
}

.safe h2 {
    color: #37ed67;
}

/* STATISTICS */

.stats {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
    margin-bottom: 15px;
}

.stat {
    background: #101d30;
    border: 1px solid #e89b12;
    border-radius: 12px;
    padding: 18px 10px;
    text-align: center;
}

.stat h3 {
    color: #c4d3e5;
    font-size: 15px;
}

.stat strong {
    display: block;
    font-size: 25px;
    margin-top: 8px;
    color: #ffd83d;
}

.red {
    color: #ff3939 !important;
}

.green {
    color: #39eb6b !important;
}

/* HISTORY TABLE */

table {
    width: 100%;
    border-collapse: collapse;
}

th, td {
    padding: 11px 6px;
    border-bottom: 1px solid #263e55;
    text-align: center;
    font-size: 14px;
}

th {
    background: #172c43;
    color: #ffdb45;
}

.fire {
    color: #ff4747;
    font-weight: bold;
}

.no-fire {
    color: #39eb6b;
    font-weight: bold;
}

/* BUTTONS */

button {
    border: none;
    border-radius: 8px;
    padding: 11px 16px;
    cursor: pointer;
    font-weight: bold;
    color: white;
    background: #126baf;
}

button:hover {
    opacity: 0.8;
}

.clear {
    background: #a52b2b;
    float: right;
}

/* ACTIVITY GRAPH */

canvas {
    width: 100%;
    height: 190px;
    background: #081321;
    border-radius: 8px;
}

/* RESPONSIVE DESIGN */

@media(max-width: 550px) {

    body {
        padding: 7px;
    }

    header h1 {
        font-size: 21px;
    }

    .stats {
        grid-template-columns: 1fr 1fr;
    }

    th, td {
        font-size: 11px;
        padding: 9px 3px;
    }

}

</style>

</head>

<body>

<div class="container">

<!-- SECTION A: HEADER -->

<header>

<h1>🔥 Digital Fire and Flame Recognition System</h1>

<p>Intelligent Fire Monitoring Dashboard</p>

<div class="live">● LIVE MONITORING</div>

</header>


<!-- SECTION B: CAMERA FEED -->

<div class="panel">

<h2>📷 Live Camera Feed</h2>

<div class="camera-frame">

<div class="camera-label">
● CAMERA FEED
</div>

<img src="/video_feed"
alt="Live camera monitoring">

</div>

</div>


<!-- SECTION C: FIRE ALERT -->

<div class="alert safe" id="alertBox">

<h2 id="alertTitle">
✓ NO FIRE DETECTED
</h2>

<p id="alertMessage">
Monitoring environment...
</p>

</div>


<!-- SECTION D: STATISTICS -->

<div class="stats">

<div class="stat">

<h3>🔥 Detection Score</h3>

<strong id="confidence">0%</strong>

</div>

<div class="stat">

<h3>🛡 Monitoring Status</h3>

<strong class="green" id="monitoring">
Active
</strong>

</div>

<div class="stat">

<h3>🚨 Alert Level</h3>

<strong class="green" id="level">
Normal
</strong>

</div>

<div class="stat">

<h3>📷 Camera Status</h3>

<strong class="green" id="camera">
Connected
</strong>

</div>

</div>


<!-- SECTION E: DETECTION HISTORY -->

<div class="panel">

<h2>🕒 Detection History

<button class="clear" onclick="clearHistory()">
Clear
</button>

</h2>

<table>

<thead>

<tr>

<th>Time</th>
<th>Status</th>
<th>Score</th>

</tr>

</thead>

<tbody id="history">

<tr>
<td colspan="3">Waiting for detection...</td>
</tr>

</tbody>

</table>

</div>


<!-- SECTION F: MONITORING ACTIVITY -->

<div class="panel">

<h2>📊 Monitoring Activity</h2>

<canvas id="activityChart"
width="700" height="190"></canvas>

</div>


<!-- SECTION G: CAMERA CONTROLS -->

<div class="panel">

<h2>⚙ System Controls</h2>

<button onclick="refreshDashboard()">
↻ Refresh Dashboard
</button>

</div>

</div>


<script>

// ---------------- SECTION 9: DASHBOARD UPDATES ----------------

let activity = [];

async function refreshDashboard() {

    try {

        const response = await fetch("/status");

        const data = await response.json();

        const alertBox =
        document.getElementById("alertBox");

        if (data.fire_detected) {

            alertBox.className = "alert";

            document.getElementById("alertTitle")
            .innerText = "⚠ FIRE DETECTED";

            document.getElementById("alertMessage")
            .innerText = "Immediate attention required!";

            document.getElementById("level")
            .innerText = "High";

            document.getElementById("level")
            .className = "red";

        }

        else {

            alertBox.className = "alert safe";

            document.getElementById("alertTitle")
            .innerText = "✓ NO FIRE DETECTED";

            document.getElementById("alertMessage")
            .innerText = "No flame-coloured region detected.";

            document.getElementById("level")
            .innerText = "Normal";

            document.getElementById("level")
            .className = "green";

        }

        document.getElementById("confidence")
        .innerText = data.confidence + "%";

        document.getElementById("camera")
        .innerText = data.camera_status ?
        "Connected" : "Offline";

        document.getElementById("camera")
        .className = data.camera_status ?
        "green" : "red";

        loadHistory();

        drawChart(data.activity);

    }

    catch(error) {

        console.error(error);

    }

}


// ---------------- SECTION 10: HISTORY DISPLAY ----------------

async function loadHistory() {

    const response = await fetch("/history");

    const records = await response.json();

    const table = document.getElementById("history");

    table.innerHTML = "";

    if (records.length === 0) {

        table.innerHTML =
        "<tr><td colspan='3'>No records available</td></tr>";

        return;

    }

    records.forEach(record => {

        const row = document.createElement("tr");

        const time = document.createElement("td");

        time.textContent = record.time;

        const status = document.createElement("td");

        status.textContent = record.status;

        status.className =
        record.status === "Fire Detected" ?
        "fire" : "no-fire";

        const score = document.createElement("td");

        score.textContent =
        record.confidence + "%";

        row.appendChild(time);

        row.appendChild(status);

        row.appendChild(score);

        table.appendChild(row);

    });

}


// ---------------- SECTION 11: ACTIVITY CHART -----------------

function drawChart(records) {

    const canvas =
    document.getElementById("activityChart");

    const ctx = canvas.getContext("2d");

    const width = canvas.width;

    const height = canvas.height;

    ctx.clearRect(0, 0, width, height);

    const left = 45;

    const right = width - 20;

    const top = 15;

    const bottom = height - 30;

    // Draw horizontal grid lines

    ctx.strokeStyle = "#34485b";

    ctx.fillStyle = "#d0dce8";

    ctx.font = "12px Arial";

    for (let i = 0; i <= 4; i++) {

        const y = bottom -
        (i / 4) * (bottom - top);

        ctx.beginPath();

        ctx.moveTo(left, y);

        ctx.lineTo(right, y);

        ctx.stroke();

        ctx.fillText(
            (i * 25) + "%",
            4,
            y + 4
        );

    }

    if (!records || records.length === 0) {
        return;
    }

    const points = records.map((item, index) => {

        return {

            x: left + index *
            (right - left) /
            Math.max(1, records.length - 1),

            y: bottom -
            (item.value / 100) *
            (bottom - top)

        };

    });

    // Draw activity line

    ctx.beginPath();

    ctx.strokeStyle = "#ffd52e";

    ctx.lineWidth = 3;

    points.forEach((point, index) => {

        if (index === 0) {

            ctx.moveTo(point.x, point.y);

        } else {

            ctx.lineTo(point.x, point.y);

        }

    });

    ctx.stroke();

    // Draw activity points

    points.forEach(point => {

        ctx.beginPath();

        ctx.arc(
            point.x,
            point.y,
            5,
            0,
            Math.PI * 2
        );

        ctx.fillStyle = "#ff9d00";

        ctx.fill();

    });

}


// ---------------- SECTION 12: CLEAR HISTORY ------------------

async function clearHistory() {

    const response = await fetch("/clear", {

        method: "POST"

    });

    if (response.ok) {

        loadHistory();

    }

}


// ---------------- SECTION 13: REFRESH CONTROLS ----------------

function refreshDashboard() {

    updateDashboard();

}

async function updateDashboard() {

    await refreshDashboardData();

}

async function refreshDashboardData() {

    await refreshDashboard();

}


// ---------------- SECTION 14: AUTOMATIC REFRESH ---------------

// Update the dashboard every second

setInterval(refreshDashboard, 1000);

refreshDashboard();

</script>

</body>

</html>

"""


# -------------------- SECTION 15: HOME ROUTE ---------------------

@app.route("/")
def home():

    return render_template_string(HTML_PAGE)


# -------------------- SECTION 16: VIDEO FEED ROUTE ---------------

@app.route("/video_feed")
def video_feed():

    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


# -------------------- SECTION 17: STATUS API ---------------------

@app.route("/status")
def status():

    with data_lock:

        return jsonify({

            "fire_detected": fire_detected,

            "confidence": round(confidence, 1),

            "camera_status": camera_status,

            "activity": list(activity_data)

        })


# -------------------- SECTION 18: HISTORY API --------------------

@app.route("/history")
def history():

    with data_lock:

        return jsonify(list(detection_history))


# -------------------- SECTION 19: CLEAR HISTORY API ---------------

@app.route("/clear", methods=["POST"])
def clear_history():

    with data_lock:

        detection_history.clear()

        activity_data.clear()

    return jsonify({

        "success": True,

        "message": "History cleared successfully"

    })


# -------------------- SECTION 20: APPLICATION ENTRY POINT ---------

if __name__ == "__main__":

    print("=" * 55)

    print("DIGITAL FIRE AND FLAME RECOGNITION SYSTEM")

    print("Starting Flask application...")

    print("Dashboard: http://127.0.0.1:5000")

    print("=" * 55)

    try:

        app.run(
            host="127.0.0.1",
            port=5000,
            debug=False,
            threaded=True
        )

    finally:

        camera.release()

        cv2.destroyAllWindows()


# ==============================================================
# END OF DIGITAL FIRE AND FLAME RECOGNITION SYSTEM
# ==============================================================
