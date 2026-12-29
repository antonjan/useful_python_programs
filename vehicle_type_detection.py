# ============================================================
# AI-BASED VEHICLE TYPE CLASSIFICATION SYSTEM
# Python + OpenCV + YOLO + Flask + HTML + CSS + JavaScript
# ============================================================


# ====================== SECTION 1 ============================
# IMPORT REQUIRED LIBRARIES
# ============================================================

from flask import Flask, request, render_template_string
from ultralytics import YOLO
import cv2
import numpy as np
import base64
import os
from datetime import datetime
from collections import Counter


# ====================== SECTION 2 ============================
# APPLICATION CONFIGURATION
# ============================================================

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

app.secret_key = "vehicle-classification-secret"

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

# Load pretrained YOLO model
model = YOLO("yolov8n.pt")

# COCO vehicle class IDs
VEHICLE_CLASSES = {
    2: "Car",
    3: "Motorcycle",
    5: "Bus",
    7: "Truck"
}

# Add Van when using a custom model trained for vans.


# ====================== SECTION 3 ============================
# GLOBAL DETECTION STATISTICS
# ============================================================

vehicle_stats = {
    "Car": 0,
    "Bus": 0,
    "Motorcycle": 0,
    "Truck": 0,
    "Van": 0
}

detection_history = []


# ====================== SECTION 4 ============================
# FILE VALIDATION
# ============================================================

def allowed_file(filename):

    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


# ====================== SECTION 5 ============================
# VEHICLE CLASSIFICATION
# ============================================================

def classify_vehicle(class_id, model_name):

    name = str(model_name).lower()

    # Support custom vehicle model labels
    if name in ["car", "bus", "truck", "van", "motorcycle"]:
        return name.title()

    return VEHICLE_CLASSES.get(class_id, "Unknown")


# ====================== SECTION 6 ============================
# IMAGE PROCESSING AND DETECTION
# ============================================================

def detect_vehicles(image):

    global vehicle_stats

    # Run YOLO object detection
    results = model.predict(
        source=image,
        conf=0.35,
        iou=0.45,
        verbose=False
    )

    detections = []
    output = image.copy()

    colors = {
        "Car": (255, 80, 30),
        "Bus": (0, 165, 255),
        "Motorcycle": (0, 255, 0),
        "Truck": (255, 0, 200),
        "Van": (255, 255, 0)
    }

    for result in results:

        for box in result.boxes:

            class_id = int(box.cls[0])
            confidence = float(box.conf[0])

            vehicle_name = classify_vehicle(
                class_id,
                model.names[class_id]
            )

            if vehicle_name == "Unknown":
                continue

            # Extract bounding box coordinates
            x1, y1, x2, y2 = map(
                int, box.xyxy[0].tolist()
            )

            color = colors.get(
                vehicle_name, (255, 255, 255)
            )

            # Draw detection rectangle
            cv2.rectangle(
                output,
                (x1, y1),
                (x2, y2),
                color,
                3
            )

            # Display classification and confidence
            label = (
                f"{vehicle_name} "
                f"{confidence * 100:.1f}%"
            )

            cv2.putText(
                output,
                label,
                (x1, max(y1 - 10, 25)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                color,
                2
            )

            detections.append({
                "vehicle": vehicle_name,
                "confidence": round(
                    confidence * 100, 1
                ),
                "box": [x1, y1, x2, y2]
            })

            vehicle_stats[vehicle_name] += 1

            # Save detection history
            detection_history.insert(0, {
                "time": datetime.now().strftime(
                    "%H:%M:%S"
                ),
                "vehicle": vehicle_name,
                "confidence": round(
                    confidence * 100, 1
                )
            })

    # Keep the latest 20 records
    del detection_history[20:]

    return output, detections


# ====================== SECTION 7 ============================
# IMAGE ENCODING
# ============================================================

def encode_image(image):

    success, buffer = cv2.imencode(
        ".jpg", image
    )

    if not success:
        raise ValueError("Image encoding failed")

    return base64.b64encode(
        buffer
    ).decode("utf-8")


# ====================== SECTION 8 ============================
# HTML, CSS AND JAVASCRIPT FRONTEND
# ============================================================

HTML_PAGE = """

<!DOCTYPE html>
<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>AI Vehicle Classification System</title>

<style>

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: Arial, sans-serif;
    background: #061426;
    color: white;
    padding: 20px;
}

.container {
    max-width: 1200px;
    margin: auto;
}

header {
    background: #0b2442;
    border: 1px solid #159cff;
    border-radius: 15px;
    padding: 25px;
    text-align: center;
    margin-bottom: 20px;
}

header h1 {
    color: #32d9ff;
    font-size: 27px;
}

header p {
    color: #b5c9dc;
    margin-top: 10px;
}

.status {
    color: #4cff83;
    margin-top: 12px;
}

.panel {
    background: #0b203a;
    border: 1px solid #159cff;
    border-radius: 14px;
    padding: 18px;
    margin-bottom: 18px;
}

h2 {
    color: #42d9ff;
    font-size: 19px;
    margin-bottom: 15px;
}

.upload-area {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
    align-items: center;
}

input[type=file] {
    background: #122e4d;
    padding: 12px;
    border-radius: 8px;
    max-width: 100%;
}

button {
    border: none;
    background: #087ee8;
    color: white;
    padding: 13px 22px;
    border-radius: 8px;
    font-weight: bold;
    cursor: pointer;
}

button:hover {
    background: #00b9ff;
}

.scan-btn {
    background: #00a64f;
}

.preview {
    width: 100%;
    max-height: 450px;
    object-fit: contain;
    border-radius: 10px;
    background: #020b16;
    margin-top: 15px;
}

.grid {
    display: grid;
    grid-template-columns:
        repeat(auto-fit, minmax(150px, 1fr));
    gap: 12px;
}

.stat-card {
    background: #102d4d;
    border: 1px solid #168cff;
    border-radius: 12px;
    padding: 20px 10px;
    text-align: center;
}

.stat-card h3 {
    font-size: 15px;
    color: #b7d8f7;
}

.stat-card p {
    font-size: 30px;
    color: #32e1ff;
    font-weight: bold;
    margin-top: 10px;
}

.result-table {
    width: 100%;
    border-collapse: collapse;
}

.result-table th,
.result-table td {
    padding: 12px;
    text-align: left;
    border-bottom: 1px solid #254565;
}

.result-table th {
    color: #36dfff;
}

.badge {
    background: #087e43;
    padding: 5px 10px;
    border-radius: 6px;
}

.progress {
    background: #203d59;
    height: 9px;
    border-radius: 10px;
    overflow: hidden;
    margin-top: 7px;
}

.progress-bar {
    background: #00d8ff;
    height: 100%;
}

.history {
    line-height: 2.4;
    color: #d8e8f5;
}

.empty {
    color: #a4b9ca;
    padding: 15px;
}

@media(max-width:600px) {

    body {
        padding: 10px;
    }

    header h1 {
        font-size: 21px;
    }

    .result-table {
        font-size: 12px;
    }

}

</style>

</head>

<body>

<div class="container">

<!-- SYSTEM HEADER -->

<header>

<h1>🚘 AI-Based Vehicle Type Classification</h1>

<p>Smart Traffic Monitoring and Vehicle Recognition</p>

<div class="status">● SYSTEM ONLINE</div>

</header>


<!-- IMAGE UPLOAD -->

<section class="panel">

<h2>📷 Vehicle Image Detection</h2>

<form action="/detect"
method="POST"
enctype="multipart/form-data">

<div class="upload-area">

<input type="file"
name="image"
id="imageInput"
accept="image/*"
required>

<button class="scan-btn" type="submit">
🔍 Scan Vehicles
</button>

</div>

</form>

<img id="preview"
class="preview"
style="display:none;">

{% if image %}

<img src="data:image/jpeg;base64,{{ image }}"
class="preview">

{% endif %}

</section>


<!-- DETECTION RESULTS -->

<section class="panel">

<h2>📊 Vehicle Statistics</h2>

<div class="grid">

{% for name, count in stats.items() %}

<div class="stat-card">

<h3>{{ name }}s</h3>

<p>{{ count }}</p>

</div>

{% endfor %}

</div>

</section>


<!-- DETECTED VEHICLES -->

<section class="panel">

<h2>🚦 Detection Results</h2>

{% if detections %}

<table class="result-table">

<tr>
<th>Vehicle Type</th>
<th>Confidence</th>
<th>Status</th>
</tr>

{% for item in detections %}

<tr>

<td>{{ item.vehicle }}</td>

<td>{{ item.confidence }}%</td>

<td>
<span class="badge">Detected</span>
</td>

</tr>

{% endfor %}

</table>

{% else %}

<p class="empty">
Upload a vehicle image to begin classification.
</p>

{% endif %}

</section>


<!-- VEHICLE DISTRIBUTION -->

<section class="panel">

<h2>📈 Vehicle Distribution</h2>

{% for name, count in stats.items() %}

<div style="margin-bottom:15px;">

<strong>{{ name }}</strong>

<strong style="float:right;">
{{ count }}
</strong>

<div class="progress">

<div class="progress-bar"
style="width:{{ (count / total * 100) if total else 0 }}%;">
</div>

</div>

</div>

{% endfor %}

<p style="margin-top:15px;">
Total Vehicles Detected: <strong>{{ total }}</strong>
</p>

</section>


<!-- RECENT DETECTION HISTORY -->

<section class="panel">

<h2>🕒 Recent Detection History</h2>

{% if history %}

<table class="result-table">

<tr>
<th>Time</th>
<th>Vehicle</th>
<th>Confidence</th>
</tr>

{% for item in history %}

<tr>

<td>{{ item.time }}</td>

<td>{{ item.vehicle }}</td>

<td>{{ item.confidence }}%</td>

</tr>

{% endfor %}

</table>

{% else %}

<p class="empty">No detection history available.</p>

{% endif %}

</section>


<!-- SYSTEM FOOTER -->

<footer style="text-align:center;
color:#8ca9c1;padding:20px;">

AI Vehicle Classification System
<br><br>
Python | OpenCV | YOLO | Flask | HTML | CSS | JavaScript

</footer>

</div>


<!-- JAVASCRIPT IMAGE PREVIEW -->

<script>

const input = document.getElementById("imageInput");

const preview = document.getElementById("preview");

input.addEventListener("change", function() {

    const file = this.files[0];

    if (file) {

        preview.src = URL.createObjectURL(file);

        preview.style.display = "block";

    }

});

</script>

</body>

</html>

"""


# ====================== SECTION 9 ============================
# DASHBOARD ROUTE
# ============================================================

@app.route("/")

def dashboard():

    total = sum(vehicle_stats.values())

    return render_template_string(
        HTML_PAGE,
        stats=vehicle_stats,
        total=total,
        detections=[],
        history=detection_history,
        image=None
    )


# ====================== SECTION 10 ===========================
# VEHICLE DETECTION ROUTE
# ============================================================

@app.route("/detect", methods=["POST"])

def detect():

    if "image" not in request.files:

        return "No image uploaded", 400

    file = request.files["image"]

    if not file or file.filename == "":
        return "Please select an image", 400

    if not allowed_file(file.filename):
        return "Unsupported image format", 400

    # Read image using OpenCV
    image_bytes = np.frombuffer(
        file.read(), np.uint8
    )

    image = cv2.imdecode(
        image_bytes, cv2.IMREAD_COLOR
    )

    if image is None:
        return "Invalid image file", 400

    # Resize excessively large images
    height, width = image.shape[:2]

    if max(height, width) > 1600:

        scale = 1600 / max(height, width)

        image = cv2.resize(
            image,
            None,
            fx=scale,
            fy=scale
        )

    # Perform vehicle detection
    output, detections = detect_vehicles(image)

    # Encode processed image
    encoded_image = encode_image(output)

    total = sum(vehicle_stats.values())

    return render_template_string(
        HTML_PAGE,
        stats=vehicle_stats,
        total=total,
        detections=detections,
        history=detection_history,
        image=encoded_image
    )


# ====================== SECTION 11 ===========================
# RESET DETECTION STATISTICS
# ============================================================

@app.route("/reset")

def reset():

    global detection_history

    for vehicle in vehicle_stats:
        vehicle_stats[vehicle] = 0

    detection_history.clear()

    return dashboard()


# ====================== SECTION 12 ===========================
# APPLICATION ENTRY POINT
# ============================================================

if __name__ == "__main__":

    print("=" * 55)
    print("AI VEHICLE TYPE CLASSIFICATION SYSTEM")
    print("=" * 55)

    print("System Status: ONLINE")
    print("Dashboard: http://127.0.0.1:5000")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
