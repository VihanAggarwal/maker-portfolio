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
| `simulation/` | Model of the two bending segments, with inverse kinematics | Any computer |
| `disk_stress/` | Stress in one printed disk under a tendon's pull | Any computer |
| `arm_hand_sim/` | A separate project: a 7-joint arm and hand in MuJoCo | Any computer |

## Running

```bash
pip install ultralytics flask opencv-python numpy matplotlib pillow pillow-heif
python camera_stream.py   # then open port 5000 on that machine in a browser
```

The motor, vibration and distance scripts only run on the arm's Raspberry Pi with the hardware connected.

## Simulation

```bash
pip install numpy scipy matplotlib     # saving the videos also needs ffmpeg
cd simulation
python soft_arm_sim.py reach           # the arm visits five targets
python soft_arm_sim.py steps           # one inverse kinematics solve, step by step
python soft_arm_sim.py coupling        # what tendon coupling does to the shape
python soft_arm_sim.py poses           # all 25 test poses against the real arm
python check_sim.py                    # compares the model with the paper's numbers
```

![The simulated arm visiting five targets](simulation/reach.gif)

Each segment bends in a circular arc. The tendons of the second segment run through the first one, so
bending the first also changes the second. Adding that to the model brings its error over the 25 measured
poses from 109 mm down to 38 mm.

![Predicted and measured tip positions for 25 poses](simulation/plot_25_poses.png)

## Disk stress

```bash
cd disk_stress
python disk_stress.py                  # about a minute
```

![Stress in the first disk and in v4](disk_stress/disk_stress.png)

One tendon pulls with 74 N, the calculated limit of what a NEMA-23 can hold, while the center is held.
The v4 disk uses 7% less plastic than the first one, and its highest stress is about the same (4.9 MPa in both).
The model treats the print as solid PLA.

## Arm and hand simulation

![The 7-joint arm picking up a can](arm_hand_sim/grasp.gif)

A different arm, in simulation only. It picks up a can using joint angles from
[kinfast](https://github.com/VihanAggarwal/kinfast). How to run it is in [`arm_hand_sim/`](arm_hand_sim/README.md).

## What this is not

The soft arm's files are separate test scripts, not one program that pollinates a flower from start to finish.
`camera_stream.py` detects the pistil but does not move the arm.
The simulated soft arm is a model on a computer. The real arm has not run its inverse kinematics.

## Notes

- `best.pt` was trained with [Ultralytics](https://github.com/ultralytics/ultralytics), and its file is marked AGPL-3.0.
