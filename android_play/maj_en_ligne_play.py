"""
VERSION GOOGLE PLAY de maj_en_ligne.py : AUCUNE mise à jour en ligne du programme.

Règle de Google Play (« Device and Network Abuse ») : une appli du Play Store ne se met à jour que par le
Play Store et ne télécharge pas de code ailleurs. Ici, activer() et la vérification en ligne ne font rien :
le code et les pages sont ceux de l'appli installée. Les DONNÉES (prévisions, courants, marée, AIS, liste des
codes bloqués) continuent d'arriver normalement : ce ne sont pas du code.

Même interface que maj_en_ligne.py (app.py, serveur.py, licence.py l'appellent sans changement).
L'APK installé hors Play Store garde le vrai maj_en_ligne.py et ses mises à jour en ligne.
"""
from __future__ import annotations

import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Optional

PLAY = True
URL = "https://github.com/acis2025/meteo-courants/releases/download/appli/"   # liste des codes bloqués (données)
INTERDITS = {"maj_en_ligne", "cle_maj_publique", "cle_publique", "ed25519", "version_appli"}
_version_integree: Optional[int] = None


def dossier_app(dossier: Optional[str] = None) -> str:
    d = dossier or os.environ.get("MMTN_DOSSIER")
    if not d:
        base = os.environ.get("APPDATA", os.path.expanduser("~")) if sys.platform == "win32" \
            else os.path.join(os.path.expanduser("~"), ".config")
        d = os.path.join(base, "MeteoMarineTN")
    d = os.path.join(d, "maj")
    os.makedirs(d, exist_ok=True)
    return d


def _cle() -> Optional[bytes]:
    """Clé publique A.C.I.S : sert ici à vérifier la liste signée des codes bloqués (licence.lire_bloques)."""
    try:
        import base64
        from cle_maj_publique import CLE_MAJ_B64
        return base64.urlsafe_b64decode(CLE_MAJ_B64 + "=" * (-len(CLE_MAJ_B64) % 4))
    except Exception:                          # noqa: BLE001
        return None


def version_integree() -> int:
    global _version_integree
    if _version_integree is None:
        try:
            from version_appli import VERSION
            _version_integree = int(VERSION)
        except Exception:                      # noqa: BLE001
            _version_integree = 0
    return _version_integree


def version_active() -> int:
    return version_integree()


def activer(dossier: Optional[str] = None) -> bool:
    return False                               # jamais de code téléchargé (Play Store)


def ressource(nom: str) -> Optional[bytes]:
    return None                                # les pages sont celles de l'appli installée


def lancer_principal(nom: str, fonction: str = "principal") -> None:
    return None


def verifier_en_ligne(dossier: Optional[str] = None, log=None) -> bool:
    return False


def lancer_en_fond(dossier: Optional[str] = None, log=None) -> threading.Thread:
    t = threading.Thread(target=lambda: None, daemon=True)
    t.start()
    return t


def _lire(url: str, timeout: float = 30) -> bytes:
    """Lecture d'un fichier de DONNÉES (liste des codes bloqués, signée et vérifiée par licence.py)."""
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + f"t={int(time.time() // 60)}",
                                 headers={"User-Agent": "MeteoMarineTN"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except (ssl.SSLError, urllib.error.URLError) as e:
        if "CERTIFICATE" not in str(e).upper():
            raise
        with urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context()) as r:
            return r.read()
