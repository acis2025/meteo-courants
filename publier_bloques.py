"""
Robot : liste des codes SUSPENDUS (bouton « Bloquer » des générateurs) -> liste SIGNÉE pour les programmes.

Source : bloques.txt du dépôt public acis2025/acis-bloques (seul dépôt où la clé des générateurs peut écrire :
elle ne peut donc jamais toucher au code du programme). Lu sans clé, nettoyé (seules les empreintes de 24 caractères
hexadécimaux sont gardées), signé avec le secret MAJ_CLE (domaine séparé : la signature ne vaut pas pour un paquet
de mise à jour), puis publié dans la release « appli » (bloques.txt + bloques.sig) seulement s'il a changé.

    python publier_bloques.py SORTIE     -> écrit SORTIE/bloques.txt et SORTIE/bloques.sig ; code 0 si changé, 3 sinon
"""
import base64
import os
import re
import sys
import urllib.request

import ed25519

ICI = os.path.dirname(os.path.abspath(__file__))
SOURCE = "https://raw.githubusercontent.com/acis2025/acis-bloques/main/bloques.txt"
PUBLIE = "https://github.com/acis2025/meteo-courants/releases/download/appli/bloques.txt"
DOMAINE_BLOQUES = b"MeteoMarineTN-bloques\x00"
ENTETE = ("# Codes Meteo Marine SUSPENDUS par A.C.I.S - liste signee par le robot.\n"
          "# Une empreinte par ligne (jamais le code, le nom ni le telephone).\n")


def lire(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ACIS-robot", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def nettoyer(texte: str) -> bytes:
    """Seules les empreintes valables passent (24 hex), triées, sans doublon : rien d'autre n'est publié."""
    vues = set()
    for l in texte.splitlines():
        e = l.split("#")[0].strip().lower()
        if re.fullmatch(r"[0-9a-f]{24}", e):
            vues.add(e)
    return (ENTETE + "".join(e + "\n" for e in sorted(vues))).encode("ascii")


def main(sortie: str) -> int:
    cle = os.environ.get("MAJ_CLE", "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", cle):
        sys.exit("Secret GitHub MAJ_CLE absent ou invalide")
    graine = bytes.fromhex(cle)
    publique = os.path.join(ICI, "cle_maj_publique.txt")
    if os.path.exists(publique):
        attendue = open(publique, encoding="ascii").read().strip()
        if base64.urlsafe_b64encode(ed25519.cle_publique(graine)).decode().rstrip("=") != attendue.rstrip("="):
            sys.exit("MAJ_CLE ne correspond pas à cle_maj_publique.txt")
    local = os.environ.get("BLOQUES_FICHIER", "")        # copie fraîche du dépôt (actions/checkout), sans cache
    brut = open(local, "rb").read() if local and os.path.exists(local) else lire(SOURCE)
    texte = nettoyer(brut.decode("utf-8", "replace"))
    try:
        actuel = lire(PUBLIE)
    except Exception:                          # noqa: BLE001  (pas encore publiée)
        actuel = None
    os.makedirs(sortie, exist_ok=True)
    open(os.path.join(sortie, "bloques.txt"), "wb").write(texte)
    open(os.path.join(sortie, "bloques.sig"), "w", encoding="ascii").write(
        ed25519.signer(graine, DOMAINE_BLOQUES + texte).hex())
    n = texte.count(b"\n") - ENTETE.count("\n")
    if actuel == texte:
        print(f"Liste inchangée ({n} code(s) suspendu(s))")
        return 3
    print(f"Liste à publier : {n} code(s) suspendu(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
