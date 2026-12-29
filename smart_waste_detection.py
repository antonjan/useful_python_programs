# ============================================================
# SMART WASTE DETECTION AND CLASSIFICATION SYSTEM
# Python + YOLO + OpenCV + Flask + SQLite + HTML + CSS + JS
# ============================================================

import os
import cv2
import sqlite3
import uuid
from datetime import datetime
from collections import Counter

from flask import (
    Flask, request, jsonify,
    render_template_string, url_for
)
from werkzeug.utils import secure_filename
from ultralytics import YOLO


# ====================== CONFIGURATION ========================

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

UPLOAD_FOLDER = "static/uploads"
RESULT_FOLDER = "static/results"
DATABASE = "waste_history.db"
MODEL_PATH = "waste_yolo.pt"

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULT_FOLDER, exist_ok=True)

CATEGORIES = [
    "Plastic",
    "Paper",
    "Metal",
    "Glass",
    "Organic",
    "Other"
]

CATEGORY_COLORS = {
    "Plastic": (0, 255, 0),
    "Paper": (0, 165, 255),
    "Metal": (200, 200, 200),
    "Glass": (255, 0, 255),
    "Organic": (0, 255, 255),
    "Other": (150, 150, 150)
}

# Load the custom-trained YOLO model.
# The model must contain the waste detection classes.
model = YOLO(MODEL_PATH)


# ====================== DATABASE =============================

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            result_image TEXT,
            category TEXT,
            confidence REAL,
            created_at TEXT
        )
    """)

    conn.commit()
    conn.close()


def save_history(filename, result_image, detections):
    conn = get_db()

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for item in detections:
        conn.execute("""
            INSERT INTO history
            (filename, result_image, category, confidence, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            filename,
            result_image,
            item["category"],
            item["confidence"],
            now
        ))

    conn.commit()
    conn.close()


def get_history(limit=20):
    conn = get_db()

    rows = conn.execute("""
        SELECT * FROM history
        ORDER BY id DESC
        LIMIT ?
    """, (limit,)).fetchall()

    conn.close()

    return [dict(row) for row in rows]


def get_statistics():
    conn = get_db()

    rows = conn.execute("""
        SELECT category, COUNT(*) AS total
        FROM history
        GROUP BY category
    """).fetchall()

    conn.close()

    stats = {category: 0 for category in CATEGORIES}

    for row in rows:
        if row["category"] in stats:
            stats[row["category"]] = row["total"]

    return stats


# ====================== IMAGE UTILITIES ======================

def allowed_file(filename):
    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def normalize_category(label):
    """Map model labels to the dashboard categories."""

    label = str(label).strip().lower()

    aliases = {
        "plastic": "Plastic",
        "plastic bottle": "Plastic",
        "paper": "Paper",
        "cardboard": "Paper",
        "metal": "Metal",
        "aluminium": "Metal",
        "aluminum": "Metal",
        "can": "Metal",
        "glass": "Glass",
        "glass bottle": "Glass",
        "organic": "Organic",
        "food": "Organic",
        "banana": "Organic",
        "leaves": "Organic",
        "other": "Other"
    }

    return aliases.get(label, "Other")


# ====================== AI DETECTION ==========================

def detect_waste(image_path):
    """
    Detect multiple waste objects using the custom YOLO model.
    Returns annotated image and a list of detections.
    """

    image = cv2.imread(image_path)

    if image is None:
        raise ValueError("The uploaded image could not be read.")

    results = model.predict(
        source=image,
        conf=0.25,
        iou=0.45,
        verbose=False
    )

    result = results[0]
    detections = []

    for box in result.boxes:

        class_id = int(box.cls[0])
        confidence = float(box.conf[0])

        raw_label = model.names[class_id]
        category = normalize_category(raw_label)

        x1, y1, x2, y2 = map(
            int, box.xyxy[0].tolist()
        )

        detections.append({
            "category": category,
            "original_label": str(raw_label),
            "confidence": round(confidence * 100, 2),
            "box": [x1, y1, x2, y2]
        })

    # Draw bounding boxes and labels.
    annotated = image.copy()

    for item in detections:

        x1, y1, x2, y2 = item["box"]
        category = item["category"]
        confidence = item["confidence"]

        color = CATEGORY_COLORS[category]

        cv2.rectangle(
            annotated,
            (x1, y1),
            (x2, y2),
            color,
            3
        )

        label = f"{category} {confidence:.1f}%"

        cv2.rectangle(
            annotated,
            (x1, max(0, y1 - 30)),
            (x1 + 190, y1),
            color,
            -1
        )

        cv2.putText(
            annotated,
            label,
            (x1 + 5, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 0, 0),
            2
        )

    output_name = f"{uuid.uuid4().hex}.jpg"

    output_path = os.path.join(
        RESULT_FOLDER,
        output_name
    )

    cv2.imwrite(output_path, annotated)

    return output_name, detections


# ====================== FLASK API =============================

@app.route("/classify", methods=["POST"])
def classify():

    if "image" not in request.files:
        return jsonify({
            "success": False,
            "error": "No image was uploaded."
        }), 400

    file = request.files["image"]

    if file.filename == "":
        return jsonify({
            "success": False,
            "error": "Please select an image."
        }), 400

    if not allowed_file(file.filename):
        return jsonify({
            "success": False,
            "error": "Unsupported image format."
        }), 400

    original_name = secure_filename(file.filename)

    filename = f"{uuid.uuid4().hex}_{original_name}"

    image_path = os.path.join(
        UPLOAD_FOLDER,
        filename
    )

    file.save(image_path)

    try:

        result_name, detections = detect_waste(image_path)

        save_history(
            filename,
            result_name,
            detections
        )

        counts = Counter(
            item["category"] for item in detections
        )

        return jsonify({
            "success": True,
            "original": url_for(
                "static",
                filename=f"uploads/{filename}"
            ),
            "result": url_for(
                "static",
                filename=f"results/{result_name}"
            ),
            "total": len(detections),
            "detections": detections,
            "counts": dict(counts),
            "statistics": get_statistics()
        })

    except Exception as error:

        app.logger.exception("Detection failed")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 500


# ====================== HISTORY API ===========================

@app.route("/history")
def history_api():

    return jsonify({
        "history": get_history()
    })


@app.route("/statistics")
def statistics_api():

    return jsonify({
        "statistics": get_statistics()
    })


# ====================== DASHBOARD =============================

DASHBOARD = r"""
<!DOCTYPE html>
<html lang="en">

<head>
<meta charset="UTF-8">
<meta name="viewport"
      content="width=device-width, initial-scale=1.0">

<title>Smart Waste AI Dashboard</title>

<style>

* {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
}

body {
    font-family: Arial, sans-serif;
    background: #03180f;
    color: white;
    padding: 18px;
}

.container {
    max-width: 1200px;
    margin: auto;
}

.header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 18px;
    border: 1px solid #13e878;
    border-radius: 15px;
    background: #062b1b;
    margin-bottom: 18px;
}

.brand {
    display: flex;
    align-items: center;
    gap: 12px;
}

.brand-icon {
    font-size: 32px;
}

.brand h2 {
    color: #39f58b;
    font-size: 20px;
}

.status {
    color: #38ff84;
    font-weight: bold;
}

.dot {
    display: inline-block;
    width: 11px;
    height: 11px;
    border-radius: 50%;
    background: #22ff73;
    margin-right: 7px;
}

.card {
    background: #06271c;
    border: 1px solid #087d4a;
    border-radius: 15px;
    padding: 17px;
    margin-bottom: 18px;
}

.card h3 {
    margin-bottom: 15px;
    color: #53f99c;
}

.upload-area {
    border: 2px dashed #16c96c;
    border-radius: 13px;
    padding: 25px;
    text-align: center;
}

.upload-area input {
    display: none;
}

.upload-btn {
    display: inline-block;
    background: #12a957;
    padding: 13px 24px;
    border-radius: 9px;
    margin-top: 15px;
    cursor: pointer;
    font-weight: bold;
}

.upload-btn:hover {
    background: #19d873;
}

.analyze-btn {
    border: none;
    background: #19cf6d;
    color: #032014;
    padding: 13px 25px;
    border-radius: 9px;
    margin-top: 15px;
    cursor: pointer;
    font-size: 15px;
    font-weight: bold;
}

.analyze-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
}

.preview-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 15px;
    margin-top: 18px;
}

.preview-box {
    background: #03180f;
    padding: 12px;
    border-radius: 12px;
    border: 1px solid #12643f;
}

.preview-box h4 {
    margin-bottom: 10px;
    color: #4cf79b;
}

.preview-box img {
    width: 100%;
    max-height: 340px;
    object-fit: contain;
    border-radius: 8px;
    display: none;
}

.stats-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
}

.stat {
    background: #041c13;
    border: 1px solid #087c48;
    border-radius: 12px;
    padding: 18px;
    text-align: center;
}

.stat .number {
    font-size: 30px;
    font-weight: bold;
    color: #44f58f;
    margin-top: 8px;
}

.category-list {
    display: grid;
    gap: 13px;
}

.category-row {
    display: grid;
    grid-template-columns: 105px 1fr 55px;
    align-items: center;
    gap: 10px;
}

.progress {
    height: 13px;
    background: #163c30;
    border-radius: 20px;
    overflow: hidden;
}

.progress-fill {
    height: 100%;
    width: 0%;
    border-radius: 20px;
    background: #19e879;
    transition: width 0.4s;
}

.result-list {
    display: grid;
    gap: 9px;
}

.result-item {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    padding: 12px;
    border-bottom: 1px solid #18583b;
    background: #041c13;
    border-radius: 8px;
}

.result-item strong {
    color: #4dfb99;
}

.history-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 14px;
}

.history-table th,
.history-table td {
    border-bottom: 1px solid #175a3a;
    padding: 12px 8px;
    text-align: left;
}

.history-table th {
    color: #50f79b;
}

.history-table img {
    width: 55px;
    height: 45px;
    object-fit: cover;
    border-radius: 5px;
}

.message {
    margin-top: 14px;
    padding: 12px;
    border-radius: 8px;
    display: none;
}

.error {
    background: #571a1a;
    color: #ffb0b0;
}

.success {
    background: #064e2d;
    color: #8affb6;
}

.footer {
    text-align: center;
    padding: 15px;
    color: #8dbba1;
    font-size: 13px;
}

@media(max-width:700px) {

    body {
        padding: 9px;
    }

    .preview-grid {
        grid-template-columns: 1fr;
    }

    .stats-grid {
        grid-template-columns: repeat(2, 1fr);
    }

    .category-row {
        grid-template-columns: 80px 1fr 40px;
        font-size: 13px;
    }

    .history-table {
        font-size: 11px;
    }

    .history-table th,
    .history-table td {
        padding: 8px 4px;
    }
}

</style>
</head>

<body>

<div class="container">

    <header class="header">

        <div class="brand">
            <div class="brand-icon">♻️</div>

            <div>
                <h2>SMART WASTE AI</h2>
                <small>Detection and Classification</small>
            </div>
        </div>

        <div class="status">
            <span class="dot"></span> SYSTEM ONLINE
        </div>

    </header>


    <!-- IMAGE UPLOAD -->

    <section class="card">

        <h3>📷 Upload Waste Image</h3>

        <div class="upload-area">

            <p>Select an image containing waste objects.</p>

            <label class="upload-btn" for="imageInput">
                Choose Image
            </label>

            <input
                type="file"
                id="imageInput"
                accept="image/*"
            >

            <br>

            <button
                class="analyze-btn"
                id="analyzeBtn"
                disabled
                onclick="analyzeImage()">

                Analyze Waste

            </button>

            <div id="message" class="message"></div>

        </div>

        <div class="preview-grid">

            <div class="preview-box">

                <h4>Original Image</h4>

                <img id="originalPreview">

            </div>

            <div class="preview-box">

                <h4>AI Detection Result</h4>

                <img id="resultPreview">

            </div>

        </div>

    </section>


    <!-- SUMMARY -->

    <section class="card">

        <h3>📊 Detection Summary</h3>

        <div class="stats-grid">

            <div class="stat">
                <div>Total Detected</div>
                <div class="number" id="totalDetected">0</div>
            </div>

            <div class="stat">
                <div>Categories Found</div>
                <div class="number" id="categoriesFound">0</div>
            </div>

            <div class="stat">
                <div>Plastic</div>
                <div class="number" id="plasticCount">0</div>
            </div>

            <div class="stat">
                <div>Paper</div>
                <div class="number" id="paperCount">0</div>
            </div>

            <div class="stat">
                <div>Metal</div>
                <div class="number" id="metalCount">0</div>
            </div>

            <div class="stat">
                <div>Glass</div>
                <div class="number" id="glassCount">0</div>
            </div>

        </div>

    </section>


    <!-- DISTRIBUTION -->

    <section class="card">

        <h3>♻️ Waste Category Distribution</h3>

        <div class="category-list" id="distribution">

        </div>

    </section>


    <!-- CURRENT RESULTS -->

    <section class="card">

        <h3>🔍 Detection Results</h3>

        <div class="result-list" id="resultsList">

            <p>No detections yet.</p>

        </div>

    </section>


    <!-- HISTORY -->

    <section class="card">

        <h3>🕒 Classification History</h3>

        <div style="overflow-x:auto;">

            <table class="history-table">

                <thead>
                    <tr>
                        <th>Image</th>
                        <th>Category</th>
                        <th>Confidence</th>
                        <th>Date</th>
                    </tr>
                </thead>

                <tbody id="historyBody">

                    <tr>
                        <td colspan="4">No history available.</td>
                    </tr>

                </tbody>

            </table>

        </div>

    </section>


    <footer class="footer">
        Smart Waste Detection System | AI Powered Recycling
    </footer>

</div>


<script>

const input = document.getElementById("imageInput");
const analyzeBtn = document.getElementById("analyzeBtn");

let selectedFile = null;

const categories = [
    "Plastic",
    "Paper",
    "Metal",
    "Glass",
    "Organic",
    "Other"
];

input.addEventListener("change", function() {

    selectedFile = this.files[0];

    if (!selectedFile) {
        analyzeBtn.disabled = true;
        return;
    }

    const imageURL = URL.createObjectURL(selectedFile);

    const preview = document.getElementById("originalPreview");

    preview.src = imageURL;
    preview.style.display = "block";

    document.getElementById("resultPreview").style.display = "none";

    analyzeBtn.disabled = false;

    showMessage("Image selected successfully.", "success");

});


function showMessage(text, type) {

    const box = document.getElementById("message");

    box.textContent = text;
    box.className = "message " + type;
    box.style.display = "block";

}


async function analyzeImage() {

    if (!selectedFile) return;

    const formData = new FormData();

    formData.append("image", selectedFile);

    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "Analyzing...";

    showMessage("AI is analyzing your image...", "success");

    try {

        const response = await fetch("/classify", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.error || "Detection failed.");
        }

        // Display annotated image.

        const resultImage = document.getElementById("resultPreview");

        resultImage.src = data.result + "?t=" + Date.now();
        resultImage.style.display = "block";

        // Display total detections.

        document.getElementById("totalDetected").textContent =
            data.total;

        const counts = data.counts || {};

        const found = Object.keys(counts).length;

        document.getElementById("categoriesFound").textContent =
            found;

        document.getElementById("plasticCount").textContent =
            counts.Plastic || 0;

        document.getElementById("paperCount").textContent =
            counts.Paper || 0;

        document.getElementById("metalCount").textContent =
            counts.Metal || 0;

        document.getElementById("glassCount").textContent =
            counts.Glass || 0;

        // Display detections.

        const resultList = document.getElementById("resultsList");

        resultList.innerHTML = "";

        if (data.detections.length === 0) {

            resultList.innerHTML =
                "<p>No waste objects detected.</p>";

        } else {

            data.detections.forEach(item => {

                const row = document.createElement("div");

                row.className = "result-item";

                const name = document.createElement("strong");
                name.textContent = item.category;

                const confidence = document.createElement("span");
                confidence.textContent =
                    item.confidence.toFixed(1) + "% confidence";

                row.appendChild(name);
                row.appendChild(confidence);

                resultList.appendChild(row);

            });

        }

        updateDistribution(data.statistics || {});
        loadHistory();

        showMessage(
            "Detection completed successfully!",
            "success"
        );

    } catch (error) {

        showMessage(error.message, "error");

    } finally {

        analyzeBtn.disabled = false;
        analyzeBtn.textContent = "Analyze Waste";

    }

}


function updateDistribution(stats) {

    const container = document.getElementById("distribution");

    container.innerHTML = "";
