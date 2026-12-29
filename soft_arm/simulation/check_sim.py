# Checks the simulator against the numbers in the paper.
import numpy as np
import soft_arm_sim as s

q = lambda a, b: s.r * np.radians([a, 0, b, 0])
print("straight arm", s.tip(np.zeros(4)))
assert np.allclose(s.tip(np.zeros(4)), [0, 0, 720])
x, _, z = s.tip(q(60, 60)); print("60/60 tip %.1f %.1f (paper 515.7, 297.7)" % (x, z))
assert abs(x - 515.7) < .1 and abs(z - 297.7) < .1
print("RMS %.1f (paper 108.9), with coupling %.1f (paper 37.8)" % (s.rms(False), s.rms(True)))
assert abs(s.rms(False) - 108.9) < 1.5 and abs(s.rms(True) - 37.8) < 1.5
R = s.segment(.7, -.4)[1]; assert np.allclose(R @ R.T, np.eye(3)) and np.isclose(np.linalg.det(R), 1)
rng = np.random.default_rng(0); worst = 0; n = 0
for _ in range(60):                       # targets the arm can reach, solved from a different start
    t = s.tip(rng.uniform(-s.LIMIT, s.LIMIT, 4)); e = min(np.linalg.norm(s.tip(s.ik(t, rng.uniform(-20, 20, 4))) - t) for _ in range(2))
    worst = max(worst, e); n += e < 1
print("IK: %d of 60 random targets within 1 mm, worst %.2f mm" % (n, worst))
Q = np.random.default_rng(1).uniform(-30, 30, 4); d = np.array([.1, -.2, .15, .05])
print("Jacobian check, mm:", np.abs(s.tip(Q + d) - s.tip(Q) - s.jacobian(Q) @ d).max())
for t in s.TARGETS: print(t, "error %.4f" % np.linalg.norm(s.tip(s.ik(t, np.zeros(4))) - t), "max pull %.1f of %.1f" % (np.abs(s.ik(t, np.zeros(4))).max(), s.LIMIT))
p = s.ik_steps(s.TARGETS[1], np.array([-15.0, 20, 5, 10])); print("step errors", ["%.2g" % np.linalg.norm(s.tip(k) - s.TARGETS[1]) for k in p])
