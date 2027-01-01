"""
Vent près des côtes tunisiennes — A.C.I.S Marine / Météo Marine Tunisie (01/01/2027, accord de l'utilisateur).

Problème : la grille du fichier client (0,25°, 25 km) mélange la terre et la mer ; près de la côte le vent
annoncé est trop faible (3 nœuds en moyenne, mesuré avec le vent satellite).
Solution, sans rien changer dans les programmes : seuls les nœuds du fichier situés à terre ou à moins de 10 km
de la côte sont recalculés, pour que le vent lu en mer près de la côte soit le plus fort d'ICON-EU et d'ECMWF
pris sur leur grille d'origine. Jusqu'à 10 km : correction entière ; 10 à 20 km : elle diminue ; les nœuds du
large ne changent pas. Elle s'arrête avec ICON-EU (diminue de +96 h à +120 h).
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import time

import numpy as np

import grib2
import preparer_ecmwf as pe
import preparer_icon as pi
from grib2_ecrire import message

ICI = os.path.dirname(os.path.abspath(__file__))
PLEIN, FIN = 5.4, 10.8                      # milles de la côte : correction entière / nulle
RAPPEL = 0.05                               # retient les nœuds près de leur valeur d'origine
H_PLEIN, H_FIN = 96, 120


def _poids(c, la, lo):
    """Matrice d'interpolation bilinéaire des nœuds du champ c vers les points (comme dans les programmes)."""
    y, x = (la - c.lat1) / c.dlat, (lo - c.lon1) / c.dlon
    j, i = np.floor(y).astype(int), np.floor(x).astype(int)
    b, a = y - j, x - i
    m, r = np.zeros((len(la), c.ni * c.nj)), np.arange(len(la))
    for dj, di, w in ((0, 0, (1 - a) * (1 - b)), (0, 1, a * (1 - b)), (1, 0, (1 - a) * b), (1, 1, a * b)):
        m[r, (j + dj) * c.ni + i + di] += w
    return m


def _icon(ref, la, lo, heures):
    jour, hh = f"{ref:%Y-%m-%d}", f"{ref:%H}"
    lire = lambda v, h: pi._valeurs(pi._telecharger(pi.URL.format(var=v, jour=jour, hh=hh, h=h)))
    clat, clon = lire("CLAT", 0), lire("CLON", 0)
    if np.nanmax(np.abs(clat)) < 3.2:
        clat, clon = np.degrees(clat), np.degrees(clon)
    z = np.nonzero((clat > 32) & (clat < 39) & (clon > 7) & (clon < 13))[0]
    k = np.array([z[np.argmin(((clat[z] - a) ** 2) + ((clon[z] - o) * np.cos(np.radians(a))) ** 2)] for a, o in zip(la, lo)])
    with cf.ThreadPoolExecutor(8) as ex:
        v = list(ex.map(lambda t: lire(*t)[k], [(n, h) for h in heures for n in ("U_10M", "V_10M")]))
    return {h: (v[2 * i], v[2 * i + 1]) for i, h in enumerate(heures)}


def _ecmwf(ref, la, lo, heures):
    fin = time.time() + pe.DUREE_MAX_S
    base, run = pe.dernier_run(ref)
    dec = int((ref - run).total_seconds() // 3600)
    pas = [h for h in range(0, 145, 3) if dec - 3 < h <= max(heures) + dec + 3]

    def un(h):
        u = pe._url(base, run, h)
        pos = {x["param"]: x for x in (json.loads(l) for l in pe._lire(u + ".index", fin=fin).decode().splitlines() if l.strip())}
        return h, [pe._interpoler(pe._lire(u + ".grib2", (pos[n]["_offset"], pos[n]["_offset"] + pos[n]["_length"] - 1), fin), la, lo)
                   for n in ("10u", "10v")]
    with cf.ThreadPoolExecutor(6) as ex:
        ec = dict(ex.map(un, pas))
    out = {}
    for h in heures:
        x = h + dec
        a = max(q for q in pas if q <= x)
        b = min(q for q in pas if q >= x)
        w = 0 if a == b else (x - a) / (b - a)
        out[h] = tuple(ec[a][n] * (1 - w) + ec[b][n] * w for n in (0, 1))
    return out


def corriger(octets: bytes, log=print) -> bytes:
    P = json.load(open(os.path.join(ICI, "points_cotes.json")))
    la, lo, dist = np.array(P["points_mer"], float).T
    champs = [c for c in grib2.lire_octets(octets) if c.code in ("UGRD", "VGRD", "GUST")]
    V = {(c.code, int(round(c.echeance_h))): c for c in champs}
    c0 = next(c for c in champs if c.code == "UGRD")
    ref = c0.date_ref if c0.date_ref.tzinfo else c0.date_ref.replace(tzinfo=dt.timezone.utc)
    heures = sorted(h for n, h in V if n == "UGRD" and h < H_FIN)
    noeuds = np.array([int(round((a - c0.lat1) / c0.dlat)) * c0.ni + int(round((o - c0.lon1) / c0.dlon))
                       for a, o, _ in P["noeuds_cote"]])
    M = _poids(c0, la, lo)
    ML = M[:, noeuds]
    S = np.linalg.solve(ML.T @ ML + RAPPEL * np.eye(len(noeuds)), ML.T)
    voisins = ML > 0                                       # points de mer servis par chaque nœud de côte
    w = np.clip((FIN - dist) / (FIN - PLEIN), 0, 1)
    ic, ec = _icon(ref, la, lo, heures), _ecmwf(ref, la, lo, heures)
    neufs, controle = {}, []
    for h in heures:
        u, v = (np.array(V[(n, h)].valeurs, float) for n in ("UGRD", "VGRD"))
        cu, cv = M @ u, M @ v
        (iu, iv), (eu, ev) = ic[h], ec[h]
        fi, fe = np.hypot(iu, iv), np.hypot(eu, ev)
        fort = np.maximum(fi, fe)
        mu, mv = iu + eu, iv + ev
        opp = np.hypot(mu, mv) < 0.1 * np.maximum(fort, 0.1)          # vents presque opposés : direction du plus fort
        mu, mv = np.where(opp, np.where(fi >= fe, iu, eu), mu), np.where(opp, np.where(fi >= fe, iv, ev), mv)
        s = np.maximum(np.hypot(mu, mv), 1e-6)
        t = min(1.0, (H_FIN - h) / (H_FIN - H_PLEIN))
        nu = u[noeuds] + S @ (w * (mu / s * fort - cu))
        nv = v[noeuds] + S @ (w * (mv / s * fort - cv))
        # jamais plus fort que le plus fort vent des modèles (ou du fichier) autour du nœud
        plafond = np.maximum(np.where(voisins, np.maximum(fort, np.hypot(cu, cv))[:, None], 0).max(0), np.hypot(u[noeuds], v[noeuds]))
        r = np.minimum(1.0, plafond / np.maximum(np.hypot(nu, nv), 1e-6))
        u[noeuds] += t * (nu * r - u[noeuds])
        v[noeuds] += t * (nv * r - v[noeuds])
        f = np.hypot(u, v)
        controle.append((np.hypot(cu, cv), fi, fe, np.hypot(M @ u, M @ v)))
        if not np.isfinite(f).all() or f.max() > 60:
            raise RuntimeError(f"vent anormal à +{h} h")
        sortie = [(2, u, 103, 10), (3, v, 103, 10)]
        if ("GUST", h) in V:
            sortie.append((22, np.maximum(np.array(V[("GUST", h)].valeurs, float), f), 1, 0))
        for num, val, niv, haut in sortie:
            neufs[(float(h), num)] = message(0, 2, num, ref, h * 60, c0.lat1, c0.lon1, c0.dlat, c0.dlon, c0.ni, c0.nj,
                                             [float(x) for x in val], decimales=2, centre=98, niveau=niv, hauteur=haut)
    log(f"Côtes : {len(noeuds)} nœuds recalculés sur {c0.ni * c0.nj}, {len(neufs)} champs")
    if os.environ.get("CONTROLE"):
        np.savez_compressed(os.environ["CONTROLE"], c=np.array(controle, "f4"), la=la, lo=lo, dist=dist, heures=heures, run=f"{ref:%Y%m%d%H}")
    return pi.remplacer_vent(octets, neufs)


if __name__ == "__main__":
    import sys
    t0 = time.time()
    avant = open(sys.argv[1], "rb").read()
    apres = corriger(avant)
    if len(grib2.lire_octets(apres)) != len(grib2.lire_octets(avant)):
        raise SystemExit("nombre de champs différent")
    open(sys.argv[2], "wb").write(apres)
    print(f"{len(avant)} -> {len(apres)} octets, {time.time() - t0:.0f} s")
