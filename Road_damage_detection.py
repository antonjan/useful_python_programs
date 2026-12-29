# ================================================================
# PROJECT:
# AI-BASED ROAD DAMAGE DETECTION AND MONITORING SYSTEM
#
# TECHNOLOGIES:
# Python | OpenCV | NumPy | Flask | SQLite
# HTML | CSS | JavaScript | Chart.js
#
# MAIN FILE: app.py
# ================================================================


# ================================================================
# PART 1: IMPORT LIBRARIES
# ================================================================

import os
import cv2
import uuid
import sqlite3
import numpy as np

from datetime import datetime
from werkzeug.utils import secure_filename

from flask import (
    Flask,
    request,
    redirect,
    url_for,
    jsonify,
    render_template_string,
    flash
)


# ================================================================
# PART 2: APPLICATION CONFIGURATION
# ================================================================

app = Flask(__name__)

app.secret_key = "change-this-development-secret"

BASE_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

UPLOAD_FOLDER = os.path.join(
    BASE_DIR,
    "static",
    "uploads"
)

RESULT_FOLDER = os.path.join(
    BASE_DIR,
    "static",
    "results"
)

DATABASE = os.path.join(
    BASE_DIR,
    "road_damage.db"
)

ALLOWED_EXTENSIONS = {
    "jpg",
    "jpeg",
    "png",
    "webp"
}

MAX_FILE_SIZE = 10 * 1024 * 1024

app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE

os.makedirs(
    UPLOAD_FOLDER,
    exist_ok=True
)

os.makedirs(
    RESULT_FOLDER,
    exist_ok=True
)


# ================================================================
# PART 3: DATABASE CONNECTION
# ================================================================

def get_db():

    connection = sqlite3.connect(
        DATABASE,
        timeout=10
    )

    connection.row_factory = sqlite3.Row

    return connection


# ================================================================
# PART 4: CREATE DATABASE TABLES
# ================================================================

def initialize_database():

    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS detections (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            original_image TEXT NOT NULL,

            result_image TEXT NOT NULL,

            potholes INTEGER NOT NULL,

            cracks INTEGER NOT NULL,

            condition TEXT NOT NULL,

            damage_percentage REAL NOT NULL,

            detected_at TEXT NOT NULL

        )
    """)

    connection.commit()

    connection.close()


# ================================================================
# PART 5: VALIDATE IMAGE FILES
# ================================================================

def allowed_file(filename):

    return (

        "." in filename

        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS

    )


# ================================================================
# PART 6: IMAGE PREPROCESSING
# ================================================================

def preprocess_image(image):

    # Convert image to grayscale.

    gray = cv2.cvtColor(
        image,
        cv2.COLOR_BGR2GRAY
    )

    # Improve contrast.

    clahe = cv2.createCLAHE(

        clipLimit=2.0,

        tileGridSize=(8, 8)

    )

    enhanced = clahe.apply(gray)

    # Reduce noise.

    blurred = cv2.GaussianBlur(

        enhanced,

        (5, 5),

        0

    )

    return gray, enhanced, blurred


# ================================================================
# PART 7: FIND POTHOLE CANDIDATES
# ================================================================

def detect_potholes(gray, blurred):

    height, width = gray.shape

    image_area = height * width

    # Detect relatively dark regions.

    kernel = cv2.getStructuringElement(

        cv2.MORPH_ELLIPSE,

        (21, 21)

    )

    blackhat = cv2.morphologyEx(

        blurred,

        cv2.MORPH_BLACKHAT,

        kernel

    )

    # Threshold dark regions.

    _, mask = cv2.threshold(

        blackhat,

        18,

        255,

        cv2.THRESH_BINARY

    )

    # Remove small noise.

    cleanup_kernel = np.ones(
        (5, 5),
        np.uint8
    )

    mask = cv2.morphologyEx(

        mask,

        cv2.MORPH_CLOSE,

        cleanup_kernel

    )

    contours, _ = cv2.findContours(

        mask,

        cv2.RETR_EXTERNAL,

        cv2.CHAIN_APPROX_SIMPLE

    )

    potholes = []

    for contour in contours:

        area = cv2.contourArea(
            contour
        )

        x, y, w, h = cv2.boundingRect(
            contour
        )

        # Reject very small or very large regions.

        if area < image_area * 0.0005:
            continue

        if area > image_area * 0.12:
            continue

        if w < 12 or h < 12:
            continue

        aspect_ratio = w / float(h)

        if aspect_ratio < 0.35 or aspect_ratio > 3.0:
            continue

        # A candidate must contain enough dark pixels.

        region = gray[y:y+h, x:x+w]

        if region.size == 0:
            continue

        darkness = np.mean(region)

        if darkness > 145:
            continue

        potholes.append({

            "box": (x, y, x+w, y+h),

            "area": float(area),

            "type": "Pothole"

        })

    return potholes


# ================================================================
# PART 8: FIND CRACK CANDIDATES
# ================================================================

def detect_cracks(gray, blurred):

    height, width = gray.shape

    image_area = height * width

    # Detect dark lines against the road surface.

    kernel = cv2.getStructuringElement(

        cv2.MORPH_RECT,

        (15, 15)

    )

    blackhat = cv2.morphologyEx(

        blurred,

        cv2.MORPH_BLACKHAT,

        kernel

    )

    # Threshold possible crack lines.

    _, mask = cv2.threshold(

        blackhat,

        12,

        255,

        cv2.THRESH_BINARY

    )

    # Remove isolated noise.

    mask = cv2.morphologyEx(

        mask,

        cv2.MORPH_OPEN,

        np.ones((3, 3), np.uint8)

    )

    # Connect nearby crack segments.

    mask = cv2.morphologyEx(

        mask,

        cv2.MORPH_CLOSE,

        np.ones((3, 3), np.uint8)

    )

    contours, _ = cv2.findContours(

        mask,

        cv2.RETR_EXTERNAL,

        cv2.CHAIN_APPROX_SIMPLE

    )

    cracks = []

    for contour in contours:

        area = cv2.contourArea(
            contour
        )

        x, y, w, h = cv2.boundingRect(
            contour
        )

        if area < 8:
            continue

        if area > image_area * 0.015:
            continue

        if w < 12 and h < 12:
            continue

        # Crack-like regions are generally elongated.

        aspect_ratio = max(w, h) / max(
            min(w, h),
            1
        )

        if aspect_ratio < 2.0:
            continue

        cracks.append({

            "box": (x, y, x+w, y+h),

            "area": float(area),

            "type": "Crack"

        })

    return cracks


# ================================================================
# PART 9: REMOVE OVERLAPPING DETECTIONS
# ================================================================

def intersection_over_union(box_a, box_b):

    ax1, ay1, ax2, ay2 = box_a

    bx1, by1, bx2, by2 = box_b

    x1 = max(ax1, bx1)

    y1 = max(ay1, by1)

    x2 = min(ax2, bx2)

    y2 = min(ay2, by2)

    intersection = max(0, x2-x1) * max(0, y2-y1)

    area_a = (
        (ax2-ax1) *
        (ay2-ay1)
    )

    area_b = (
        (bx2-bx1) *
        (by2-by1)
    )

    union = area_a + area_b - intersection

    if union == 0:
        return 0

    return intersection / union


def remove_duplicate_boxes(detections):

    selected = []

    for detection in sorted(

        detections,

        key=lambda item: item["area"],

        reverse=True

    ):

        duplicate = False

        for existing in selected:

            if existing["type"] != detection["type"]:
                continue

            overlap = intersection_over_union(

                existing["box"],

                detection["box"]

            )

            if overlap > 0.55:

                duplicate = True

                break

        if not duplicate:

            selected.append(detection)

    return selected


# ================================================================
# PART 10: ROAD DAMAGE ANALYSIS
# ================================================================

def detect_road_damage(image):

    gray, enhanced, blurred = preprocess_image(
        image
    )

    # Detect potential potholes.

    potholes = detect_potholes(
        gray,
        blurred
    )

    # Detect potential cracks.

    cracks = detect_cracks(
        gray,
        blurred
    )

    # Remove repeated detections.

    potholes = remove_duplicate_boxes(
        potholes
    )

    cracks = remove_duplicate_boxes(
        cracks
    )

    return potholes, cracks


# ================================================================
# PART 11: ASSESS ROAD CONDITION
# ================================================================

def assess_road_condition(
    image,
    potholes,
    cracks
):

    height, width = image.shape[:2]

    total_area = height * width

    pothole_area = sum(
        item["area"]
        for item in potholes
    )

    crack_area = sum(
        item["area"]
        for item in cracks
    )

    damage_percentage = (

        (pothole_area + crack_area)

        / total_area

    ) * 100

    pothole_count = len(potholes)

    crack_count = len(cracks)

    # Heuristic assessment, not a road-engineering grade.

    score = (

        pothole_count * 3

        + crack_count * 1.2

        + damage_percentage * 0.8

    )

    if score >= 18:

        condition = "Poor"

    elif score >= 7:

        condition = "Moderate"

    else:

        condition = "Good"

    return {

        "condition": condition,

        "damage_percentage": round(
            damage_percentage,
            2
        ),

        "score": round(
            score,
            2
        )

    }


# ================================================================
# PART 12: DRAW DETECTION BOXES
# ================================================================

def draw_detections(
    image,
    potholes,
    cracks
):

    output = image.copy()

    # Draw potholes in red.

    for item in potholes:

        x1, y1, x2, y2 = item["box"]

        cv2.rectangle(

            output,

            (x1, y1),

            (x2, y2),

            (0, 0, 255),

            3

        )

        cv2.rectangle(

            output,

            (x1, max(0, y1-30)),

            (x1+115, y1),

            (0, 0, 255),

            -1

        )

        cv2.putText(

            output,

            "POTHOLE",

            (x1+5, max(20, y1-9)),

            cv2.FONT_HERSHEY_SIMPLEX,

            0.55,

            (255, 255, 255),

            2

        )

    # Draw cracks in yellow.

    for item in cracks:

        x1, y1, x2, y2 = item["box"]

        cv2.rectangle(

            output,

            (x1, y1),

            (x2, y2),

            (0, 215, 255),

            2

        )

        cv2.rectangle(

            output,

            (x1, max(0, y1-28)),

            (x1+85, y1),

            (0, 215, 255),

            -1

        )

        cv2.putText(

            output,

            "CRACK",

            (x1+5, max(18, y1-8)),

            cv2.FONT_HERSHEY_SIMPLEX,

            0.5,

            (0, 0, 0),

            2

        )

    return output


# ================================================================
# PART 13: SAVE DETECTION RESULTS
# ================================================================

def save_detection_record(

    original_filename,

    result_filename,

    pothole_count,

    crack_count,

    condition,

    damage_percentage

):

    connection = get_db()

    connection.execute("""

        INSERT INTO detections (

            original_image,

            result_image,

            potholes,

            cracks,

            condition,

            damage_percentage,

            detected_at

        )

        VALUES (?, ?, ?, ?, ?, ?, ?)

    """, (

        original_filename,

        result_filename,

        pothole_count,

        crack_count,

        condition,

        damage_percentage,

        datetime.now().isoformat()

    ))

    connection.commit()

    connection.close()


# ================================================================
# PART 14: DASHBOARD HTML
# ================================================================

DASHBOARD_HTML = r"""

<!DOCTYPE html>

<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1.0">

<title>AI Road Damage Detection</title>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

<style>

/* ============================================================
   GENERAL DESIGN
============================================================ */

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
    font-family: Arial, sans-serif;
}

body {
    background: #080d13;
    color: #ffffff;
}

.container {
    max-width: 1450px;
    margin: auto;
    padding: 18px;
}

.navbar {
    background: #111923;
    border-bottom: 2px solid #e9a51b;
    padding: 17px 4%;
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.logo {
    font-size: 21px;
    font-weight: bold;
}

.status {
    display: flex;
    align-items: center;
    gap: 10px;
    color: #20e58b;
    font-size: 13px;
}

.status-dot {
    height: 12px;
    width: 12px;
    border-radius: 50%;
    background: #20e58b;
}

.page-heading {
    margin: 18px 0;
}

.page-heading h1 {
    font-size: 23px;
    margin-bottom: 6px;
}

.page-heading p {
    font-size: 13px;
    color: #a7b4c5;
}


/* ============================================================
   PANELS
============================================================ */

.panel {
    background: #111923;
    border: 1px solid #bd8619;
    border-radius: 13px;
    overflow: hidden;
    margin-bottom: 17px;
}

.panel-heading {
    padding: 14px;
    font-weight: bold;
    border-bottom: 1px solid #8f6a21;
    background: #151c25;
}


/* ============================================================
   IMAGE PREVIEW
============================================================ */

.preview {
    padding: 12px;
    text-align: center;
}

.preview img {
    width: 100%;
    max-height: 480px;
    object-fit: contain;
    border-radius: 8px;
    background: #05080c;
}

.placeholder {
    padding: 65px 15px;
    color: #a7b4c5;
    font-size: 14px;
}


/* ============================================================
   RESULTS CARDS
============================================================ */

.result-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 14px;
    margin-bottom: 17px;
}

.result-card {
    padding: 20px;
    background: #111923;
    border-radius: 13px;
    text-align: center;
}

.result-card h3 {
    font-size: 18px;
    margin-bottom: 12px;
}

.result-card h1 {
    font-size: 38px;
    margin-bottom: 10px;
}

.result-card p {
    font-size: 13px;
    color: #c4cfdb;
}

.pothole {
    border: 2px solid #f04435;
}

.crack {
    border: 2px solid #eab422;
}

.pothole h1 {
    color: #ff4a3d;
}

.crack h1 {
    color: #f2bd2d;
}


/* ============================================================
   ROAD CONDITION
============================================================ */

.condition-panel {
    padding: 20px;
}

.condition-layout {
    display: flex;
    align-items: center;
    justify-content: space-around;
    gap: 25px;
}

.condition-circle {
    width: 155px;
    height: 155px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    background: conic-gradient(
        #24e34c 0deg,
        #24e34c 259deg,
        #26313e 259deg
    );
    position: relative;
}

.condition-circle::before {
    content: "";
    position: absolute;
    width: 112px;
    height: 112px;
    background: #111923;
    border-radius: 50%;
}

.condition-circle strong {
    position: relative;
    font-size: 27px;
}

.condition-details {
    display: flex;
    flex-direction: column;
    gap: 16px;
}

.condition-details p {
    font-size: 14px;
}

.good {
    color: #24e34c;
}

.moderate {
    color: #f3bf25;
}

.poor {
    color: #ff4336;
}


/* ============================================================
   UPLOAD FORM
============================================================ */

.upload-panel {
    padding: 18px;
}

.upload-panel p {
    color: #aab7c7;
    font-size: 13px;
    margin: 10px 0 16px;
}

.file-input {
    width: 100%;
    padding: 13px;
    background: #1b2734;
    color: white;
    border: 1px solid #455363;
    border-radius: 8px;
    margin-bottom: 12px;
}

.upload-button {
    width: 100%;
    border: none;
    border-radius: 8px;
    padding: 16px;
    color: white;
    background: linear-gradient(
        90deg,
        #ff8a00,
        #ed4d00
    );
    font-size: 16px;
    font-weight: bold;
    cursor: pointer;
}

.upload-button:hover {
    opacity: 0.88;
}

.upload-button:disabled {
    opacity: 0.6;
    cursor: wait;
}


/* ============================================================
   HISTORY
============================================================ */

.history-item {
    display: flex;
    gap: 14px;
    padding: 14px;
    border-bottom: 1px solid #293746;
    align-items: center;
}

.history-item:last-child {
    border-bottom: none;
}

.history-item img {
    width: 115px;
    height: 85px;
    object-fit: cover;
    border-radius: 7px;
    border: 1px solid #c99525;
}

.history-info {
    flex: 1;
    min-width: 0;
}

.history-info h4 {
    margin-bottom: 9px;
    font-size: 14px;
}

.history-info p {
    color: #c4cfdb;
    font-size: 12px;
    margin: 5px 0;
}

.condition-tag {
    display: inline-block;
    padding: 5px 10px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: bold;
}

.tag-good {
    color: #24e34c;
    background: #12391e;
}

.tag-moderate {
    color: #f3bf25;
    background: #403417;
}

.tag-poor {
    color: #ff6155;
    background: #481d1a;
}

.empty-history {
    padding: 25px;
    text-align: center;
    color: #aab7c7;
}


/* ============================================================
   FLASH MESSAGES
============================================================ */

.message {
    padding: 13px;
    margin-bottom: 12px;
    border-radius: 7px;
    background: #382b17;
    color: #ffd16c;
    font-size: 13px;
}


/* ============================================================
   FOOTER
============================================================ */

footer {
    text-align: center;
    color: #8595a8;
    padding: 20px;
    font-size: 12px;
}


/* ============================================================
   RESPONSIVE DESIGN
============================================================ */

@media(max-width: 650px) {

    .container {
        padding: 10px;
    }

    .logo {
        font-size: 15px;
    }

    .page-heading h1 {
        font-size: 19px;
    }

    .condition-layout {
        flex-direction: column;
    }

    .history-item img {
        width: 90px;
        height: 75px;
    }

    .result-card h1 {
        font-size: 30px;
    }

}

</style>

</head>


<body>


<!-- ============================================================
     NAVIGATION
============================================================ -->

<header class="navbar">

    <div class="logo">
        🛣️ ROAD DAMAGE AI
    </div>

    <div class="status">

        <span class="status-dot"></span>

        SYSTEM READY

    </div>

</header>


<main
