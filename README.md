# Maker portfolio

The code behind my 2026-27 MIT Maker Portfolio. Each folder is one project and has its own README.

![The soft arm in December 2025, on March 7, 2026, and on March 16, 2026](images/soft_arm_build.jpg)

| Folder | Project | Built? | Start with |
|---|---|---|---|
| [`soft_arm/`](soft_arm/) | A tendon-driven soft arm with a camera and a vibrating brush, for pollinating flowers | Yes, tested on plastic flowers | [How the code is organized](soft_arm/README.md) |
| [`kinfast/`](https://github.com/VihanAggarwal/kinfast) | A PyTorch library that solves robot arm poses in large batches | Yes, it runs | [Try it in a browser](https://colab.research.google.com/github/VihanAggarwal/kinfast/blob/main/examples/kinfast_quickstart.ipynb) |
| [`arm_hand_sim/`](arm_hand_sim/) | A 7-joint arm and hand picking up a can | No, simulation only | [How to run it](arm_hand_sim/README.md) |

The pipe robot and the FTC robot in the portfolio are team hardware projects, so they have no code here.

## See something run

| | |
|---|---|
| ![The simulated soft arm visiting five targets](soft_arm/simulation/reach.gif) | ![The simulated arm and hand picking up a can](arm_hand_sim/grasp.gif) |
| **Soft arm simulation.** `cd soft_arm/simulation`, then `python soft_arm_sim.py reach` | **Arm and hand simulation.** `cd arm_hand_sim`, then `python grasp.py` |

Both run on an ordinary computer. Each folder's README lists what to install.

## Download

`kinfast` is a link to its own repo, so get it at the same time with:

```bash
git clone --recurse-submodules https://github.com/VihanAggarwal/maker-portfolio
```

## Outside software

- [Ultralytics YOLO](https://github.com/ultralytics/ultralytics) trained the flower detector. The model file `best.pt` is marked AGPL-3.0.
- [Klipper](https://www.klipper3d.org/) firmware runs the soft arm's motors.
- [MuJoCo](https://mujoco.org/) does the physics in `arm_hand_sim/`.
- [OpenCV](https://opencv.org/) does the image processing in the pollen counter.
