# Compares the simulator with the numbers in the paper.
import numpy as np
import soft_arm_sim as s

print("straight arm", s.tip(np.zeros(4)))
assert np.allclose(s.tip(np.zeros(4)), [0, 0, 720])

x, _, z = s.tip(s.r * np.radians([60, 0, 60, 0]))
print("both segments at 60 deg: %.1f, %.1f (paper 515.7, 297.7)" % (x, z))
assert abs(x - 515.7) < 0.1 and abs(z - 297.7) < 0.1

plain, coupled = s.rms(False), s.rms(True)
print("RMS error %.1f (paper 108.9), with coupling %.1f (paper 37.8)" % (plain, coupled))
assert abs(plain - 108.9) < 1.5 and abs(coupled - 37.8) < 1.5

# random targets the arm can reach, each solved from two random starts
rng = np.random.default_rng(0)
errors = []
for _ in range(60):
    target = s.tip(rng.uniform(-s.LIMIT, s.LIMIT, 4))
    tries = [s.tip(s.ik(target, rng.uniform(-20, 20, 4))) for _ in range(2)]
    errors.append(min(np.linalg.norm(t - target) for t in tries))
print("IK: %d of 60 targets within 1 mm, worst %.2f mm" % (sum(e < 1 for e in errors), max(errors)))
