# Soft pollination arm

A two-segment soft arm. Eight motors pull tendons to bend it, a camera at the tip looks for the flower, and a
vibrating brush moves the pollen. It was tested on plastic flowers, with lycopodium powder standing in for pollen.

## What each folder does

| Folder | File | What it does | Runs on |
|---|---|---|---|
| `motors/` | `antagonistic_pairs.py` | Drives the 8 tendon motors as 4 opposing pairs: one tendon pulls while its partner lets out | The arm's Raspberry Pi |
| | `antagonistic_pairs_1.py` | The same script plus small random test moves | The arm's Raspberry Pi |
| `vision/` | `camera_stream.py` | Finds the center of the flower's pistil and streams the video to a browser | Any computer with a camera |
| | `best.pt` | The trained detector: YOLO26n segmentation, one class (`pistil`), March 2026 | |
| `sensors/` | `haptic_test.py` | Plays vibration patterns on the brush motor (DRV2605 driver) | The arm's Raspberry Pi |
| | `tof_sensor.py` | Prints the distance to the nearest object (VL53L1X sensor) | The arm's Raspberry Pi |
| `pollen_counter/` | `pollen_ML.py` | Measures how much of a piece of tape is covered in powder | Any computer |
| `simulation/` | `soft_arm_sim.py` | Model of the arm's two bending segments | Any computer |
| `disk_stress/` | `disk_stress.py` | Stress in one printed disk under a tendon's pull | Any computer |

## Flower detector

```bash
pip install ultralytics flask opencv-python numpy
cd vision
python camera_stream.py                # then open port 5000 on that machine in a browser
```

## Pollen counter

It evens out the lighting (CLAHE), finds the tape (Otsu thresholding), then counts yellow pixels (HSV color range).

```bash
pip install opencv-python numpy matplotlib pillow pillow-heif
cd pollen_counter
python pollen_ML.py                    # first change the photo folders at the top of the file
```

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
pip install numpy scipy matplotlib
cd disk_stress
python disk_stress.py                  # about a minute
```

![Stress in the first disk and in v4](disk_stress/disk_stress.png)

One tendon pulls with 74 N, the calculated limit of what a NEMA-23 can hold, while the center is held.
The v4 disk uses 7% less plastic than the first one, and its highest stress is about the same (4.9 MPa in both).
The model treats the print as solid PLA.

## What this is not

- These are separate test scripts, not one program that pollinates a flower from start to finish.
- `camera_stream.py` finds the pistil but does not move the arm. The wrist-centering code is not in this repo.
- The simulated arm is a model on a computer. The real arm has not run its inverse kinematics.
