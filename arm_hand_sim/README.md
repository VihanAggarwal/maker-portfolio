# Robot arm simulations

Two MuJoCo simulations that get their joint angles from [kinfast](https://github.com/VihanAggarwal/kinfast), my kinematics library.

This is simulation only. The arm and hand are CAD designs and have not been built.

![The arm picking up a can](grasp.gif)

## Arm and hand picking up a can

A 7-joint arm with a five-finger hand, 23 motors in total. It reaches for the can, closes the hand and
lifts it 226 mm. Nothing ties the can to the hand, so only friction holds it.

```bash
pip install -r requirements.txt
python grasp.py                # opens a window
python grasp.py --headless     # runs once and prints the result
```

`grasp.py` plays the motor targets saved in `run.npz` and lets the physics decide what happens.
`python plan_grasp.py` makes that file again:

1. kinfast solves the grasp from 512 random starts at once.
2. Each different answer is followed along the approach, the lift and the turn. Paths that jump, miss or hit something are thrown out.
3. The best path is timed so that no joint goes over 90% of its top speed.
4. MuJoCo runs the motors along the path and the result is saved.

The damping, motor gains and friction in `model/arm_hand_core.xml` are guesses, because there is no real arm to measure.

## Field of arms

352 UR5 arms, each following its own moving target. kinfast solves every pose and MuJoCo only draws them.
Only about 160 of the 1,100 paths it solves pass the checks, so some of them appear more than once, turned and shifted in time.

```bash
curl -O https://raw.githubusercontent.com/UM-ARM-Lab/pytorch_kinematics/master/tests/ur5.urdf
python field_of_arms.py ur5.urdf
```
