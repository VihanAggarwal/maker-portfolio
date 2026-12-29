# Stress in one disk of the soft arm when a single tendon pulls on it, first version against v4.
# Linear finite elements, 10-node tetrahedra. The center bore is held still.
#
#   python disk_stress.py          solve both disks, print the results, save disk_stress.png
#   python disk_stress.py 3.5      same with a finer mesh (size in mm, default 4.3)
import sys
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
from scipy.spatial import Delaunay, cKDTree

E, NU = 3500.0, 0.36         # solid PLA, MPa
LOAD = 73.8                  # pull of one tendon, N
PLATE = 4.0                  # half the plate thickness, mm
RIM = 50.0                   # disk radius
BORE, HUB, HUB_HEIGHT = 7.6, 10.0, 8.0
PAD = 6.0                    # the knot presses on a ring this big around the tendon hole
LAYER = 4.0                  # height of one layer of elements

# sizes measured from the STL files: tendon hole radius, spring post radius, spring post height
DISKS = {"v1": (3.05, 6.25, 11.0), "v4": (3.10, 5.25, 8.0)}

ang = np.arange(4) * np.pi / 2
POSTS = 40 * np.c_[np.cos(ang), np.sin(ang)]                          # holes with spring posts
PLAIN = 40 * np.c_[np.cos(ang + np.pi / 4), np.sin(ang + np.pi / 4)]  # plain tendon holes
PULLED = PLAIN[3]
EDGES = np.array([(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)])


def ring(center, radius, size, shift=0.0):
    n = max(24, int(round(2 * np.pi * radius / size / 4)) * 4)
    a = 2 * np.pi * (np.arange(n) + shift) / n
    return np.c_[center[0] + radius * np.cos(a), center[1] + radius * np.sin(a)]


def flat_mesh(hole, post, h):
    # triangles of the disk seen from above, finer around every hole
    s = 0.6 * h
    o = (0, 0)
    pts = [ring(o, BORE, s), ring(o, HUB, s), ring(o, (BORE + HUB) / 2, s, 0.5), ring(o, HUB + 0.9 * s, 1.1 * s, 0.5), ring(o, RIM, h)]
    for centers, outer in ((POSTS, post), (PLAIN, PAD)):
        for c in centers:
            pts += [ring(c, hole, 0.9 * s), ring(c, outer, s), ring(c, (hole + outer) / 2, s, 0.5), ring(c, outer + s, 1.15 * s, 0.5)]
    pts = np.vstack(pts)

    gx, gy = np.meshgrid(np.arange(-60, 60, h), np.arange(-60, 60, 0.866 * h))
    gx[1::2] += h / 2
    grid = np.c_[gx.ravel(), gy.ravel()]
    from_center = np.hypot(*grid.T)
    keep = (from_center < RIM - 0.6 * h) & (from_center > HUB) & (cKDTree(pts).query(grid)[0] > 0.72 * h)
    for c in np.vstack([POSTS, PLAIN]):
        keep &= np.hypot(*(grid - c).T) > PAD
    pts = np.unique(np.vstack([pts, grid[keep]]).round(6), axis=0)

    tri = Delaunay(pts).simplices
    mid = pts[tri].mean(1)
    a, b = pts[tri[:, 1]] - pts[tri[:, 0]], pts[tri[:, 2]] - pts[tri[:, 0]]
    solid = (np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 2e-4) & (np.hypot(*mid.T) > BORE - 0.03)
    for c in np.vstack([POSTS, PLAIN]):
        solid &= np.hypot(*(mid - c).T) > 0.995 * hole
    return pts, np.sort(tri[solid], 1)


def solid_mesh(hole, post, post_height, h):
    # stack the triangles into prisms, cut every prism into 3 tetrahedra, then add mid-edge nodes
    pts, tri = flat_mesh(hole, post, h)
    mid = pts[tri].mean(1)
    in_hub = np.hypot(*mid.T) < HUB
    in_post = np.any([np.hypot(*(mid - c).T) < post for c in POSTS], axis=0)

    def slices(a, b):
        z = np.linspace(a, b, round((b - a) / LAYER) + 1)
        return list(zip(z[:-1], z[1:]))

    layers = [(a, b, np.ones(len(tri), bool)) for a, b in slices(-PLATE, PLATE)]
    for mask, height in ((in_hub, HUB_HEIGHT), (in_post, post_height)):
        for a, b in slices(0, height):
            layers += [(PLATE + a, PLATE + b, mask), (-PLATE - b, -PLATE - a, mask)]

    levels = np.unique(np.round([z for a, b, _ in layers for z in (a, b)], 6))
    tets = []
    for a, b, mask in layers:
        low = tri[mask] + len(pts) * np.searchsorted(levels, round(a, 6))
        up = tri[mask] + len(pts) * np.searchsorted(levels, round(b, 6))
        tets += [np.c_[low, up[:, 2]], np.c_[low[:, :2], up[:, 1:]], np.c_[low[:, :1], up]]
    tets = np.vstack(tets)
    X = np.c_[np.tile(pts, (len(levels), 1)), np.repeat(levels, len(pts))]
    used, index = np.unique(tets, return_inverse=True)
    X, tets = X[used], index.reshape(-1, 4)

    a, b, c = (X[tets[:, k]] - X[tets[:, 0]] for k in (1, 2, 3))
    flipped = np.einsum("ij,ij->i", np.cross(a, b), c) < 0
    tets[flipped] = tets[flipped][:, [0, 2, 1, 3]]

    edges, index = np.unique(np.sort(tets[:, EDGES].reshape(-1, 2), 1), axis=0, return_inverse=True)
    corners = len(X)
    return np.vstack([X, X[edges].mean(1)]), np.c_[tets, corners + index.reshape(-1, 6)], corners


def strain_matrix(X, T, L):
    # strain from the 30 node movements of each element, at barycentric point L
    dN = np.zeros((10, 4))
    dN[range(4), range(4)] = 4 * L - 1
    for k, (i, j) in enumerate(EDGES):
        dN[4 + k, i], dN[4 + k, j] = 4 * L[j], 4 * L[i]
    M = np.concatenate([np.ones((len(T), 1, 4)), X[T[:, :4]].transpose(0, 2, 1)], 1)
    x, y, z = np.moveaxis(np.einsum("ni,eij->enj", dN, np.linalg.inv(M)[:, :, 1:]), 2, 0)
    B = np.zeros((len(T), 6, 30))
    B[:, 0, 0::3], B[:, 1, 1::3], B[:, 2, 2::3] = x, y, z
    B[:, 3, 0::3], B[:, 3, 1::3] = y, x
    B[:, 4, 1::3], B[:, 4, 2::3] = z, y
    B[:, 5, 0::3], B[:, 5, 2::3] = z, x
    return B


def solve(name, h):
    hole, post, post_height = DISKS[name]
    X, T, corners = solid_mesh(hole, post, post_height, h)
    N = len(X)
    a, b, c = (X[T[:, k]] - X[T[:, 0]] for k in (1, 2, 3))
    V = np.einsum("ij,ij->i", np.cross(a, b), c) / 6

    # stiffness
    c1 = E / ((1 + NU) * (1 - 2 * NU))
    D = np.diag([c1 * (1 - NU)] * 3 + [c1 * (1 - 2 * NU) / 2] * 3)
    D[:3, :3] += c1 * NU * (1 - np.eye(3))
    K = coo_matrix((3 * N, 3 * N)).tocsr()
    g, o = 0.5854101966249685, 0.1381966011250105
    for i in range(0, len(T), 5000):
        t = T[i:i + 5000]
        Ke = 0
        for k in range(4):
            B = strain_matrix(X, t, np.where(np.arange(4) == k, g, o))
            Ke = Ke + np.einsum("eki,kl,elj,e->eij", B, D, B, V[i:i + 5000] / 4, optimize=True)
        dof = (t[:, :, None] * 3 + np.arange(3)).reshape(len(t), 30)
        rows, cols = np.repeat(dof, 30, 1).ravel(), np.tile(dof, (1, 30)).ravel()
        K = K + coo_matrix((Ke.ravel(), (rows, cols)), (3 * N, 3 * N)).tocsr()

    # outside faces
    faces = np.vstack([T[:, f] for f in ([0, 1, 2, 4, 5, 6], [0, 1, 3, 4, 8, 7], [1, 2, 3, 5, 9, 8], [0, 2, 3, 6, 9, 7])])
    _, first, count = np.unique(np.sort(faces[:, :3], 1), axis=0, return_index=True, return_counts=True)
    skin = faces[first[count == 1]]

    # the tendon presses evenly on the ring around its hole
    p = X[skin[:, :3]]
    mid = p.mean(1)
    pad = (np.ptp(p[:, :, 2], axis=1) < 1e-6) & (abs(mid[:, 2] - PLATE) < 1e-6) & (np.hypot(*(mid[:, :2] - PULLED).T) < PAD)
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)[pad] / 2
    f = np.zeros(3 * N)
    np.add.at(f, skin[pad][:, 3:] * 3 + 2, -(LOAD * area / area.sum() / 3)[:, None])

    # hold the center bore and solve
    held = np.hypot(X[:, 0], X[:, 1]) < BORE + 0.03
    free = np.flatnonzero(~np.repeat(held, 3))
    lu = splu(K[free][:, free].tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
    U = np.zeros(3 * N)
    U[free] = lu.solve(f[free])
    pushback = (K @ U - f).reshape(-1, 3)[held].sum(0)[2]

    # von Mises stress, averaged at the corners
    total, weight = np.zeros((N, 6)), np.zeros(N)
    for i in range(0, len(T), 5000):
        t, v = T[i:i + 5000], V[i:i + 5000]
        u = U.reshape(-1, 3)[t].reshape(len(t), 30)
        for k in range(4):
            stress = np.einsum("ij,ejk,ek->ei", D, strain_matrix(X, t, np.eye(4)[k]), u, optimize=True)
            np.add.at(total, t[:, k], stress * v[:, None])
            np.add.at(weight, t[:, k], v)
    x, y, z, xy, yz, xz = (total[:corners] / weight[:corners, None]).T
    vm = np.sqrt(0.5 * ((x - y) ** 2 + (y - z) ** 2 + (z - x) ** 2) + 3 * (xy ** 2 + yz ** 2 + xz ** 2))

    print(f"{name}: {len(T)} elements, volume {V.sum() / 1000:.2f} cm3, center pushes back {pushback:.1f} N, "
          f"sag {-U[2::3].min():.3f} mm, highest stress {vm.max():.2f} MPa")
    return X[:corners], skin[:, :3], vm


def draw(results, name="disk_stress.png", top=6.0):
    fig = plt.figure(figsize=(12, 4.4))
    colors = plt.get_cmap("turbo")
    for k, (disk, (X, F, vm)) in enumerate(results.items()):
        ax = fig.add_axes([0.44 * k, 0, 0.46, 0.94], projection="3d", computed_zorder=False)
        ax.add_collection3d(Poly3DCollection(X[F], facecolors=colors(np.clip(vm[F].mean(1) / top, 0, 1)), edgecolors="none", antialiased=False))
        ax.quiver(*PULLED, 34, 0, 0, -28, color="crimson", lw=3, zorder=10)
        ax.text(*PULLED, 37, f"{LOAD:.0f} N", ha="center", zorder=10)
        ax.set(xlim=(-52, 52), ylim=(-52, 52), zlim=(-24, 24), title=disk)
        ax.set_box_aspect((104, 104, 48), zoom=1.3)
        ax.view_init(38, -80)
        ax.set_axis_off()
    fig.colorbar(plt.cm.ScalarMappable(plt.Normalize(0, top), colors), cax=fig.add_axes([0.92, 0.15, 0.015, 0.7]), label="von Mises stress (MPa)")
    fig.savefig(name, dpi=150)
    print("saved", name)


if __name__ == "__main__":
    h = float(sys.argv[1]) if len(sys.argv) > 1 else 4.3
    draw({name: solve(name, h) for name in DISKS})
