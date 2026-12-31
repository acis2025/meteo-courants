"""Fichier d'essai : force = la plus forte des deux previsions (ICON-EU/GFS jusqu'a +120 h, ECMWF/GFS ensuite),
direction = moyenne des vecteurs, rafale = la plus forte. Rien n'est publie."""
import concurrent.futures as cf, datetime as dt, json, os
import numpy as np
import essai
from essai import ICI, KT, GFS, lire, bilin, champs_ec
import grib2, preparer_icon as pi
from grib2_ecrire import message
brut = open("Tunisie_1h.grb2", "rb").read()
rc = dt.datetime.strptime(open("run.txt").read().strip()[:10], "%Y%m%d%H"); ref = rc.replace(tzinfo=dt.timezone.utc)
g = pi.grille_du_vent(brut)
la = np.repeat([g["lat1"] + j * g["dlat"] for j in range(g["nj"])], g["ni"]); lo = np.tile([g["lon1"] + i * g["dlon"] for i in range(g["ni"])], g["nj"])
ch = {(c.code, int(c.echeance_h)): np.array([x or 0. for x in c.valeurs], float) for c in grib2.lire_octets(brut) if c.code in ("UGRD", "VGRD", "GUST")}
H = sorted(h for k, h in ch if k == "UGRD")
def gfs(h):
    u = GFS.format(j=f"{rc:%Y%m%d}", hh=f"{rc:%H}", h=h); L = lire(u + ".idx").decode().splitlines(); o = {}
    for k, l in enumerate(L):
        p = l.split(":")
        if (p[3], p[4]) in (("UGRD", "10 m above ground"), ("VGRD", "10 m above ground"), ("GUST", "surface")):
            o[p[3]] = bilin(lire(u, (int(p[1]), int(L[k + 1].split(":")[1]) - 1 if k + 1 < len(L) else "")), la, lo)
    return h, o
with cf.ThreadPoolExecutor(6) as ex: G = dict(ex.map(gfs, [h for h in H if h <= 120]))
re_ = rc.replace(hour=12 if rc.hour >= 12 else 0)
while True:
    try: champs_ec(re_, 360); break
    except Exception:
        re_ -= dt.timedelta(hours=12)
        if rc - re_ > dt.timedelta(days=2): raise
dec = int((rc - re_).total_seconds() // 3600)
pas = [h for h in list(range(0, 145, 3)) + list(range(150, 361, 6)) if h >= 120 + dec - 6]; E = {}
for h in pas:
    c, _ = champs_ec(re_, h, ("10u", "10v", "10fg", "10fg3")); E[h] = {("raf" if "fg" in n else n): bilin(o, la, lo) for n, o in c.items()}
def ec(h, n):
    if h in E: return E[h][n]
    a, b = max(x for x in pas if x < h), min(x for x in pas if x > h); w = (h - a) / (b - a)
    return E[a][n] * (1 - w) + E[b][n] * w
N, att, plus = {}, {}, {}
for h in H:
    A = [ch[("UGRD", h)], ch[("VGRD", h)]]; ra = ch.get(("GUST", h))
    if h <= 120: B = [G[h]["UGRD"], G[h]["VGRD"]]; rb = G[h].get("GUST")
    elif h + dec <= 360: B = [ec(h + dec, "10u"), ec(h + dec, "10v")]; rb = E[min(x for x in pas if x >= h + dec)].get("raf")
    else: continue
    fa, fb = np.hypot(*A), np.hypot(*B); f = np.maximum(fa, fb)
    mu, mv = A[0] + B[0], A[1] + B[1]; n = np.hypot(mu, mv); petit = n < .1 * np.maximum(f, .1)
    mu = np.where(petit, np.where(fa >= fb, A[0], B[0]), mu); mv = np.where(petit, np.where(fa >= fb, A[1], B[1]), mv); n = np.maximum(np.hypot(mu, mv), 1e-6)
    u, v = mu / n * f, mv / n * f; att[h] = f; plus[h] = round(float(np.mean(f - fa) * KT), 1)
    L = [(2, u, 103, 10), (3, v, 103, 10)]
    if ra is not None: L.append((22, np.maximum(np.maximum(ra, rb if rb is not None else 0), f), 1, 0))
    for num, val, niv, ht in L:
        N[(float(h), num)] = message(0, 2, num, ref, h * 60, g["lat1"], g["lon1"], g["dlat"], g["dlon"], g["ni"], g["nj"], [float(x) for x in val], decimales=2, centre=98 if h > 120 else 78, niveau=niv, hauteur=ht)
fic = pi.remplacer_vent(brut, N); open(os.path.join(ICI, "ESSAI_Tunisie_max.grb2"), "wb").write(fic)
C = {(c.code, int(c.echeance_h)): np.array(c.valeurs, float) for c in grib2.lire_octets(fic) if c.code in ("UGRD", "VGRD")}
R = {"run": f"{rc:%Y%m%d%H}", "ecmwf": f"{re_:%Y%m%d%H}", "champs": len(N), "taille": [len(brut), len(fic)], "ecart_max_kt": float(max(np.max(np.abs(np.hypot(C[("UGRD", h)], C[("VGRD", h)]) - att[h])) for h in att) * KT),
     "vent_max_kt": float(max(f.max() for f in att.values()) * KT), "hausse_moyenne_kt": {h: plus[h] for h in plus if h % 24 == 0}}
json.dump(R, open(os.path.join(ICI, "resultats_max.json"), "w")); print(R)
