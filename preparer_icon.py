"""
Vent ICON-EU (DWD, Deutscher Wetterdienst) pour le robot météo — A.C.I.S Marine / Météo Marine Tunisie.

Étude du 11/12/2026 (30 jours, 9 aéroports dont Lampedusa et Pantelleria, prévision de la veille) : ICON-EU
prévoit mieux le vent que GFS, surtout au large (écart moyen 2,3 nd contre 3,7 sur les îles). Décision de
l'utilisateur : vent des 5 premiers jours = ICON-EU, GFS au-delà (ICON-EU s'arrête à +120 h).

La DWD publie ICON-EU sur sa grille d'origine (triangles, modèle de grille 101) compressée en CCSDS (5.42) :
illisible par les programmes clients. Le robot lit donc ces fichiers avec ecCodes, les ramène sur la grille
du fichier GFS (mêmes nœuds : rien ne change pour les PC et les téléphones déjà installés, dont l'appli
téléphone qui exige une seule grille de vent pour toutes les heures) et les réécrit en GRIB2 simple
(grib2_ecrire), comme les courants.

Valeur d'un nœud : moyenne des cellules ICON à moins de RAYON degrés (≈ la valeur au point, sans lisser
sur toute la maille de 25 km) ; rafales : le maximum de ces cellules (prudence).
Données : DWD, licence CC BY 4.0 — source à citer (« DWD ICON-EU »).
"""
import concurrent.futures as cf
import datetime as dt
import math
import urllib.request

import numpy as np

from grib2_ecrire import message

URL = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/{var}/r/{jour}T{hh}%3A00/s/PT{h:03d}H00M.grib2"
VARIABLES = {"U_10M": 2, "V_10M": 3, "VMAX_10M": 22}       # -> paramètre GRIB2 (0, 2, n)
HEURES = range(0, 121)                                      # ICON-EU : horaire jusqu'à +120 h
RAYON = 0.08                                                # degrés (≈ 9 km)
CENTRE_DWD = 78


def _telecharger(url: str, essais: int = 3) -> bytes:
    der = None
    for k in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "robot-meteo-acis"}),
                                        timeout=120) as r:
                return r.read()
        except Exception as e:                              # noqa: BLE001
            der = e
    raise RuntimeError(f"{url} : {der}")


def _valeurs(octets: bytes) -> np.ndarray:
    """Valeurs d'un message GRIB2 (n'importe quel encodage) lues par ecCodes."""
    import eccodes
    g = eccodes.codes_new_from_message(octets)
    try:
        return np.array(eccodes.codes_get_values(g), dtype=float)
    finally:
        eccodes.codes_release(g)


class Correspondance:
    """Cellules ICON (grille d'origine) -> nœuds de la grille régulière du fichier GFS."""

    def __init__(self, clat, clon, lat1, lon1, dlat, dlon, ni, nj):
        self.ni, self.nj = ni, nj
        lat2, lon2 = lat1 + (nj - 1) * dlat, lon1 + (ni - 1) * dlon
        dedans = (clat >= lat1 - 1) & (clat <= lat2 + 1) & (clon >= lon1 - 1) & (clon <= lon2 + 1)
        self.cellules = np.nonzero(dedans)[0]
        la, lo = clat[self.cellules], clon[self.cellules]
        i = np.rint((lo - lon1) / dlon).astype(int)
        j = np.rint((la - lat1) / dlat).astype(int)
        ok = (i >= 0) & (i < ni) & (j >= 0) & (j < nj)
        dx = (lo - (lon1 + i * dlon)) * np.cos(np.radians(la))
        dy = la - (lat1 + j * dlat)
        proche = ok & (np.hypot(dx, dy) <= RAYON)
        self.sel = self.cellules[proche]
        self.noeud = (j * ni + i)[proche]
        n = ni * nj
        self.nombre = np.bincount(self.noeud, minlength=n)
        vides = np.nonzero(self.nombre == 0)[0]             # (ne devrait pas arriver : ICON ≈ 0,06°)
        self.repli = {}
        for k in vides:
            jj, ii = divmod(int(k), ni)
            d = np.hypot((lo - (lon1 + ii * dlon)) * math.cos(math.radians(lat1 + jj * dlat)), la - (lat1 + jj * dlat))
            self.repli[int(k)] = int(self.cellules[int(np.argmin(d))])

    def projeter(self, v: np.ndarray, maximum: bool = False) -> list:
        n = self.ni * self.nj
        if maximum:
            out = np.full(n, -np.inf)
            np.maximum.at(out, self.noeud, v[self.sel])
        else:
            out = np.bincount(self.noeud, weights=v[self.sel], minlength=n) / np.maximum(self.nombre, 1)
        for k, c in self.repli.items():
            out[k] = v[c]
        return [float(x) for x in out]


def messages_icon(run: tuple, grille: dict, heures=HEURES, log=print) -> dict:
    """{(échéance_h, numéro GRIB) : message GRIB2} pour le vent ICON-EU du run (jour 'AAAAMMJJ', heure 'HH'),
    sur la grille du fichier GFS. Lève une erreur si ICON-EU n'est pas complet (le robot garde alors GFS)."""
    jour = f"{run[0][:4]}-{run[0][4:6]}-{run[0][6:8]}"
    hh = run[1]
    ref = dt.datetime.strptime(run[0] + hh, "%Y%m%d%H").replace(tzinfo=dt.timezone.utc)
    clat = _valeurs(_telecharger(URL.format(var="CLAT", jour=jour, hh=hh, h=0)))
    clon = _valeurs(_telecharger(URL.format(var="CLON", jour=jour, hh=hh, h=0)))
    if np.nanmax(np.abs(clat)) < 3.2:                       # radians -> degrés
        clat, clon = np.degrees(clat), np.degrees(clon)
    corr = Correspondance(clat, clon, grille["lat1"], grille["lon1"], grille["dlat"], grille["dlon"],
                          grille["ni"], grille["nj"])
    log(f"ICON-EU {run} : {len(corr.sel)} cellules pour {grille['ni']}x{grille['nj']} nœuds")
    taches = [(var, h) for h in heures for var in VARIABLES if not (var == "VMAX_10M" and h == 0)]

    def un(t):
        var, h = t
        return t, _telecharger(URL.format(var=var, jour=jour, hh=hh, h=h))

    sortie = {}
    with cf.ThreadPoolExecutor(8) as ex:
        for (var, h), octets in ex.map(un, taches):
            rafale = var == "VMAX_10M"
            v = corr.projeter(_valeurs(octets), maximum=rafale)
            # niveaux comme GFS : vent « 10 m du sol » (103, 10) ; rafales « surface » (1)
            sortie[(float(h), VARIABLES[var])] = message(
                0, 2, VARIABLES[var], ref, h * 60, grille["lat1"], grille["lon1"], grille["dlat"], grille["dlon"],
                grille["ni"], grille["nj"], v, decimales=2, centre=CENTRE_DWD,
                niveau=1 if rafale else 103, hauteur=0 if rafale else 10)
    log(f"ICON-EU : {len(sortie)} champs préparés")
    return sortie


def _infos(m: bytes):
    """(discipline, catégorie, numéro, échéance_h) d'un message GRIB2 brut."""
    p, unites = 16, {0: 60, 1: 3600, 2: 86400, 10: 10800, 11: 21600, 12: 43200, 13: 1}
    while p < len(m) - 4:
        lg = int.from_bytes(m[p:p + 4], "big")
        if m[p + 4] == 4:
            ech = int.from_bytes(m[p + 18:p + 22], "big") * unites.get(m[p + 17], 3600) / 3600
            return m[6], m[p + 9], m[p + 10], ech
        p += lg
    return None


def grille_du_vent(octets: bytes) -> dict:
    """Grille du premier vent U de GFS dans le fichier (lue par grib2.py)."""
    import grib2
    for c in grib2.lire_octets(octets):
        if c.code == "UGRD":
            return {"lat1": c.lat1, "lon1": c.lon1, "dlat": c.dlat, "dlon": c.dlon, "ni": c.ni, "nj": c.nj}
    raise RuntimeError("pas de vent U dans le fichier GFS")


def remplacer_vent(octets: bytes, icon: dict) -> bytes:
    """Fichier GFS dont le vent U/V et les rafales sont remplacés par ICON-EU là où ICON-EU les a."""
    sortie, i, remplaces = bytearray(), 0, 0
    while True:
        j = octets.find(b"GRIB", i)
        if j < 0 or j + 16 > len(octets):
            break
        lg = int.from_bytes(octets[j + 8:j + 16], "big")
        m = octets[j:j + lg]
        inf = _infos(m)
        cle = (inf[3], inf[2]) if inf and inf[0] == 0 and inf[1] == 2 and inf[2] in (2, 3, 22) else None
        if cle in icon:
            sortie += icon[cle]
            remplaces += 1
        else:
            sortie += m
        i = j + lg
    if remplaces < len(icon) * 0.9:
        raise RuntimeError(f"seulement {remplaces} champs GFS remplacés sur {len(icon)} ICON-EU")
    return bytes(sortie)
