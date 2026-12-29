# Plans the grasp that grasp.py plays, and saves it as run.npz.
#
# 1. kinfast solves the grasp from 512 random starts at once.
# 2. Each different answer is followed along the approach, the lift and the turn.
#    Paths that jump, miss or hit something are thrown out.
# 3. The best path is timed so no joint goes over 90% of its top speed.
# 4. MuJoCo runs the motors along it and the result is saved.
import os
import time

import kinfast
import mujoco
import numpy as np
import torch

here = os.path.dirname(os.path.abspath(__file__))
STARTS = 512
CAN = np.array([0.02, -0.46, 0.2805])                       # where the can stands (m)
GRIP = np.array([0, -0.053, 0.146])                         # where the can sits in the hand (m)
HOME = np.radians([-24, 6, -10, -108, 0, 48, -73])          # start pose
TOP_SPEED = np.radians([36.7, 36.7, 36.7, 36.7, 72, 72, 72])  # rad/s
ARM = ["joint1_base", "joint2_shoulder", "joint3_upper_roll", "joint4_elbow",
       "joint5_fore_roll", "joint6_wrist", "joint7_tool_roll"]
PALM_TO_TOOL = np.linalg.inv(np.array([[-1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 1, 0.041], [0, 0, 0, 1.0]]))

# finger angles in degrees, open and closed
FINGERS = ["index", "middle", "ring", "little"]
OPEN = dict(index_side=6, middle_side=1, ring_side=-4, little_side=-9,
            thumb_side=78, thumb_base=-5, thumb_mcp=2, thumb_ip=2)
SHUT = dict(index_side=2, middle_side=0, ring_side=-1, little_side=-3,
            thumb_side=84, thumb_base=48, thumb_mcp=40, thumb_ip=40)
for f in FINGERS:
    OPEN[f + "_mcp"], OPEN[f + "_pip"] = 2, 6
    SHUT[f + "_mcp"], SHUT[f + "_pip"] = 74, 82

model = mujoco.MjModel.from_xml_path(os.path.join(here, "model", "scene.xml"))
data = mujoco.MjData(model)
can_geom = model.geom("can").id


def palm(p, yaw=0.0, tilt=0.0):
    # hand pose with the fingers level, the thumb up and the grip point at p
    a, b = np.radians(yaw), np.radians(tilt)
    z = np.array([np.sin(a), -np.cos(a), 0])
    x = np.array([0, 0, 1.0])
    y = np.cross(z, x)
    x, y = x * np.cos(b) + y * np.sin(b), y * np.cos(b) - x * np.sin(b)
    pose = np.eye(4)
    pose[:3, :3] = np.stack([x, y, z], 1)
    pose[:3, 3] = np.asarray(p) - pose[:3, :3] @ GRIP
    return pose


def clear(q):
    # touching the can is fine, touching anything else is not
    data.qpos[:7] = q
    mujoco.mj_fwdPosition(model, data)
    return all(can_geom in (c.geom1, c.geom2) for c in data.contact)


def find_path():
    torch.manual_seed(0)
    robot = kinfast.load(os.path.join(here, "model", "arm7.xml"), dtype=torch.float64)
    arm = [robot.q_index(name) for name in ARM]

    def solve(poses, q0, iters):
        full = torch.zeros(len(poses), robot.dof, dtype=torch.float64)
        full[:, arm] = torch.as_tensor(q0)
        target = torch.as_tensor(np.array(poses) @ PALM_TO_TOOL)
        q, info = robot.ik(target, q0=full, link="tool", iters=iters, tol=1e-6)
        return q[:, arm].detach().numpy(), info["final_error"].numpy()

    mujoco.mj_forward(model, data)
    low, high = model.jnt_range[:7].T
    starts = np.random.default_rng(4).uniform(low * 0.9, high * 0.9, (STARTS, 7))
    t = time.perf_counter()
    q, error = solve([palm(CAN)] * STARTS, starts, 120)
    ms = (time.perf_counter() - t) * 1000
    solved = error < 1e-4
    print(f"grasp: {solved.sum()} of {STARTS} starts solved in {ms:.0f} ms")

    # keep answers that are clear of the arm, table and floor, and different from each other
    answers = []
    for a in sorted(q[solved], key=lambda a: np.abs(a - HOME) @ [1, 1, 1.2, 1, 0.6, 0.6, 0.4]):
        if clear(a) and all(np.abs(a - b).max() > 0.45 for b in answers):
            answers.append(a)
    answers = np.array(answers)
    good = np.ones(len(answers), bool)
    print(len(answers), "different ways to hold it")

    def follow(poses, q):
        path = []
        for pose in poses:
            new, error = solve([pose] * len(q), q, 30)
            good[:] &= (error < 1e-3) & (np.abs(new - q).max(1) < 0.35) & np.array([clear(a) for a in new])
            q = new
            path.append(q)
        return np.array(path)

    s = np.linspace(0, 1, 13)
    back = follow([palm(CAN + [-0.085 * k, 0.030 * k, 0.015 * k]) for k in s], answers)
    lift = follow([palm(CAN + [-0.02 * k, 0.05 * k, 0.17 * k]) for k in s[1:]], answers)
    show = follow([palm(CAN + [-0.02 - 0.02 * k, 0.05 + 0.02 * k, 0.17 + 0.05 * k], 22 * k, -10 * k) for k in s[1:]], lift[-1])
    assert good.any(), "no path works"
    moves = np.abs(np.diff(np.concatenate([answers[None], lift, show]), axis=0)).sum((0, 2)) / 7
    cost = np.abs(back[-1] - HOME).max(1) + moves + 99 * ~good
    k = cost.argmin()
    print("paths that work:", good.sum())
    return answers[k], back[:, k], lift[:, k], show[:, k]


def smooth(s):
    s = np.clip(s, 0, 1)
    return s ** 3 * (10 - 15 * s + 6 * s * s)


def along(path, s):
    x = np.clip(s, 0, 1) * (len(path) - 1)
    i = min(int(x), len(path) - 2)
    return path[i] + (path[i + 1] - path[i]) * (x - i)


def seconds(path):
    # shortest smooth time with every joint at or under 90% of its top speed
    u = np.linspace(0, 1, 400)
    q = np.array([along(path, smooth(v)) for v in u])
    return float((np.abs(np.gradient(q, u, axis=0)) / TOP_SPEED).max() / 0.9)


def main():
    grasp, back, lift, show = find_path()
    reach = np.array([HOME, back[-1]])
    slide = back[::-1]
    lift = np.vstack([grasp, lift])
    show = np.vstack([lift[-1], show])

    T = [0.4]
    for path in (reach, slide, None, lift, show):          # None: close the hand
        T.append(T[-1] + (0.9 if path is None else seconds(path)))

    def motors(t):
        if t < T[1]:
            q = along(reach, smooth((t - T[0]) / (T[1] - T[0])))
        elif t < T[2]:
            q = along(slide, smooth((t - T[1]) / (T[2] - T[1])))
        elif t < T[3]:
            q = grasp
        elif t < T[4]:
            q = along(lift, smooth((t - T[3]) / (T[4] - T[3])))
        else:
            q = along(show, smooth((t - T[4]) / (T[5] - T[4])))
        s = smooth((t - T[2] + 0.1) / 0.75)
        return q, {k: np.radians(OPEN[k] + (SHUT[k] - OPEN[k]) * s) for k in OPEN}

    names = [model.actuator(i).name for i in range(model.nu)]
    mujoco.mj_resetData(model, data)
    q, fingers = motors(0)
    data.qpos[:7] = q
    for name, v in fingers.items():
        data.qpos[model.joint(name).qposadr[0]] = v
    mujoco.mj_forward(model, data)

    saved = dict(t=[], qpos=[], ctrl=[])
    step = 0
    while data.time < T[-1] + 1.2:
        q, fingers = motors(data.time)
        data.ctrl[:7] = q
        data.ctrl[7:] = [fingers[name] for name in names[7:]]
        mujoco.mj_step(model, data)
        if step % 17 == 0:
            saved["t"].append(data.time)
            saved["qpos"].append(data.qpos.copy())
            saved["ctrl"].append(data.ctrl.copy())
        step += 1
    print(f"the can rose {(data.body('can').xpos[2] - CAN[2]) * 1000:.0f} mm")
    np.savez(os.path.join(here, "run.npz"), **{k: np.array(v) for k, v in saved.items()})
    print("saved run.npz")


if __name__ == "__main__":
    main()
