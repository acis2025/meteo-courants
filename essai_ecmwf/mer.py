"""CONTROLE EN MER (branche essai-ecmwf) : previsions GFS / ECMWF / ICON-EU contre le vent mesure en mer par satellite
(diffusiometres, Copernicus Marine WIND_GLO_PHY_L3_NRT_012_002). Lecture seule, rien n'est publie."""
import concurrent.futures as cf, datetime as dt, json, os, re, sys, time, traceback, urllib.parse
import numpy as np
from essai import champs_ec, champs_gfs, bilin, lire, ICI
LA, LO = [x.ravel() for x in np.meshgrid(np.arange(31, 39.01, .5), np.arange(7, 14.01, .5), indexing="ij")]
AUJ = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
RUNS = [AUJ - dt.timedelta(days=k) for k in range(1, 38)]


def tache(t):
    m, r, h = t
    try:
        c = champs_ec(r, h)[0] if m == "ecmwf" else champs_gfs(r, h)
        return t, np.array([bilin(c["10u"], LA, LO), bilin(c["10v"], LA, LO)], dtype="f4")
    except Exception as e:
        return t, f"{type(e).__name__}: {e}"[:150]


def satellites(R):
    import copernicusmarine as cm
    ids = set()
    def fouille(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "dataset_id" and isinstance(v, str): ids.add(v)
                else: fouille(v)
        elif isinstance(x, list):
            for v in x: fouille(v)
    d = cm.describe(product_id="WIND_GLO_PHY_L3_NRT_012_002", disable_progress_bar=True)
    fouille(json.loads(d.model_dump_json()))
    R["jeux"] = sorted(ids)
    fins = {}
    for i in ids:                             # la maille la plus fine de chaque satellite
        g = re.search(r"l3-(.+)-(asc|des)-([\d.]+)deg", i)
        if g: fins.setdefault(g.group(1, 2), []).append((float(g.group(3)), i))
    obs = []
    for cle, l in sorted(fins.items()):
        i = min(l)[1]
        try:
            ds = cm.open_dataset(dataset_id=i, minimum_longitude=6.5, maximum_longitude=14.5, minimum_latitude=30.5, maximum_latitude=39.5,
                                 start_datetime=RUNS[-1], end_datetime=AUJ).load()
        except Exception as e:
            R.setdefault("jeux_non_lus", {})[i] = str(e)[:140]; continue
        R.setdefault("variables", {})[i] = {v: str(ds[v].attrs.get("standard_name", "")) + " | " + str(ds[v].attrs.get("units", "")) for v in ds.data_vars}
        u, v = ds["eastward_wind"].values, ds["northward_wind"].values
        tm = ds["measurement_time"].values
        la, lo = ds["latitude"].values, ds["longitude"].values
        n0 = len(obs)
        for k in range(u.shape[0]):
            for p in range(len(LA)):
                a = np.abs(la - LA[p]) <= .13; b = np.abs(lo - LO[p]) <= .13
                x = u[k][np.ix_(a, b)].ravel(); y = v[k][np.ix_(a, b)].ravel(); z = tm[k][np.ix_(a, b)].ravel()
                ok = np.isfinite(x) & np.isfinite(y) & ~(np.isnat(z) if z.dtype.kind == "M" else ~np.isfinite(z))
                if not ok.any(): continue
                q = z[ok][0]
                h = (q - np.datetime64("1990-01-01")) / np.timedelta64(1, "h") if z.dtype.kind == "M" else float(q) / 3600
                obs.append((sorted(fins).index(cle), p, float(h), float(x[ok].mean()), float(y[ok].mean())))
        R.setdefault("mesures_par_satellite", {})[i] = len(obs) - n0
    return np.array(obs)


def main():
    R, t0 = {}, time.time()
    obs = satellites(R); R["mesures"] = len(obs); print(R, flush=True)
    json.dump(R, open(os.path.join(ICI, "mer.json"), "w"), indent=1, default=str)
    if not len(obs): return
    T = [(m, r, h) for r in RUNS for h in range(0, 241, 6) for m in ("ecmwf", "gfs") if r + dt.timedelta(hours=h) <= AUJ + dt.timedelta(hours=6)]
    P, E = {}, {}
    with cf.ProcessPoolExecutor(8) as ex:
        for t, v in ex.map(tache, T, chunksize=4):
            if isinstance(v, str): E[v] = E.get(v, 0) + 1
            else: P[t] = v
    R["demandes"], R["lues"], R["erreurs"] = len(T), len(P), E
    M = []
    e0 = dt.datetime(1990, 1, 1)
    for s, p, h, x, y in obs:
        t = e0 + dt.timedelta(hours=h); p = int(p)
        for ir, r in enumerate(RUNS):
            L = (t - r).total_seconds() / 3600
            if not 0 <= L < 240: continue
            a = int(L // 6) * 6; w = (L - a) / 6
            def val(m, rr, a):
                A, B = P.get((m, rr, a)), P.get((m, rr, a + 6))
                return (np.nan, np.nan) if A is None or B is None else tuple(A[:, p] * (1 - w) + B[:, p] * w)
            M.append((s, p, h, ir, L, x, y, *val("ecmwf", r, a), *val("gfs", r, a), *val("ecmwf", r - dt.timedelta(days=1), a + 24)))
    V = {}
    pts = sorted({int(o[1]) for o in obs}); R["points"] = len(pts)
    for nom, m in {"icon": "icon_eu", "ecmwf": "ecmwf_ifs", "gfs": "gfs_global"}.items():
        for k in range(0, len(pts), 50):
            q = pts[k:k + 50]
            try:
                js = json.loads(lire("https://previous-runs-api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                    "latitude": ",".join(f"{LA[p]:.2f}" for p in q), "longitude": ",".join(f"{LO[p]:.2f}" for p in q),
                    "hourly": "wind_speed_10m_previous_day1,wind_direction_10m_previous_day1", "models": m, "wind_speed_unit": "ms",
                    "start_date": f"{RUNS[-1]:%Y-%m-%d}", "end_date": f"{AUJ:%Y-%m-%d}", "timezone": "UTC", "cell_selection": "nearest"})))
                for p, x in zip(q, js):
                    H = x["hourly"]
                    for t, a, b in zip(H["time"], H["wind_speed_10m_previous_day1"], H["wind_direction_10m_previous_day1"]):
                        if a is not None and b is not None: V[(nom, p, t[:13])] = (a, b)
                time.sleep(20)
            except Exception as e:
                R.setdefault("openmeteo_erreurs", []).append(nom + str(e)[:150])
    W = []
    for s, p, h, x, y in obs:
        t = (e0 + dt.timedelta(hours=h + .5)).strftime("%Y-%m-%dT%H")
        if all((n, int(p), t) in V for n in ("icon", "ecmwf", "gfs")):
            W.append((s, p, h, x, y, *V[("icon", int(p), t)], *V[("ecmwf", int(p), t)], *V[("gfs", int(p), t)]))
    np.savez_compressed(os.path.join(ICI, "mer.npz"), M=np.array(M, "f4"), W=np.array(W, "f4"), LA=LA, LO=LO)
    R["paires"], R["paires_veille"], R["duree_s"] = len(M), len(W), round(time.time() - t0)
    json.dump(R, open(os.path.join(ICI, "mer.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    try: main()
    except Exception: open(os.path.join(ICI, "mer_erreur.txt"), "w").write(traceback.format_exc()); print(traceback.format_exc())
