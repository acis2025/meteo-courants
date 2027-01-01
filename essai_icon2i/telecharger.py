"""ESSAI (branche essai-icon2i) : vent prevu 1, 2 et 3 jours avant par ICON-2I, ICON-EU, ECMWF et GFS aux points
ou le satellite a mesure le vent. Lecture seule, rien n'est publie."""
import datetime as dt, json, os, time, urllib.error, urllib.parse, urllib.request
import numpy as np
ICI = os.path.dirname(os.path.abspath(__file__))
Z = np.load(os.path.join(ICI, "satellite.npz")); W, LA, LO = Z["W"].astype(float), Z["LA"], Z["LO"]
MODELES = {"icon2i": "italia_meteo_arpae_icon_2i", "icon": "icon_eu", "ecmwf": "ecmwf_ifs", "gfs": "gfs_global"}
E0 = dt.datetime(1990, 1, 1)
D1, D2 = (E0 + dt.timedelta(hours=f(W[:, 2]) + .5) for f in (np.min, np.max))
pts = sorted({int(p) for p in W[:, 1]})
VARS = [f"{v}_previous_day{j}" for j in (1, 2, 3) for v in ("wind_speed_10m", "wind_direction_10m")]
R, V = {"points": len(pts), "periode": [str(D1), str(D2)], "erreurs": [], "grille": {}}, {}


def lire(url):
    for k in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "essai-meteo-acis"}), timeout=120).read())
        except urllib.error.HTTPError as e:
            m = e.read()[:300].decode("utf-8", "replace")
            if e.code != 429 or k == 4: raise RuntimeError(f"{e.code} {m}")
            time.sleep(65)


for nom, m in MODELES.items():
    for k in range(0, len(pts), 25):
        q = pts[k:k + 25]
        try:
            js = lire("https://previous-runs-api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
                "latitude": ",".join(f"{LA[p]:.2f}" for p in q), "longitude": ",".join(f"{LO[p]:.2f}" for p in q),
                "hourly": ",".join(VARS), "models": m, "wind_speed_unit": "ms", "start_date": f"{D1:%Y-%m-%d}", "end_date": f"{D2:%Y-%m-%d}",
                "timezone": "UTC", "cell_selection": "nearest"}))
            for p, x in zip(q, js if isinstance(js, list) else [js]):
                R["grille"].setdefault(nom, []).append([float(LA[p]), float(LO[p]), x["latitude"], x["longitude"]])
                H = x["hourly"]
                V[nom, p] = {t[:13]: [H[v][i] for v in VARS] for i, t in enumerate(H["time"])}
        except Exception as e:
            R["erreurs"].append(f"{nom} {k}: {e}"[:400])
        time.sleep(15)
X = np.full((len(W), 5 + 6 * len(MODELES)), np.nan); X[:, :5] = W[:, :5]
for n, w in enumerate(W):
    t = (E0 + dt.timedelta(hours=w[2] + .5)).strftime("%Y-%m-%dT%H")
    for i, nom in enumerate(MODELES):
        v = V.get((nom, int(w[1])), {}).get(t)
        if v: X[n, 5 + 6 * i:11 + 6 * i] = [np.nan if a is None else a for a in v]
R["remplis"] = {nom: np.isfinite(X[:, 5 + 6 * i:11 + 6 * i]).sum(0).tolist() for i, nom in enumerate(MODELES)}
np.savez_compressed(os.path.join(ICI, "previsions.npz"), X=X.astype("f4"), LA=LA, LO=LO)
json.dump(R, open(os.path.join(ICI, "telecharger.json"), "w"), indent=0)
print(R["remplis"], R["erreurs"])
