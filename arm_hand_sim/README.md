# Arm and hand simulation

A 7-joint arm with a five-finger hand picks up a can in [MuJoCo](https://mujoco.org/). Only friction holds the
can. The arm and hand are CAD designs and haven't been built.

![The arm picking up a can](grasp.gif)

```bash
pip install -r requirements.txt
python grasp.py                # add --headless to run it without a window
```

`grasp.py` plays back a motion saved in `run.npz`. `plan_grasp.py` is what makes that file: it uses
[kinfast](https://github.com/VihanAggarwal/kinfast) to solve the grasp from 512 starting points, throws out the
paths that hit something, and keeps the best one.

The friction, damping and motor settings are guesses, since there's no real arm to measure.

## Field of arms

`field_of_arms.py` draws 352 UR5 arms that each follow their own target. About 160 of the paths are different,
and the rest are copies that are turned and started at another time.

```bash
curl -O https://raw.githubusercontent.com/UM-ARM-Lab/pytorch_kinematics/master/tests/ur5.urdf
python field_of_arms.py ur5.urdf
```
