"""Bouton « Assistance A.C.I.S Marine » de la version Google Play (demande de l'utilisateur, 30/12/2026).

Dans ⚙ Paramètres, il ouvre le site ACIS Marine dans le navigateur du téléphone.
Règle de paiement de Google Play : ni prix, ni abonnement, ni achat, ici comme sur la page ouverte.

Installé par app.py de la version Play :  assistance_play.installer(serveur, ouvrir)  (avant serveur.demarrer).
La page ne transmet aucune adresse : seule URL_ASSISTANCE peut être ouverte.
L'APK habituel n'a pas ce fichier : il garde les numéros des deux agences en bas des Paramètres.
"""
import traceback

URL_ASSISTANCE = "https://claude.ai/artifact/57PyHskrVBqWNfxtbEM3y8"     # site ACIS Marine (Sfax et Kélibia)
CHEMIN = "/api/assistance"

REPERE = "  <footer>"            # la carte se place juste avant le bas de page de parametres.html
CARTE = """  <section class="carte" id="assistance">
    <h3>Assistance</h3>
    <p class="note">Une question ? Retrouvez sur notre site les contacts de nos agences de Sfax et de Kélibia.</p>
    <button id="aide" type="button">Assistance A.C.I.S Marine</button>
    <div id="aidemsg" role="status"></div>
  </section>

"""
STYLE = """  #aide { width:100%; border:1.5px solid var(--bleu); background:#fff; color:var(--bleu);
          border-radius:12px; padding:13px; font-size:16px; font-weight:600; }
  #aide:active { background:#e3e8f4; }
  #aidemsg { font-size:13px; color:var(--rouge); text-align:center; margin-top:8px; }
  #aidemsg:empty { display:none; }
</style>"""
SCRIPT = """$("aide").onclick = async () => {
  $("aidemsg").textContent = "";
  let r = {};
  try { r = await post("/api/assistance"); } catch (e) {}
  if (!r.ok) $("aidemsg").textContent = "Impossible d'ouvrir le site. Vérifiez qu'un navigateur est installé.";
};

etat().then("""

# en démonstration, il n'y a pas de date de fin : « ✔ Valable jusqu'au » s'affichait sans date
ABO = '$("abo").innerHTML = L.ok'
ABO_DEMO = """$("abo").innerHTML = L.demo ? '<span class="ok">Vent des 3 prochains jours</span>' : L.ok"""


def modifier_page(html: str) -> str:
    """parametres.html + la carte Assistance. ValueError si un repère a changé dans la page."""
    if 'id="assistance"' in html:
        return html
    for repere, neuf in ((REPERE, CARTE + REPERE), ("</style>", STYLE), ("etat().then(", SCRIPT),
                         (ABO, ABO_DEMO)):
        if html.count(repere) != 1:
            raise ValueError(f"repère « {repere.strip()} » trouvé {html.count(repere)} fois")
        html = html.replace(repere, neuf)
    return html


def installer(serveur, ouvrir) -> None:
    """Ajoute POST /api/assistance au serveur interne ; `ouvrir(url)` ouvre le navigateur du téléphone."""
    if getattr(serveur, "_assistance_play", False):
        return
    serveur._assistance_play = True
    fabrique = serveur._gestionnaire

    def _gestionnaire(appli):
        class G(fabrique(appli)):
            def do_POST(self):
                if self.path != CHEMIN:
                    return super().do_POST()
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    ouvrir(URL_ASSISTANCE)
                    self._json({"ok": True})
                except Exception as e:             # noqa: BLE001  (aucun navigateur, par exemple)
                    traceback.print_exc()
                    self._json({"ok": False, "erreur": type(e).__name__})
        return G
    serveur._gestionnaire = _gestionnaire


def ouvrir_android(activite, sur_ui, url: str) -> None:
    """Ouvre `url` dans le navigateur (Intent ACTION_VIEW), sur le fil d'interface Android."""
    def f():
        from java import jclass
        Intent = jclass("android.content.Intent")
        Uri = jclass("android.net.Uri")
        activite.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    sur_ui(activite, f)
