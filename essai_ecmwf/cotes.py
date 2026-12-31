"""CONTROLE EN MER (branche essai-ecmwf) : previsions GFS / ECMWF / ICON-EU contre le vent mesure en mer par satellite
(diffusiometres, Copernicus Marine WIND_GLO_PHY_L3_NRT_012_002). Lecture seule, rien n'est publie."""
import concurrent.futures as cf, datetime as dt, json, os, re, sys, time, traceback, urllib.parse
import numpy as np
from essai import champs_ec, champs_gfs, bilin, lire, ICI
from global_land_mask import globe
def bande():
    la, lo = np.arange(33.0, 37.7, .01), np.arange(8.3, 11.9, .01)
    A, B = np.meshgrid(la, lo, indexing="ij"); c = np.argwhere(globe.is_land(A, B)); ca, co = la[c[:, 0]], lo[c[:, 1]]
    out = []
    for x in np.arange(33.0625, 37.7, .125):
        for y in np.arange(8.3125, 11.9, .125):
            if not globe.is_land(x, y):
                d = np.min(np.hypot((ca - x) * 60, (co - y) * 60 * np.cos(np.radians(x))))
                if d <= 20: out.append((x, y, d))
    return np.array(out).T
LA, LO, DIST = bande()
# les 4 noeuds de la grille client (0,25 deg) autour de chaque point
NA = np.concatenate([np.floor(LA * 4) / 4 + i * .25 for i in (0, 0, 1, 1)]); NO = np.concatenate([np.floor(LO * 4) / 4 + j * .25 for j in (0, 1, 0, 1)])
FA, FO = LA * 4 % 1, LO * 4 % 1
PO = np.array([(1 - FA) * (1 - FO), (1 - FA) * FO, FA * (1 - FO), FA * FO])
def grille_client(o): return (bilin(o, NA, NO).reshape(4, -1) * PO).sum(0)
AUJ = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0, microsecond=0)
RUNS = [AUJ - dt.timedelta(days=k) for k in range(1, 38)]


def tache(t):
    m, r, h = t
    try:
        c = champs_ec(r, h)[0] if m == "ecmwf" else champs_gfs(r, h)
        return t, np.array([f(c[n], *x) for f, x in ((bilin, (LA, LO)), (grille_client, ())) for n in ("10u", "10v")], dtype="f4")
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
                a = np.abs(la - LA[p]) <= .07; b = np.abs(lo - LO[p]) <= .07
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
    json.dump(R, open(os.path.join(ICI, "cotes.json"), "w"), indent=1, default=str)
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
                return (np.nan,) * 4 if A is None or B is None else tuple(A[:, p] * (1 - w) + B[:, p] * w)
            M.append((s, p, h, ir, L, x, y, *val("ecmwf", r, a), *val("gfs", r, a), *val("ecmwf", r - dt.timedelta(days=1), a + 24)))
    V = {}
    pts = sorted({int(o[1]) for o in obs}); R["points"] = len(pts)
    noeuds = sorted({(NA[k * len(LA) + p], NO[k * len(LA) + p]) for p in pts for k in range(4)}); R["noeuds"] = len(noeuds)
    lieux = [(round(LA[p], 4), round(LO[p], 4)) for p in pts] + [(round(a, 4), round(b, 4)) for a, b in noeuds]
    for nom, m in {"icon": "icon_eu", "ecmwf": "ecmwf_ifs", "gfs": "gfs_global"}.items():
        for k in range(0, len(lieux), 50):
            q = lieux[k:k + 50]
            for essai in range(3):
                try:
                    js = json.loads(lire("https://previous-runs-api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                        "latitude": ",".join(str(x[0]) for x in q), "longitude": ",".join(str(x[1]) for x in q),
                        "hourly": "wind_speed_10m_previous_day1,wind_direction_10m_previous_day1", "models": m, "wind_speed_unit": "ms",
                        "start_date": f"{RUNS[-1]:%Y-%m-%d}", "end_date": f"{AUJ:%Y-%m-%d}", "timezone": "UTC", "cell_selection": "nearest", "elevation": ",".join("nan" for _ in q)})))
                    for x, z in zip(q, js):
                        H = z["hourly"]
                        for t, a, b in zip(H["time"], H["wind_speed_10m_previous_day1"], H["wind_direction_10m_previous_day1"]):
                            if a is not None and b is not None:
                                V[(nom, x, t[:13])] = (-a * np.sin(np.radians(b)), -a * np.cos(np.radians(b)))
                    time.sleep(25); break
                except Exception as e:
                    R.setdefault("openmeteo_erreurs", []).append(nom + str(e)[:150]); time.sleep(65)
    W = []
    n = len(LA)
    for s, p, h, x, y in obs:
        t = (e0 + dt.timedelta(hours=h + .5)).strftime("%Y-%m-%dT%H"); p = int(p)
        l = [float(s), p, h, x, y]
        for nom in ("icon", "ecmwf", "gfs"):
            d = V.get((nom, (round(LA[p], 4), round(LO[p], 4)), t), (np.nan, np.nan))
            g = [V.get((nom, (round(NA[k * n + p], 4), round(NO[k * n + p], 4)), t), (np.nan, np.nan)) for k in range(4)]
            l += [*d, *(PO[:, p] @ np.array(g))]
        W.append(l)
    np.savez_compressed(os.path.join(ICI, "cotes.npz"), M=np.array(M, "f4"), W=np.array(W, "f4"), LA=LA, LO=LO, DIST=DIST)
    R["paires"], R["paires_veille"], R["duree_s"] = len(M), len(W), round(time.time() - t0)
    json.dump(R, open(os.path.join(ICI, "cotes.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    try: main()
    except Exception: open(os.path.join(ICI, "cotes_erreur.txt"), "w").write(traceback.format_exc()); print(traceback.format_exc())
