import cv2
import numpy as np
from ultralytics import YOLO
from flask import Flask, Response

# =========================
# SETTINGS
# =========================

MODEL_PATH = "best.pt"
WIDTH = 640
HEIGHT = 480

CENTER_X = WIDTH // 2
CENTER_Y = HEIGHT // 2

# =========================
# LOAD MODEL
# =========================

print("Loading model...")
model = YOLO(MODEL_PATH)

# =========================
# CAMERA
# =========================

camera = cv2.VideoCapture(0)
camera.set(3, WIDTH)
camera.set(4, HEIGHT)

print("Camera started")

# =========================
# FLASK SERVER
# =========================

app = Flask(__name__)

# =========================
# FRAME GENERATOR
# =========================

def generate_frames():

    while True:

        success, frame = camera.read()

        if not success:
            continue

        # Run YOLO
        results = model(frame)

        result = results[0]

        annotated = result.plot()

        # =========================
        # SEGMENTATION CENTROID
        # =========================

        if result.masks is not None:

            mask = result.masks.data[0].cpu().numpy()
            mask = mask.astype(np.uint8)

            M = cv2.moments(mask)

            if M["m00"] != 0:

                cx = int(M["m10"] / M["m00"])
                cy = int(M["m01"] / M["m00"])

                # draw centroid
                cv2.circle(annotated, (cx, cy), 6, (0,255,0), -1)

                # draw frame center
                cv2.circle(annotated, (CENTER_X, CENTER_Y), 6, (0,0,255), -1)

                cv2.putText(
                    annotated,
                    f"Flower: {cx},{cy}",
                    (10,30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0,255,0),
                    2
                )

        # =========================
        # Encode frame
        # =========================

        ret, buffer = cv2.imencode('.jpg', annotated)

        frame_bytes = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

# =========================
# ROUTE
# =========================

@app.route('/')

def video_feed():

    return Response(
        generate_frames(),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )

# =========================
# RUN SERVER
# =========================

print("Server running at http://192.168.1.252:5000")

app.run(host='0.0.0.0', port=5000)