# 7 joint arm + hand picking up a can in MuJoCo. Only friction holds the can.
#
#   python grasp.py              open the window
#   python grasp.py --headless   run it once without a window and print the result
import os
import sys
import time

import mujoco
import mujoco.viewer
import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
model = mujoco.MjModel.from_xml_path(os.path.join(here, "model", "scene.xml"))
data = mujoco.MjData(model)

# motor targets over time (7 arm motors + 16 hand motors), made by plan_grasp.py
plan = np.load(os.path.join(here, "run.npz"))
times = plan["t"]
targets = plan["ctrl"]
end = times[-1]


def reset():
    mujoco.mj_resetData(model, data)
    data.qpos[:] = plan["qpos"][0]
    data.qvel[:] = 0
    data.ctrl[:] = targets[0]
    mujoco.mj_forward(model, data)


def control(t):
    for i in range(model.nu):
        data.ctrl[i] = np.interp(t, times, targets[:, i])


def headless():
    reset()
    start = data.body("can").xpos[2]
    n = 0
    while data.time < end + 2:             # hold the can for 2 s at the end
        if n % 5 == 0:
            control(data.time)
        mujoco.mj_step(model, data)
        n += 1
    touching = set()
    can = model.geom("can").id
    for c in data.contact:
        if can in (c.geom1, c.geom2):
            other = c.geom2 if c.geom1 == can else c.geom1
            touching.add(model.body(model.geom_bodyid[other]).name)
    print(f"the can rose {(data.body('can').xpos[2] - start) * 1000:.0f} mm")
    print("touching the can:", ", ".join(sorted(touching)))


def window():
    reset()
    with mujoco.viewer.launch_passive(model, data, show_left_ui=False, show_right_ui=False) as viewer:
        viewer.cam.distance = 1.35
        viewer.cam.azimuth = 150
        viewer.cam.elevation = -16
        viewer.cam.lookat[:] = [0, -0.2, 0.33]
        start = time.time()
        while viewer.is_running():
            if data.time > end + 2:        # hold the can for 2 s, then go again
                reset()
                start = time.time()
            n = 0
            while data.time < time.time() - start and n < 60:
                if n % 5 == 0:
                    control(data.time)
                mujoco.mj_step(model, data)
                n += 1
            if n == 60:                    # computer is behind, don't try to catch up
                start = time.time() - data.time
            viewer.sync()
            time.sleep(0.005)


if __name__ == "__main__":
    headless() if "--headless" in sys.argv else window()
