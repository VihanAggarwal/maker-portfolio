# Soft arm

Eight motors pull on tendons to bend the arm. A camera at the tip finds the flower and a vibrating brush
moves the pollen. All testing was on plastic flowers, with lycopodium powder acting as the pollen in this case.

These are the scripts I used to run and test each part.

## On the Raspberry Pi

- `motors/antagonistic_pairs.py` moves the motors in pairs, so one tendon pulls while the opposite one lets out. It needs Klipper, with steppers named `tendon1` to `tendon8`. You can configure the names of said steppers in printer config files.
- `sensors/haptic_test.py` runs the brush motor (DRV2605 driver).
- `sensors/tof_sensor.py` reads the distance sensor (VL53L1X).

## Finding the flower

```bash
pip install ultralytics flask opencv-python numpy
cd vision
python camera_stream.py
```

Then open port 5000 in a browser. It marks the middle of the pistil and the middle of the picture. It doesn't
move the arm, and the code that centers the wrist isn't in this repo.

`best.pt` is a YOLO26n segmentation model trained on 652 strawberry flower photos from
[this Roboflow dataset](https://universe.roboflow.com/strawberry-f1fu4/strawberry-2-cq4yz). It was trained with
[Ultralytics](https://github.com/ultralytics/ultralytics), so the file is AGPL-3.0.

## Measuring the pollen

`pollen_counter/count_pollen.py` takes photos of tape and measures how much of each piece is covered in powder.

```bash
pip install opencv-python numpy matplotlib pillow pillow-heif
cd pollen_counter
python count_pollen.py          # reads the photos in deposition/ and collection/
python count_pollen.py --tune   # sliders for picking the yellow range
```

## Simulation

```bash
pip install numpy scipy matplotlib
cd simulation
python soft_arm_sim.py reach    # or steps, coupling, poses
python check_sim.py
```

`reach`, `steps` and `coupling` save videos, so they also need ffmpeg.

![The simulated arm reaching five targets](simulation/reach.gif)

The model treats each half of the arm as part of a circle. The tendons for the top half run through the bottom
half, so bending the bottom also moves the top. With that included, the average (RMS) error over 25 measured
poses drops from 109 mm to 38 mm.

![Predicted and measured tip positions](simulation/plot_25_poses.png)

## Disk stress

`disk_stress/disk_stress.py` compares the first version of the arm's disk with version 4 when one tendon pulls
with 74 N. Version 4 uses 7% less plastic, and the highest stress is 4.9 MPa in both. This acts under the assumption that
this is a printed purely out of PLA at the standard 10% infill.

![Stress in the two disks](disk_stress/disk_stress.png)

## Credit

The arm's was inspired by this work:
[Yeshmukhametov, Koganezawa and Yamamoto (2019)](https://doi.org/10.3390/robotics8030051).
