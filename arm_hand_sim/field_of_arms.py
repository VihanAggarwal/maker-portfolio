# 352 UR5 arms, each following its own moving target. kinfast solves every pose, MuJoCo only draws them.
#
#   python field_of_arms.py path/to/ur5.urdf            open the window
#   python field_of_arms.py path/to/ur5.urdf --check    solve everything and print the errors
#
# ur5.urdf is in the kinfast repository, under examples/assets/gallery/
import sys
import time

import kinfast
import mujoco
import mujoco.viewer
import numpy as np
import torch

COLUMNS, ROWS = 22, 16
FRAMES, FPS = 150, 30        # one loop is 5 s
torch.manual_seed(5)


def pick_starts(robot):
    # random poses that stay off the floor and have room to move
    q = robot.random_configs(14000)
    points = robot.fk_all(q)[:, :, :3, 3]
    moving = points[:, :, 2].std(0) > 1e-3
    hand = robot.fk(q)[:, :3, 3]
    reach = hand[:, :2].norm(dim=-1)
    good = (points[:, moving, 2].min(1).values > 0.12) & (hand[:, 2] > 0.30) & (reach > 0.3) & (reach < 0.62)
    return q[good][:1100], moving


def solve_loops(robot):
    q, moving = pick_starts(robot)
    n = len(q)
    start = robot.fk(q)
    a = torch.nn.functional.normalize(torch.randn(n, 3), dim=-1)
    b = torch.nn.functional.normalize(torch.linalg.cross(a, torch.randn(n, 3)), dim=-1)
    phase = torch.rand(n) * 2 * np.pi
    turn = torch.where(torch.rand(n) < 0.5, 1.0, -1.0)

    def targets(i):
        # each target goes around its own 17 cm circle
        w = (2 * np.pi * i / FRAMES * turn + phase)[:, None]
        T = start.clone()
        T[:, :3, 3] += 0.17 * (a * (torch.cos(w) - torch.cos(phase)[:, None]) + b * (torch.sin(w) - torch.sin(phase)[:, None]))
        return T

    path = [q]
    miss, jump = torch.zeros(n), torch.zeros(n)
    t = time.perf_counter()
    for i in range(1, FRAMES + 1):
        T = targets(i)
        new, _ = robot.ik(T, q0=path[-1], iters=6)      # start from the last pose
        miss = torch.maximum(miss, (robot.fk(new)[:, :3, 3] - T[:, :3, 3]).norm(dim=-1))
        jump = torch.maximum(jump, (new - path[-1]).abs().max(-1).values)
        path.append(new)
    seconds = time.perf_counter() - t
    path = torch.stack(path)
    points = robot.fk_all(path[:-1].reshape(-1, robot.dof))[:, :, :3, 3].reshape(FRAMES, n, -1, 3)

    # keep loops that hit the target, move smoothly, close up and stay above the floor
    closed = (path[-1] - path[0]).abs().max(-1).values < 0.05
    good = (miss < 0.001) & (jump < 0.16) & closed & (points[:, :, moving, 2].amin((0, 2)) > 0.06)
    print(f"{n} arms x {FRAMES} steps solved in {seconds:.1f} s, {int(good.sum())} loops kept, worst miss {miss[good].max() * 1000:.3f} mm")
    balls = torch.stack([targets(i)[good][:, :3, 3] for i in range(FRAMES)])
    return points[:, good].numpy(), balls.numpy()


def place(points, balls):
    # there are more places than loops, so some loops are used twice, turned and shifted in time
    n = COLUMNS * ROWS
    rng = np.random.default_rng(1)
    pick = np.concatenate([rng.permutation(points.shape[1]) for _ in range(n // points.shape[1] + 1)])[:n]
    yaw = rng.uniform(0, 2 * np.pi, n)
    when = (np.arange(FRAMES)[:, None] + rng.integers(0, FRAMES, n)) % FRAMES
    c, s, o = np.cos(yaw), np.sin(yaw), np.zeros(n)
    R = np.array([[c, -s, o], [s, c, o], [o, o, o + 1]]).transpose(2, 0, 1)
    spot = np.array([((i - (COLUMNS - 1) / 2) * 1.35 + (j % 2) * 0.67, j * 1.25, 0) for j in range(ROWS) for i in range(COLUMNS)])
    points = np.einsum("kab,ikjb->ikja", R, points[when, pick]) + spot[:, None]
    balls = np.einsum("kab,ikb->ika", R, balls[when, pick]) + spot
    return points, balls, spot


WHITE, BLUE, ORANGE = (0.86, 0.87, 0.88, 1), (0.42, 0.62, 0.76, 1), (0.98, 0.47, 0.08, 1)
CAPSULE, SPHERE = mujoco.mjtGeom.mjGEOM_CAPSULE, mujoco.mjtGeom.mjGEOM_SPHERE


def add(scene, kind, size, pos, color, end=None):
    g = scene.geoms[scene.ngeom]
    mujoco.mjv_initGeom(g, kind, np.full(3, float(size)), np.asarray(pos, float), np.eye(3).ravel(), np.array(color, np.float32))
    if end is not None:
        mujoco.mjv_connector(g, kind, size, np.asarray(pos, float), np.asarray(end, float))
    scene.ngeom += 1


def draw(scene, points, balls, spot):
    scene.ngeom = 0
    for arm, ball, base in zip(points, balls, spot):
        joints = [base]
        for p in arm:
            if np.linalg.norm(p - joints[-1]) > 0.02:
                joints.append(p)
        for p, q in zip(joints[:-1], joints[1:]):
            add(scene, CAPSULE, 0.036, p, WHITE, q)
            add(scene, SPHERE, 0.054, q, BLUE)
        add(scene, SPHERE, 0.062, ball, ORANGE)


def main():
    robot = kinfast.load(sys.argv[1])
    with torch.no_grad():
        points, balls, spot = place(*solve_loops(robot))
    if "--check" in sys.argv:
        return
    model = mujoco.MjModel.from_xml_string('''<mujoco>
      <asset><texture type="skybox" builtin="gradient" rgb1=".13 .14 .15" rgb2=".07 .08 .09" width="256" height="256"/></asset>
      <worldbody><light directional="true" pos="6 -4 12" dir="-.45 .35 -1"/>
      <geom type="plane" size="60 60 .1" rgba=".17 .18 .19 1"/></worldbody></mujoco>''')
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    with mujoco.viewer.launch_passive(model, data, show_left_ui=False, show_right_ui=False) as viewer:
        viewer.cam.lookat[:] = (0, 5.2, 0)
        viewer.cam.distance, viewer.cam.azimuth, viewer.cam.elevation = 8.6, 90, -24
        start = time.time()
        while viewer.is_running():
            i = int((time.time() - start) * FPS) % FRAMES
            with viewer.lock():
                draw(viewer.user_scn, points[i], balls[i], spot)
            viewer.sync()
            time.sleep(1 / FPS)


if __name__ == "__main__":
    main()
