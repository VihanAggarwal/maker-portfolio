# Finds the pistil in each camera frame and streams the result to a browser on port 5000.
import cv2
import numpy as np
from flask import Flask, Response
from ultralytics import YOLO

WIDTH, HEIGHT = 640, 480

model = YOLO("best.pt")
camera = cv2.VideoCapture(0)
camera.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
app = Flask(__name__)


def mark_center(frame, mask):
    # green dot on the pistil, red dot on the middle of the frame
    m = cv2.moments(mask.astype(np.uint8))
    if m["m00"] == 0:
        return
    x, y = int(m["m10"] / m["m00"]), int(m["m01"] / m["m00"])
    cv2.circle(frame, (x, y), 6, (0, 255, 0), -1)
    cv2.circle(frame, (WIDTH // 2, HEIGHT // 2), 6, (0, 0, 255), -1)
    cv2.putText(frame, f"Flower: {x},{y}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)


def frames():
    while True:
        ok, frame = camera.read()
        if not ok:
            continue
        result = model(frame)[0]
        annotated = result.plot()
        if result.masks is not None:
            mark_center(annotated, result.masks.data[0].cpu().numpy())
        jpg = cv2.imencode(".jpg", annotated)[1].tobytes()
        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"


@app.route("/")
def video():
    return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
