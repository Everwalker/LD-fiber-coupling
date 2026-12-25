"""Offline, run python opt_rev.py validate|existing|limit."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "results"
Z = 376.730313668
K = 2*np.pi/1.45
C, S = np.cos(np.deg2rad(3.6)), np.sin(np.deg2rad(3.6))
TH = np.sin(np.deg2rad([20., 6.]))
WAISTS = {"existing": np.array([1., 2.5]), "limit": 2/(K*TH)}


def weights(v, lo, hi):
    # Both boundary nodes and cell-centred samples are supported.
    return np.diff(np.r_[lo, (v[:-1]+v[1:])/2, hi])


def load(path):
    with np.load(path) as data:
        x, y, z, r = (data[key] for key in ("x", "y", "z", "r"))
    if r.shape != (4, x.size, y.size, z.size) or any(
            v.ndim != 1 or np.any(np.diff(v) <= 0) for v in (x, y, z)):
        raise ValueError("Expected ascending x,y,z and r[4,nx,ny,nz]")
    # div(Erev x Hsrc - Esrc x Hrev) = -Erev.J + Hrev.M
    # Choosing opposite global amplitude phase gives Erev.J - Hrev.M.
    # h_y=-1, p_z=C => Jz=psi/Z, My=-C*psi. No conjugation.
    field = r[1]/Z + C*r[2]
    if not np.isfinite(field).all():
        raise ValueError("Nonfinite Ez or Hy")
    field *= (0.25e-12 * weights(y, 0, 12)[:, None] * weights(z, -12, 12))
    return x, y, z, field


def amplitude(y, z, field, waist, offsets, dz):
    # On x=x_src: u_d=S*(z-dz), u_s=C*(z-dz).
    beta = -np.sqrt(np.maximum(0, (K*TH*waist)**2-4))/waist**2
    qf, qs = 0.5j*K/(waist**-2 - 0.5j*beta)
    e0 = 1e6*np.sqrt(4*Z/(np.pi*np.prod(waist)))
    t = z-dz
    d = S*t
    slow = (e0*np.sqrt(qf/(qf+d))*np.sqrt(qs/(qs+d))
            * np.exp(-1j*K*(d + (C*t)**2/(2*(qs+d)))))
    # Ez,Hy even in y. Fold the translated source, including at y=0.
    a = -0.5j*K/(qf+d)
    u = np.asarray(offsets)[:, None, None]
    v = y[:, None]
    psi = slow*(np.exp(a*(v-u)**2) + np.exp(a*(v+u)**2))
    return np.einsum("ijk,ljk->il", field, psi)


def efficiency(x, y, z, field, waist, point):
    dx, dy, dz = point
    i = x.searchsorted(dx)
    if i < len(x) and x[i] == dx:
        return float(abs(amplitude(y, z, field[i:i+1], waist, [dy], dz)[0, 0])**2)
    # Interpolate power locally to avoid aliasing longitudinal carrier phase.
    start = max(0, min(i-2, len(x)-4))
    sl = slice(start, start+4)
    p = abs(amplitude(y, z, field[sl], waist, [dy], dz)[:, 0])**2
    return float(CubicSpline(x[sl], p, extrapolate=False)(dx))


def validate(data, reference):
    rows = []
    for row in reference:
        dx = float(row["dist_x_um"])
        ref = float(row["eta_HE11_1W"])
        eta = efficiency(*data, WAISTS["existing"], (dx, 0., 0.))
        rows.append((dx, eta, ref, eta-ref))
    header = "x_um,eta_reverse,eta_forward,delta"
    print(header)
    for row in rows:
        print(*row, sep=",")
    np.savetxt(OUT/"validation.csv", rows, delimiter=",", header=header, comments="")


def optimize(data, name):
    x, y, z, field = data
    waist = WAISTS[name]
    grid = np.linspace(-5, 5, 21)
    # Evaluate nonnegative y only, reflect exact symmetry.
    half = np.stack([abs(amplitude(y, z, field, waist, grid[10:], dz))**2
                     for dz in grid], axis=-1)
    cube = half[:, np.abs(np.arange(-10, 11)), :]
    i, j, k = np.unravel_index(cube.argmax(), cube.shape)
    seed = [x[i], grid[j], grid[k]]
    best=np.array(seed)
    peak=cube.max()
    for a in np.argsort(cube.max(axis=(1,2)))[-12:]:
        b,c=np.unravel_index(cube[a].argmax(),cube[a].shape)
        result=minimize(lambda p:-efficiency(*data,waist,p),[x[a],grid[b],grid[c]],
                        method="L-BFGS-B", bounds=[(3,20),(-5,5),(-5,5)],
                        options={"gtol":1e-8,"ftol":1e-12})
        if -result.fun>peak:
            peak=-result.fun
            best=result.x.copy()
    if abs(best[1])<1e-5:best[1]=0.
    dx, dy, dz = best
    eta = efficiency(*data, waist, best)
    summary = dict(waists_um=waist.tolist(), coarse_xyz_um=seed,
                   coarse_eta=float(cube.max()), xyz_um=best.tolist(), eta_1W=eta)
    # Exact optimal fixed coordinate for each slice.
    def plane(ys, zs):
        return np.stack([abs(amplitude(y, z, field, waist, ys, t))**2
                         for t in zs], axis=-1)
    def at_x(values):
        index = max(0, min(x.searchsorted(dx)-2, len(x)-4))
        sl = slice(index, index+4)
        return CubicSpline(x[sl], values[sl])(dx)
    np.savez(OUT/(name+".npz"), x=x, y=grid, z=grid, eta_xyz=cube,
             xyz_um=best, eta_1W=eta, eta_xy=plane(grid, [dz])[:, :, 0],
             eta_xz=plane([dy], grid)[:, 0, :], eta_yz=at_x(cube))
    report = json.dumps(summary, indent=2)
    (OUT/(name+".json")).write_text(report, encoding="utf8")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["validate", *WAISTS])
    mode = parser.parse_args().mode
    path = OUT/"rev.npz"
    if not path.exists():
        parser.error(f"Missing {path}")
    data = load(path)
    OUT.mkdir(parents=True, exist_ok=True)
    if mode == "validate":
        with (ROOT/"reference.csv").open(encoding="utf-8-sig") as f:
            refs = {float(r["dist_x_um"]): r for r in csv.DictReader(f)}
        validate(data, [refs[d] for d in (8, 10, 12, 14, 16)])
    else:
        if not np.allclose(data[0][[0, -1]], [3, 20], rtol=0, atol=1e-9):
            parser.error("Optimization needs x covering 3..20 um")
        optimize(data, mode)
