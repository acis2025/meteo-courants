"""
Vent ECMWF (IFS 0,1°, données ouvertes) pour le robot météo — A.C.I.S Marine / Météo Marine Tunisie.

Vent = MOYENNE de deux modèles : ICON-EU et ECMWF jusqu'à +120 h, puis ECMWF et GFS (GFS seul quand ECMWF s'arrête).
  force     : moyenne des deux forces (vent le plus probable)
  direction : moyenne des deux vecteurs (celle du plus fort si les deux vents sont presque opposés)
  rafales   : la plus forte des deux (marge de prudence)
Remplace la règle « le plus fort des deux » du 31/12/2026, qui gardait trop de marins au port pour rien.
Mesuré avec le vent satellite, à 10 km des côtes et plus (5 semaines) : voir COORDINATION.md, 31/12.

Seuls les runs ECMWF de 00 h et 12 h UTC vont jusqu'à +360 h ; ils sont prêts environ 9 h 40 après leur heure :
le robot prend le dernier prêt, de 12 h plus vieux au maximum que le run publié. Sinon, ou en cas de panne,
le vent reste comme avant (ICON-EU puis GFS).
Données : ECMWF, licence CC BY 4.0 — source à citer ; valeurs modifiées (combinées) par A.C.I.S Marine.
"""
import concurrent.futures as cf
import datetime as dt
import json
import time
import urllib.request

import numpy as np

import grib2
from grib2_ecrire import message
from preparer_icon import remplacer_vent

BASES = ("https://storage.googleapis.com/ecmwf-open-data", "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com")
RAFALES = ("10fg", "10fg3")                 # « 10fg3 » jusqu'à +144 h, « 10fg » ensuite
RETARD_MAX_H = 12
DUREE_MAX_S = 600                           # au-delà : on garde le vent sans ECMWF (la météo ne doit pas attendre)


def _lire(url: str, plage=None, fin: float = None) -> bytes:
    der = None
    for k in range(3):
        if fin and time.time() > fin:
            raise RuntimeError("ECMWF trop lent")
        try:
            r = urllib.request.Request(url, headers={"User-Agent": "robot-meteo-acis"})
            if plage:
                r.add_header("Range", f"bytes={plage[0]}-{plage[1]}")
            with urllib.request.urlopen(r, timeout=60) as f:
                d = f.read()
            if plage and len(d) != plage[1] - plage[0] + 1:
                raise RuntimeError("fichier coupé")
            return d
        except Exception as e:              # noqa: BLE001
            der = e
            if getattr(e, "code", 0) in (403, 404):
                break
            time.sleep(1 + k)
    raise RuntimeError(f"{url} : {der}")


def _url(base, run, h):
    return f"{base}/{run:%Y%m%d}/{run:%H}z/ifs/0p1/oper/{run:%Y%m%d%H}0000-{h}h-oper-fc-sfc"


def dernier_run(ref: dt.datetime):
    """(base, run ECMWF) : dernier run 00/12 h complet, au plus RETARD_MAX_H plus vieux que ref."""
    run = ref.replace(hour=12 if ref.hour >= 12 else 0)
    while ref - run <= dt.timedelta(hours=RETARD_MAX_H):
        for base in BASES:
            try:
                _lire(_url(base, run, 360) + ".index")
                return base, run
            except RuntimeError:
                pass
        run -= dt.timedelta(hours=12)
    raise RuntimeError("aucun run ECMWF assez récent")


def _interpoler(octets: bytes, lats, lons) -> np.ndarray:
    import eccodes as ec
    g = ec.codes_new_from_message(octets)
    try:
        ni, nj = ec.codes_get(g, "Ni"), ec.codes_get(g, "Nj")
        la1, lo1 = (ec.codes_get(g, k) for k in ("latitudeOfFirstGridPointInDegrees", "longitudeOfFirstGridPointInDegrees"))
        d = ec.codes_get(g, "iDirectionIncrementInDegrees")
        s = 1 if ec.codes_get(g, "jScansPositively") else -1
        v = ec.codes_get_values(g).reshape(nj, ni)
    finally:
        ec.codes_release(g)
    x, y = ((lons - lo1) % 360) / d, (lats - la1) * s / d
    i, j = np.floor(x + 1e-9).astype(int), np.floor(y + 1e-9).astype(int)
    a, b = x - i, y - j
    i, i1, j1 = i % ni, (i + 1) % ni, np.minimum(j + 1, nj - 1)
    r = v[j, i] * (1 - a) * (1 - b) + v[j, i1] * a * (1 - b) + v[j1, i] * (1 - a) * b + v[j1, i1] * a * b
    if not np.isfinite(r).all() or np.abs(r).max() > 100:
        raise RuntimeError("valeurs ECMWF anormales")
    return r


def combiner(octets: bytes, log=print) -> bytes:
    """Fichier de vent (ICON-EU puis GFS) -> même fichier avec la moyenne de ce vent et de celui d'ECMWF, et la plus forte des rafales."""
    fin = time.time() + DUREE_MAX_S
    champs = [c for c in grib2.lire_octets(octets) if c.code in ("UGRD", "VGRD", "GUST")]
    g = next(c for c in champs if c.code == "UGRD")
    ref = g.date_ref if g.date_ref.tzinfo else g.date_ref.replace(tzinfo=dt.timezone.utc)
    actuel = {(c.code, int(round(c.echeance_h))): np.array(c.valeurs, float) for c in champs}
    heures = sorted(h for k, h in actuel if k == "UGRD")
    lats = np.repeat(g.lat1 + np.arange(g.nj) * g.dlat, g.ni)
    lons = np.tile(g.lon1 + np.arange(g.ni) * g.dlon, g.nj)
    base, run = dernier_run(ref)
    dec = int((ref - run).total_seconds() // 3600)
    tous = list(range(0, 145, 3)) + list(range(150, 361, 6))
    pas = [h for h in tous if h > dec - 3]

    def un(h):
        u = _url(base, run, h)
        pos = {x["param"]: x for x in (json.loads(l) for l in _lire(u + ".index", fin=fin).decode().splitlines() if l.strip())}
        out = {}
        for nom, params in (("u", ("10u",)), ("v", ("10v",)), ("raf", RAFALES)):
            p = next((pos[q] for q in params if q in pos), None)
            if p:
                out[nom] = _lire(u + ".grib2", (p["_offset"], p["_offset"] + p["_length"] - 1), fin)
        return h, out

    ec = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for h, o in ex.map(un, pas):
            ec[h] = {n: _interpoler(m, lats, lons) for n, m in o.items()}

    def valeur(h, n):
        if h in ec:
            return ec[h][n]
        a, b = max(x for x in pas if x < h), min(x for x in pas if x > h)
        w = (h - a) / (b - a)
        return ec[a][n] * (1 - w) + ec[b][n] * w

    nouveaux = {}
    for h in heures:
        if h + dec > 360:
            continue
        u1, v1 = actuel[("UGRD", h)], actuel[("VGRD", h)]
        u2, v2 = valeur(h + dec, "u"), valeur(h + dec, "v")
        f1, f2 = np.hypot(u1, v1), np.hypot(u2, v2)
        f, fort = (f1 + f2) / 2, np.maximum(f1, f2)
        mu, mv = u1 + u2, v1 + v2
        oppose = np.hypot(mu, mv) < 0.1 * np.maximum(fort, 0.1)
        mu = np.where(oppose, np.where(f1 >= f2, u1, u2), mu)
        mv = np.where(oppose, np.where(f1 >= f2, v1, v2), mv)
        n = np.maximum(np.hypot(mu, mv), 1e-6)
        sortie = [(2, mu / n * f, 103, 10), (3, mv / n * f, 103, 10)]
        if ("GUST", h) in actuel:
            r = np.maximum(actuel[("GUST", h)], fort)
            r2 = ec[min(x for x in pas if x >= h + dec)].get("raf")
            sortie.append((22, r if r2 is None else np.maximum(r, r2), 1, 0))
        for num, val, niveau, hauteur in sortie:
            if not np.isfinite(val).all():
                raise RuntimeError(f"valeurs manquantes à +{h} h")
            nouveaux[(float(h), num)] = message(0, 2, num, ref, h * 60, g.lat1, g.lon1, g.dlat, g.dlon, g.ni, g.nj,
                                                [float(x) for x in val], decimales=2, centre=98, niveau=niveau, hauteur=hauteur)
    log(f"ECMWF {run:%Y%m%d%H} (décalage {dec} h) : {len(nouveaux)} champs, vent moyen des deux, rafale la plus forte")
    return remplacer_vent(octets, nouveaux)
