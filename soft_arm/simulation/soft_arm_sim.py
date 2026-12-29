# Soft arm simulator: two bending segments, inverse kinematics with a Jacobian.
# Constant-curvature model with tendon coupling. Simulation only, the real arm has not run this.
#
#   python soft_arm_sim.py reach      arm visits five targets (scipy least_squares)
#   python soft_arm_sim.py steps      one solve, step by step (damped pseudoinverse)
#   python soft_arm_sim.py coupling   what tendon coupling does, next to measured points
#   python soft_arm_sim.py poses      all 25 test poses
import sys
import csv
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from scipy.optimize import least_squares

L = 360.0                    # length of one segment, mm
r = 40.0                     # backbone to tendon, mm
LIMIT = r * np.radians(60)   # most tendon pull per pair, 60 degrees is the most that was tested


def segment(ux, uy, s=1.0):
    # bend angles (rad) -> position and rotation at fraction s of the segment
    theta = np.hypot(ux, uy) * s
    phi = np.arctan2(uy, ux)
    if theta < 1e-6:
        p = np.array([0, 0, L * s])
    else:
        p = L * s / theta * np.array([(1 - np.cos(theta)) * np.cos(phi),
                                      (1 - np.cos(theta)) * np.sin(phi),
                                      np.sin(theta)])
    c, s_ = np.cos(phi), np.sin(phi)
    Rz = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]])
    c, s_ = np.cos(theta), np.sin(theta)
    Ry = np.array([[c, 0, s_], [0, 1, 0], [-s_, 0, c]])
    return p, Rz @ Ry @ Rz.T


def shape(q, coupling=False, n=9):
    # q = tendon pull in mm [x1, y1, x2, y2] -> points along the arm
    u1 = np.array(q[:2]) / r
    u2 = np.array(q[2:]) / r
    if coupling:
        u2 = u2 - u1         # distal tendons run through the first segment
    p1, R1 = segment(*u1)
    a = [segment(*u1, s)[0] for s in np.linspace(0, 1, n)]
    b = [p1 + R1 @ segment(*u2, s)[0] for s in np.linspace(0, 1, n)]
    return np.array(a), np.array(b)


def tip(q, coupling=False):
    return shape(q, coupling, n=2)[1][-1]


def jacobian(q, h=0.01):
    # how far the tip moves per mm of each tendon pair
    J = np.zeros((3, 4))
    for i in range(4):
        d = np.zeros(4)
        d[i] = h
        J[:, i] = (tip(q + d) - tip(q - d)) / (2 * h)
    return J


def ik(target, q0):
    sol = least_squares(lambda q: tip(q) - target, q0, jac=jacobian, bounds=(-LIMIT, LIMIT), xtol=1e-6)
    return sol.x


def ik_steps(target, q, damping=0.5, n=12):
    # damped pseudoinverse, over and over
    path = [q.copy()]
    for _ in range(n):
        J = jacobian(q)
        dq = J.T @ np.linalg.inv(J @ J.T + damping**2 * np.eye(3)) @ (target - tip(q))
        dq = np.clip(dq, -8, 8)      # no more than 8 mm of tendon per step
        q = np.clip(q + dq, -LIMIT, LIMIT)
        path.append(q.copy())
    return path


TARGETS = np.array([[330, -230, 520], [400, -90, 520], [300, 40, 610], [390, 170, 500], [250, 270, 560]], float)


def draw_arm(ax, q):
    a, b = shape(q)
    ax.plot(*a.T, "-o", markevery=2, lw=4)
    ax.plot(*b.T, "-o", markevery=2, lw=4)
    ax.set_xlim(-100, 500)
    ax.set_ylim(-300, 300)
    ax.set_zlim(0, 750)
    ax.set_xlabel("x (mm)")
    ax.set_ylabel("y (mm)")
    ax.set_zlabel("z (mm)")
    ax.view_init(20, -60)


def save(fig, update, n, name, fps=30):
    FuncAnimation(fig, update, frames=n).save(name, fps=fps, dpi=200, extra_args=["-pix_fmt", "yuv420p", "-crf", "18"])
    print("saved", name)


def reach():
    q = np.zeros(4)
    qs, seen, err = [], [], []
    for k, target in enumerate(TARGETS):
        start = tip(q)
        for w in np.linspace(0, 1, 45):          # walk over to the target, solving at every step
            q = ik(start + w * (target - start), q)
            qs.append(q)
            seen.append(k)
            err.append(np.linalg.norm(tip(q) - target))
        qs += [q] * 15                           # wait half a second
        seen += [k + 1] * 15
        err += [err[-1]] * 15
    qs = np.array(qs)
    time = np.arange(len(qs)) / 30
    fig = plt.figure(figsize=(9.6, 5.4))
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    ax2 = fig.add_subplot(1, 2, 2)
    fig.subplots_adjust(left=0.02, right=0.96, wspace=0.35)

    def update(i):
        ax.cla()
        draw_arm(ax, qs[i])
        ax.scatter(*TARGETS[seen[i]:].T, c="r", marker="*", s=80)
        ax.scatter(*TARGETS[:seen[i]].T, c="g", marker="*", s=80)
        ax.set_title("simulation, %.0f mm to target" % err[i])
        ax2.cla()
        ax2.plot(time[:i + 1], qs[:i + 1])
        ax2.set_xlim(0, time[-1])
        ax2.set_ylim(-45, 45)
        ax2.set_xlabel("time (s)")
        ax2.set_ylabel("tendon pull (mm)")
        ax2.legend(["segment 1 x", "segment 1 y", "segment 2 x", "segment 2 y"], loc="lower left")
        ax2.grid()

    save(fig, update, len(qs), "sim_reach.mp4")


def steps():
    target = TARGETS[1]
    path = ik_steps(target, np.array([-15.0, 20, 5, 10]))
    err = [np.linalg.norm(tip(q) - target) for q in path]
    fig = plt.figure(figsize=(9.6, 5.4))
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    ax2 = fig.add_subplot(1, 2, 2)
    fig.subplots_adjust(left=0.02, right=0.96, wspace=0.35)

    def update(i):
        i = min(i // 12, len(path) - 1)
        ax.cla()
        draw_arm(ax, path[i])
        ax.scatter(*target, c="r", marker="*", s=80)
        ax.set_title("simulation, step %d" % i)
        ax2.cla()
        ax2.plot(err[:i + 1], "o-")
        ax2.set_xlim(0, len(path) - 1)
        ax2.set_ylim(0, 750)
        ax2.set_xlabel("step")
        ax2.set_ylabel("tip error (mm)")
        ax2.grid()

    save(fig, update, 12 * len(path) + 24, "sim_steps.mp4")


def measured():
    # measured tip positions, read off a figure in the paper: (theta1, theta2) -> x, z
    with open("measured_fig11.csv") as f:
        return {(int(a), int(b)): (float(x), float(z)) for a, b, x, z in list(csv.reader(f))[1:]}


def coupling():
    meas = measured()
    sweep = np.r_[np.zeros(15), np.linspace(0, 60, 105), np.full(45, 60)]
    fig, ax = plt.subplots(figsize=(9.6, 5.4))

    def update(i):
        th = sweep[i]
        q = r * np.radians([th, 0, 30, 0])
        ax.cla()
        for c, style, name in [(False, "-", "commanded shape"), (True, "--", "model with tendon coupling")]:
            a, b = shape(q, c)
            ax.plot(np.r_[a[:, 0], b[:, 0]], np.r_[a[:, 2], b[:, 2]], style, lw=4, label=name)
        pts = np.array([meas[(t, 30)] for t in (0, 30, 60) if t <= th])
        ax.plot(pts[:, 0], pts[:, 1], "kx", ms=10, mew=3, label="real arm, measured tip")
        ax.set_xlim(-300, 700)
        ax.set_ylim(0, 780)
        ax.set_aspect("equal")
        ax.set_xlabel("x (mm)")
        ax.set_ylabel("z (mm)")
        ax.set_title("simulation, segment 1 = %.0f deg, segment 2 = 30 deg" % th)
        ax.legend(loc="lower left")
        ax.grid()

    save(fig, update, len(sweep), "sim_coupling.mp4")


def rms(c):
    e = [np.hypot(*(tip(r * np.radians([a, 0, b, 0]), c)[[0, 2]] - np.array(p))) for (a, b), p in measured().items()]
    return np.sqrt(np.mean(np.square(e)))


def poses():
    meas = measured()
    real = np.array(list(meas.values()))
    fig, axs = plt.subplots(1, 2, figsize=(9.6, 5.4), sharey=True)
    for ax, c, name in zip(axs, [False, True], ["model", "model with tendon coupling"]):
        p = np.array([tip(r * np.radians([a, 0, b, 0]), c)[[0, 2]] for a, b in meas])
        for m, k in zip(p, real):
            ax.plot([m[0], k[0]], [m[1], k[1]], "0.6")
        ax.plot(p[:, 0], p[:, 1], "o", label="predicted tip")
        ax.plot(real[:, 0], real[:, 1], "kx", label="real arm, measured tip")
        ax.set_title("%s, RMS error %.0f mm" % (name, rms(c)))
        ax.set_xlabel("x (mm)")
        ax.grid()
    axs[0].set_ylabel("z (mm)")
    axs[0].legend(loc="lower center")
    fig.savefig("plot_25_poses.png", dpi=200)
    print("saved plot_25_poses.png")


if __name__ == "__main__":
    {"reach": reach, "steps": steps, "coupling": coupling, "poses": poses}[sys.argv[1]]()
