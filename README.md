# Pollination arm code

Scripts for a two-segment, tendon-driven soft arm with a camera and a vibrating brush at the tip.
Tested on plastic flowers, with lycopodium powder standing in for pollen.

| File | What it does | Needs |
|---|---|---|
| `camera_stream.py` | Runs the trained YOLO segmentation model on the camera, marks the center of the detected pistil and the center of the frame, and streams the video to a browser | Camera, `best.pt` |
| `best.pt` | YOLO26n segmentation weights with one class, `pistil`, trained March 2026 | |
| `antagonistic_pairs.py` | Drives 8 tendon motors as 4 opposing pairs through Klipper: one tendon pulls while its partner lets out | Raspberry Pi, Klipper with steppers named `tendon1` to `tendon8` |
| `antagonistic_pairs_1.py` | The same script plus small random test moves | Same as above |
| `haptic_test.py` | Plays vibration patterns on the brush motor | DRV2605 driver over I2C |
| `tof_sensor.py` | Prints the distance to the nearest object | VL53L1X sensor over I2C |
| `pollen_ML.py` | Measures how much of a tape swatch is covered in powder, using CLAHE, Otsu thresholding and an HSV color range | Folders of swatch photos; change the paths in the file |

## Running

```bash
pip install ultralytics flask opencv-python numpy matplotlib pillow pillow-heif
python camera_stream.py   # then open port 5000 on that machine in a browser
```

The motor, vibration and distance scripts only run on the arm's Raspberry Pi with the hardware connected.

## What this is not

These are separate test scripts, not one program that pollinates a flower from start to finish.
`camera_stream.py` detects the pistil but does not move the arm.

## Notes

- `best.pt` was trained with [Ultralytics](https://github.com/ultralytics/ultralytics), and its file is marked AGPL-3.0.
- This README was drafted with Claude.
