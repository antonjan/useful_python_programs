# ============================================================
# PROJECT: AI-BASED FACE MASK DETECTION SYSTEM
# ============================================================
# LANGUAGES: Python, HTML, CSS, JavaScript
# FRAMEWORKS: Flask, TensorFlow
# LIBRARIES: OpenCV, NumPy
#
# PROJECT STRUCTURE:
#
# app.py
# mask_model.h5
#
# Run:
# pip install flask opencv-python tensorflow numpy
# python app.py
#
# Open: http://127.0.0.1:5000
# ============================================================


# ============================================================
# SECTION 1: PYTHON IMPORTS
# ============================================================

import cv2
import numpy as np
import base64
import os

from flask import (
    Flask,
    render_template_string,
    request,
    jsonify
)

from tensorflow.keras.models import load_model


# ============================================================
# SECTION 2: FLASK APPLICATION CONFIGURATION
# ============================================================

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

MODEL_PATH = "mask_model.h5"

# Load the trained face mask detection model.
if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(
        "Place mask_model.h5 in the project directory."
    )

model = load_model(MODEL_PATH)

# OpenCV face detection classifier.
face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades +
    "haarcascade_frontalface_default.xml"
)

if face_cascade.empty():
    raise RuntimeError("Face detection classifier failed to load.")

# Detection configuration.
IMAGE_SIZE = (224, 224)

MASK_THRESHOLD = 0.5

# For a two-output model, index 0 represents MASK
# and index 1 represents NO MASK.
MASK_CLASS_INDEX = 0


# ============================================================
# SECTION 3: IMAGE PREPROCESSING
# ============================================================

def preprocess_face(face):

    face = cv2.cvtColor(
        face,
        cv2.COLOR_BGR2RGB
    )

    face = cv2.resize(
        face,
        IMAGE_SIZE
    )

    face = face.astype("float32") / 255.0

    face = np.expand_dims(
        face,
        axis=0
    )

    return face


# ============================================================
# SECTION 4: FACE MASK CLASSIFICATION
# ============================================================

def classify_mask(face):

    processed = preprocess_face(face)

    prediction = model.predict(
        processed,
        verbose=0
    )[0]

    # Binary sigmoid model.
    if np.asarray(prediction).size == 1:

        probability = float(
            np.asarray(prediction).reshape(-1)[0]
        )

        if probability >= MASK_THRESHOLD:
            label = "MASK"
            confidence = probability * 100

        else:
            label = "NO MASK"
            confidence = (1 - probability) * 100

    # Two-class softmax model.
    else:

        prediction = np.asarray(prediction)

        index = int(np.argmax(prediction))

        label = (
            "MASK"
            if index == MASK_CLASS_INDEX
            else "NO MASK"
        )

        confidence = float(
            prediction[index] * 100
        )

    return label, round(confidence, 2)


# ============================================================
# SECTION 5: FACE DETECTION
# ============================================================

def detect_faces(frame):

    gray = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2GRAY
    )

    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40)
    )

    results = []

    mask_count = 0
    no_mask_count = 0

    for (x, y, w, h) in faces:

        face = frame[
            y:y + h,
            x:x + w
        ]

        if face.size == 0:
            continue

        label, confidence = classify_mask(face)

        if label == "MASK":

            mask_count += 1
            color = (0, 255, 0)

        else:

            no_mask_count += 1
            color = (0, 0, 255)

        # Draw bounding box.
        cv2.rectangle(
            frame,
            (x, y),
            (x + w, y + h),
            color,
            3
        )

        # Display prediction.
        text = f"{label} {confidence:.1f}%"

        cv2.putText(
            frame,
            text,
            (x, max(y - 10, 25)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            color,
            2
        )

        results.append({
            "label": label,
            "confidence": confidence,
            "box": [int(x), int(y), int(w), int(h)]
        })

    return frame, results, mask_count, no_mask_count


# ============================================================
# SECTION 6: FLASK HOME ROUTE
# ============================================================

@app.route("/")
def index():

    return render_template_string(HTML_PAGE)


# ============================================================
# SECTION 7: FACE MASK DETECTION API
# ============================================================

@app.route("/detect", methods=["POST"])
def detect():

    try:

        data = request.get_json()

        if not data or "image" not in data:
            return jsonify({
                "error": "No image received"
            }), 400

        image_data = data["image"].split(",")[-1]

        decoded = base64.b64decode(image_data)

        image_array = np.frombuffer(
            decoded,
            dtype=np.uint8
        )

        frame = cv2.imdecode(
            image_array,
            cv2.IMREAD_COLOR
        )

        if frame is None:
            return jsonify({
                "error": "Invalid image"
            }), 400

        # Perform detection.
        annotated, results, mask_count, no_mask_count = (
            detect_faces(frame)
        )

        total = mask_count + no_mask_count

        # Encode processed image.
        success, buffer = cv2.imencode(
            ".jpg",
            annotated
        )

        if not success:
            return jsonify({
                "error": "Image encoding failed"
            }), 500

        encoded_image = base64.b64encode(
            buffer
        ).decode("utf-8")

        return jsonify({

            "image": encoded_image,

            "detections": results,

            "mask_count": mask_count,

            "no_mask_count": no_mask_count,

            "total": total,

            "status": "Detection Active"

        })

    except Exception as error:

        return jsonify({
            "error": str(error)
        }), 500


# ============================================================
# SECTION 8: HTML FRONTEND
# ============================================================

HTML_PAGE = """

<!DOCTYPE html>

<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>AI Face Mask Detection</title>


<!-- =====================================================
     SECTION 9: CSS STYLING
====================================================== -->

<style>

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {

    font-family: Arial, sans-serif;

    background: #061321;

    color: white;

    min-height: 100vh;

    padding: 20px;

}

.container {

    max-width: 1100px;

    margin: auto;

}

header {

    text-align: center;

    padding: 25px;

    background: #0b2036;

    border: 1px solid #00c8ff;

    border-radius: 15px;

    margin-bottom: 20px;

}

header h1 {

    color: #00e5ff;

    font-size: 28px;

    margin-bottom: 10px;

}

header p {

    color: #b9d4e8;

}

.status {

    background: #102b42;

    padding: 14px;

    border-radius: 10px;

    margin-bottom: 15px;

    display: flex;

    justify-content: space-between;

    align-items: center;

}

.live {

    color: #00ff75;

    font-weight: bold;

}

.camera-panel {

    background: #0b2036;

    border: 1px solid #00c8ff;

    padding: 15px;

    border-radius: 15px;

}

.camera-area {

    width: 100%;

    background: #000;

    border-radius: 12px;

    overflow: hidden;

    text-align: center;

}

canvas {

    display: block;

    width: 100%;

    height: auto;

}

video {

    display: none;

}

.controls {

    display: flex;

    gap: 12px;

    margin-top: 15px;

    flex-wrap: wrap;

}

button {

    flex: 1;

    min-width: 130px;

    padding: 14px;

    border: none;

    border-radius: 9px;

    color: white;

    font-size: 15px;

    font-weight: bold;

    cursor: pointer;

}

.start {

    background: #00a94f;

}

.stop {

    background: #d83245;

}

.reset {

    background: #087fe8;

}

button:hover {

    opacity: 0.85;

}

.dashboard {

    display: grid;

    grid-template-columns: repeat(2, 1fr);

    gap: 15px;

    margin-top: 20px;

}

.card {

    background: #102b42;

    border: 1px solid #247b9e;

    border-radius: 12px;

    padding: 20px;

    text-align: center;

}

.card h3 {

    font-size: 15px;

    color: #c7e4f7;

    margin-bottom: 12px;

}

.card .number {

    font-size: 35px;

    font-weight: bold;

}

.green {

    color: #00ff75;

}

.red {

    color: #ff4757;

}

.cyan {

    color: #00d9ff;

}

.results {

    background: #102b42;

    border-radius: 12px;

    padding: 20px;

    margin-top: 20px;

}

.results h2 {

    color: #00d9ff;

    margin-bottom: 15px;

}

.result-item {

    padding: 12px;

    border-bottom: 1px solid #284b64;

    display: flex;

    justify-content: space-between;

    gap: 10px;

}

footer {

    text-align: center;

    padding: 25px;

    color: #8daec4;

    font-size: 13px;

}

@media(max-width: 600px) {

    .dashboard {
        grid-template-columns: 1fr;
    }

    header h1 {
        font-size: 21px;
    }

}

</style>

</head>


<body>

<div class="container">


<!-- =====================================================
     SECTION 10: HTML DASHBOARD HEADER
====================================================== -->

<header>

    <h1>AI Face Mask Detection</h1>

    <p>
        Intelligent Real-Time Face Mask Recognition System
    </p>

</header>


<!-- =====================================================
     SECTION 11: LIVE DETECTION STATUS
====================================================== -->

<div class="status">

    <span class="live" id="status">
        ● SYSTEM READY
    </span>

    <span id="cameraStatus">
        Camera: OFF
    </span>

</div>


<!-- =====================================================
     SECTION 12: CAMERA DISPLAY
====================================================== -->

<div class="camera-panel">

    <h3 style="margin-bottom:12px">
        Live Camera Feed
    </h3>

    <div class="camera-area">

        <video id="video"
        autoplay
        playsinline></video>

        <canvas id="canvas"></canvas>

    </div>


    <div class="controls">

        <button class="start"
        onclick="startCamera()">

            Start Detection

        </button>

        <button class="stop"
        onclick="stopCamera()">

            Stop Detection

        </button>

        <button class="reset"
        onclick="resetDashboard()">

            Reset

        </button>

    </div>

</div>


<!-- =====================================================
     SECTION 13: DETECTION STATISTICS
====================================================== -->

<div class="dashboard">

    <div class="card">

        <h3>MASK DETECTED</h3>

        <div class="number green"
        id="maskCount">0</div>

    </div>


    <div class="card">

        <h3>NO MASK DETECTED</h3>

        <div class="number red"
        id="noMaskCount">0</div>

    </div>


    <div class="card">

        <h3>TOTAL FACES</h3>

        <div class="number cyan"
        id="totalCount">0</div>

    </div>


    <div class="card">

        <h3>DETECTION STATUS</h3>

        <div class="number green"
        style="font-size:20px"
        id="detectionStatus">

            READY

        </div>

    </div>

</div>


<!-- =====================================================
     SECTION 14: RECOGNITION RESULTS
====================================================== -->

<div class="results">

    <h2>Recognition Results</h2>

    <div id="resultsList">

        <p>No detection results yet.</p>

    </div>

</div>


<footer>

    AI-Based Face Mask Detection System

    <br><br>

    Powered by Python | OpenCV | TensorFlow | Flask

</footer>


</div>


<!-- =====================================================
     SECTION 15: JAVASCRIPT CAMERA AND DETECTION
====================================================== -->

<script>

const video = document.getElementById("video");

const canvas = document.getElementById("canvas");

const ctx = canvas.getContext("2d");

let cameraStream = null;

let running = false;

let processing = false;

let timer = null;


// ------------------------------------------------------
// START CAMERA
// ------------------------------------------------------

async function startCamera() {

    if (running) return;

    try {

        cameraStream = await navigator.mediaDevices.getUserMedia({

            video: {
                width: { ideal: 640 },
                height: { ideal: 480 }
            },

            audio: false

        });

        video.srcObject = cameraStream;

        await video.play();

        canvas.width = video.videoWidth;

        canvas.height = video.videoHeight;

        running = true;

        document.getElementById("status").innerText =
            "● DETECTION ACTIVE";

        document.getElementById("cameraStatus").innerText =
            "Camera: ON";

        document.getElementById("detectionStatus").innerText =
            "ACTIVE";

        processFrame();

    }

    catch (error) {

        alert(
            "Unable to access camera. Please allow camera permission."
        );

        console.error(error);

    }

}


// ------------------------------------------------------
// PROCESS CAMERA FRAME
// ------------------------------------------------------

async function processFrame() {

    if (!running || processing) return;

    if (video.readyState < 2) {

        timer = setTimeout(processFrame, 300);

        return;

    }

    processing = true;

    try {

        ctx.drawImage(
            video,
            0,
            0,
            canvas.width,
            canvas.height
        );

        const image = canvas.toDataURL("image/jpeg", 0.75);

        const response = await fetch("/detect", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                image: image
            })

        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Detection failed");
        }

        // Display annotated image.
        const resultImage = new Image();

        resultImage.onload = function() {

            if (running) {

                ctx.drawImage(
                    resultImage,
                    0,
                    0,
                    canvas.width,
                    canvas.height
                );

            }

        };

        resultImage.src =
            "data:image/jpeg;base64," + data.image;


        // Update dashboard.
        document.getElementById("maskCount").innerText =
            data.mask_count;

        document.getElementById("noMaskCount").innerText =
            data.no_mask_count;

        document.getElementById("totalCount").innerText =
            data.total;


        // Update recognition results.
        updateResults(data.detections);

    }

    catch (error) {

        console.error(error);

        document.getElementById("status").innerText =
            "● DETECTION ERROR";

    }

    finally {

        processing = false;

        if (running) {

            timer = setTimeout(
                processFrame,
                300
            );

        }

    }

}


// ------------------------------------------------------
// DISPLAY DETECTION RESULTS
// ------------------------------------------------------

function updateResults(detections) {

    const list = document.getElementById("resultsList");

    list.innerHTML = "";

    if (detections.length === 0) {

        list.innerHTML =
            "<p>No faces detected.</p>";

        return;

    }

    detections.forEach((item, index) => {

        const row = document.createElement("div");

        row.className = "result-item";

        const label = document.createElement("span");

        label.innerText =
            "Face " + (index + 1) + ": " + item.label;

        label.style.color =
            item.label === "MASK"
            ? "#00ff75"
            : "#ff4757";

        const confidence = document.createElement("strong");

        confidence.innerText =
            item.confidence.toFixed(1) + "%";

        row.appendChild(label);

        row.appendChild(confidence);

        list.appendChild(row);

    });

}


// ------------------------------------------------------
// STOP CAMERA
// ------------------------------------------------------

function stopCamera() {

    running = false;

    clearTimeout(timer);

    if (cameraStream) {

        cameraStream.getTracks().forEach(track => {
            track.stop();
        });

        cameraStream = null;

    }

    video.srcObject = null;

    ctx.clearRect(
        0,
        0,
        canvas.width,
        canvas.height
    );

    document.getElementById("status").innerText =
        "● SYSTEM STOPPED";

    document.getElementById("cameraStatus").innerText =
        "Camera: OFF";

    document.getElementById("detectionStatus").innerText =
        "STOPPED";

}


// ------------------------------------------------------
// RESET DASHBOARD
// ------------------------------------------------------

function resetDashboard() {

    document.getElementById("maskCount").innerText = "0";

    document.getElementById("noMaskCount").innerText = "0";

    document.getElementById("totalCount").innerText = "0";

    document.getElementById("resultsList").innerHTML =
        "<p>No detection results yet.</p>";

}


// ------------------------------------------------------
// CLEAN UP CAMERA WHEN PAGE CLOSES
// ------------------------------------------------------

window.addEventListener("beforeunload", function() {

    stopCamera();

});

</script>

</body>

</html>
"""


# ============================================================
# SECTION 16: START FLASK SERVER
# ============================================================

if __name__ == "__main__":

    print("=" * 55)

    print("AI FACE MASK DETECTION SYSTEM")

    print("=" * 55)

    print("Server: http://127.0.0.1:5000")

    print("Camera detection system ready.")

    print("=" * 55)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
