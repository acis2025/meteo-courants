"""
Semaine de contrôle du vent près des côtes (branche essai-vent-cotes, RIEN chez les clients).
  garder  : réduit le contrôle d'un run (vent actuel / corrigé / ICON-EU / ECMWF aux points de mer) et le range dans suivi/
  mesurer : compare les runs rangés au vent mesuré par satellite (Copernicus Marine, lecture seule) -> suivi/resultats.json
Le vent jugé est celui de la veille : le run le plus récent qui a au moins 12 h d'avance sur la mesure.
"""
import concurrent.futures as cf
import datetime as dt
import glob
import json
import os
import re
import sys

import numpy as np

KT = 1.943844
E0 = dt.datetime(1990, 1, 1)
ICI = os.path.dirname(os.path.abspath(__file__))
SUIVI = os.path.join(ICI, "suivi")


def garder(brut):
    z = np.load(brut)
    run = str(z["run"])
    if os.path.exists(os.path.join(SUIVI, f"run_{run}.npz")):
        print("Run", run, "déjà rangé")
        return
    la, lo, h = z["la"], z["lo"], z["heures"]
    p = (np.round((la - 33.03125) / .0625).astype(int) % 2 == 0) & (np.round((lo - 8.28125) / .0625).astype(int) % 2 == 0)
    t = h <= 48
    os.makedirs(SUIVI, exist_ok=True)
    np.savez_compressed(os.path.join(SUIVI, f"run_{run}.npz"), c=z["c"][t][:, :, p].astype("f2"), la=la[p], lo=lo[p],
                        dist=z["dist"][p], heures=h[t])


def satellites(la, lo, debut, fin, R):
    import copernicusmarine as cm
    ids = set()

    def fouille(x):
        for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ()):
            fouille(v)
        if isinstance(x, dict) and isinstance(x.get("dataset_id"), str):
            ids.add(x["dataset_id"])
    fouille(json.loads(cm.describe(product_id="WIND_GLO_PHY_L3_NRT_012_002", disable_progress_bar=True).model_dump_json()))
    fins = {}
    for i in ids:                                       # la maille la plus fine de chaque satellite
        g = re.search(r"l3-(.+)-(asc|des)-([\d.]+)deg", i)
        if g:
            fins.setdefault(g.group(1, 2), []).append((float(g.group(3)), i))
    def lire(l):
        """Un satellite : (nom, dernier jour en ligne, mesures) ; une erreur n'arrête pas les autres."""
        i, obs = min(l)[1], []
        try:
            ds = cm.open_dataset(dataset_id=i, minimum_longitude=7.5, maximum_longitude=12.8, minimum_latitude=32.3,
                                 maximum_latitude=38.4)
            dernier = str(ds["time"].values.max())[:10]
            ds = ds[["eastward_wind", "northward_wind", "measurement_time"]].sel(time=slice(np.datetime64(debut), np.datetime64(fin)))
            if not ds.sizes["time"]:
                return i, dernier, obs
            ds = ds.load()
            u, v, tm = ds["eastward_wind"].values, ds["northward_wind"].values, ds["measurement_time"].values
            a, b = ds["latitude"].values, ds["longitude"].values
        except Exception as e:                          # noqa: BLE001
            return i, "erreur : " + str(e)[:120], obs
        for p in range(len(la)):
            s = np.ix_(np.abs(a - la[p]) <= .07, np.abs(b - lo[p]) <= .07)
            for k in range(u.shape[0]):
                x, y, z = u[k][s].ravel(), v[k][s].ravel(), tm[k][s].ravel()
                ok = np.isfinite(x) & np.isfinite(y) & ~(np.isnat(z) if z.dtype.kind == "M" else ~np.isfinite(z))
                if ok.any():
                    q = z[ok][0]
                    h = (q - np.datetime64("1990-01-01")) / np.timedelta64(1, "h") if z.dtype.kind == "M" else float(q) / 3600
                    obs.append((p, float(h), float(np.hypot(x[ok].mean(), y[ok].mean()))))
        return i, dernier, obs

    tout = []
    with cf.ThreadPoolExecutor(6) as ex:
        for i, dernier, obs in ex.map(lire, [l for _, l in sorted(fins.items())]):
            R.setdefault("satellites", {})[i] = {"dernier_jour_en_ligne": dernier, "mesures": len(obs)}
            tout += obs
    return np.array(tout).reshape(-1, 3)


def mesurer():
    runs = {}
    for f in sorted(glob.glob(os.path.join(SUIVI, "run_*.npz"))):
        z = np.load(f)
        r = dt.datetime.strptime(f[-14:-4], "%Y%m%d%H")
        runs[(r - E0).total_seconds() / 3600] = {k: z[k] for k in z.files}
    z = next(iter(runs.values()))
    la, lo, D = z["la"], z["lo"], z["dist"]
    R = {"runs": len(runs), "fait_le": f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC"}
    obs = satellites(la, lo, E0 + dt.timedelta(hours=min(runs)) - dt.timedelta(days=3), dt.datetime.now(dt.timezone.utc).replace(tzinfo=None), R)
    X = []
    for p, h, o in obs:
        t = [r for r in runs if 12 <= h - r <= 47]
        if t:
            r = max(t)
            i = list(runs[r]["heures"]).index(int(round(h - r)))
            c = runs[r]["c"][i, :, int(p)].astype(float)
            X.append((int(p), h, o * KT, c[0] * KT, c[3] * KT, max(c[1], c[2]) * KT))
    R["mesures_lues"], R["comparaisons"] = len(obs), len(X)
    if X:
        X = np.array(X)
        d, lat, lon, o = D[X[:, 0].astype(int)], la[X[:, 0].astype(int)], lo[X[:, 0].astype(int)], X[:, 2]
        R["periode"] = [f"{E0 + dt.timedelta(hours=q):%d/%m %H:%M}" for q in (X[:, 1].min(), X[:, 1].max())]
        zones = {"tout": d >= 0, "Gabes": lat < 34.9, "Sahel": (lat >= 34.9) & (lat < 36.1),
                 "Kelibia-Hammamet": (lat >= 36.1) & (lon > 10.6), "Goulette-Bizerte": (lat >= 36.1) & (lon <= 10.6)}
        R["resultats"] = {}
        for nz, mz in zones.items():
            for nd, a, b in (("0-10 km", 0, 5.4), ("10-20 km", 5.4, 10.8), ("20-37 km", 10.8, 99)):
                m = mz & (d >= a) & (d < b)
                if m.sum() < 20:
                    continue
                q, s = o[m], {"n": int(m.sum()), "mesures_15_et_plus": int((o[m] >= 15).sum())}
                for nom, col in (("actuel", 3), ("corrige", 4)):
                    x = X[m, col]
                    s[nom] = {"ecart": round(float(abs(x - q).mean()), 2), "biais": round(float((x - q).mean()), 2),
                              "annonces_15": round(float(100 * (x[q >= 15] >= 15).mean())) if (q >= 15).any() else None,
                              "fausses_15": round(float(100 * (q[x >= 15] < 15).mean())) if (x >= 15).any() else None}
                R["resultats"][f"{nz} {nd}"] = s
    json.dump(R, open(os.path.join(SUIVI, "resultats.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps(R, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    garder(sys.argv[2]) if sys.argv[1] == "garder" else mesurer()
