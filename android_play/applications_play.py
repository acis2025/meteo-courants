"""Rubrique « Nos applications » de la version Google Play (demande de l'utilisateur, 12/12/2026 et 01/01/2027).

Dans le menu de la carte (logo en haut à gauche), elle présente les autres programmes A.C.I.S Marine, avec leurs images.
Règle de Google Play : ni prix, ni achat, ni bannière ; le client l'ouvre lui-même depuis le menu.
« Voir notre site » utilise la même adresse fixe que le bouton Assistance (assistance_play.py, POST /api/assistance).

Posée sur carte.html par preparer_play.py. L'APK habituel n'a pas cette rubrique.
Quand un programme sort sur Google Play : changer son étiquette ici.
"""
import base64
import os

ICI = os.path.dirname(os.path.abspath(__file__))
BIENTOT = "Bientôt sur Google Play"
APPLICATIONS = [   # (image, nom, description, étiquette)
    ("calcul.jpg", "Calcul Maritime", "Recettes, dépenses et parts des marins et du patron, sortie par sortie.", BIENTOT),
    ("atelier.jpg", "Atelier mécanique", "Clients, véhicules, interventions, factures et stock de pièces.", BIENTOT),
    ("traites.jpg", "Gestion de traite", "Suivi des traites et des échéances, impression des traites.", BIENTOT),
    ("gestion.jpg", "Gestion commerciale", "Devis, factures, stock, clients et règlements.", BIENTOT),
]

REPERE_MENU = '  <div id="mActions"></div>\n'
REPERE_STYLE = "  #choixZone { position:fixed;"
REPERE_SCRIPT = 'document.getElementById("menu").onclick = e =>'

STYLE = """  /* rubrique « Nos applications » (version Google Play) */
  #nosApplis { position:fixed; inset:0; z-index:12; background:#f1f4fa; color:#1d2433; display:none; flex-direction:column; }
  #nosApplis .tete { flex:0 0 auto; display:flex; align-items:center; gap:10px; background:var(--bleu); color:#fff; padding:10px 8px 10px 18px; }
  #nosApplis .tete b { flex:1; font-size:20px; }
  #nosApplis .tete button { width:48px; height:48px; border:none; background:transparent; color:#fff; font-size:24px; }
  #nosApplis .liste { flex:1; overflow:auto; padding:14px; display:grid; gap:14px; align-content:start; grid-auto-rows:max-content;
                      grid-template-columns:repeat(auto-fit, minmax(min(100%, 300px), 1fr)); }
  #nosApplis .appli { background:#fff; border-radius:16px; overflow:hidden; box-shadow:0 1px 5px rgba(20,30,70,.16); }
  #nosApplis .appli img { display:block; width:100%; aspect-ratio:16/9; object-fit:cover; object-position:top; border-bottom:1px solid #e4e8f2; }
  #nosApplis .appli div { padding:11px 14px 13px; }
  #nosApplis .appli b { display:block; font-size:17px; color:var(--bleu); }
  #nosApplis .appli p { margin:3px 0 8px; font-size:14px; line-height:1.35; color:#4a5470; }
  #nosApplis .appli i { font-style:normal; font-size:12px; font-weight:700; color:#1b3fbf; background:#e8efff; border-radius:10px; padding:4px 10px; }
  #nosApplis .pied { flex:0 0 auto; padding:10px 14px 14px; background:#fff; box-shadow:0 -1px 6px rgba(20,30,70,.12); }
  #nosApplis .pied button { width:100%; border:none; border-radius:14px; padding:14px; font-size:16px; font-weight:800; background:var(--bleu); color:#fff; }
  #nosApplis .pied div { font-size:13px; color:#b3261e; text-align:center; margin-top:8px; }
  #nosApplis .pied div:empty { display:none; }
"""
MENU = REPERE_MENU + '  <button class="action sec" id="bNosApplis" type="button">📱 Nos applications</button>\n'
SCRIPT = """// rubrique « Nos applications » (version Google Play)
document.getElementById("bNosApplis").onclick = () => {
  document.getElementById("menu").style.display = "none"; document.getElementById("nosApplis").style.display = "flex"; };
document.getElementById("fermerApplis").onclick = () => { document.getElementById("nosApplis").style.display = "none"; };
document.getElementById("siteApplis").onclick = async () => {
  const m = document.getElementById("msgApplis"); m.textContent = ""; let r = {};
  try { r = await (await fetch("/api/assistance", { method: "POST", body: "{}" })).json(); } catch (x) {}
  if (!r.ok) m.textContent = "Impossible d'ouvrir le site. Vérifiez qu'un navigateur est installé.";
};
"""


def _ecran() -> str:
    cartes = []
    for image, nom, texte, etiquette in APPLICATIONS:
        b64 = base64.b64encode(open(os.path.join(ICI, "applications", image), "rb").read()).decode()
        cartes.append(f'    <div class="appli"><img src="data:image/jpeg;base64,{b64}" alt="Écran de {nom}">'
                      f'<div><b>{nom}</b><p>{texte}</p><i>{etiquette}</i></div></div>\n')
    return ('<div id="nosApplis">\n  <div class="tete"><b>Nos applications</b>'
            '<button id="fermerApplis" type="button" aria-label="Fermer">✕</button></div>\n  <div class="liste">\n'
            + "".join(cartes) +
            '  </div>\n  <div class="pied"><button id="siteApplis" type="button">Voir notre site</button>'
            '<div id="msgApplis" role="status"></div></div>\n</div>\n')


def modifier_carte(html: str) -> str:
    """carte.html + la rubrique. ValueError si un repère a changé dans la page."""
    if 'id="nosApplis"' in html:
        return html
    html = html.replace("\r\n", "\n")
    for repere, neuf in ((REPERE_STYLE, STYLE + REPERE_STYLE), (REPERE_MENU, MENU), (REPERE_SCRIPT, SCRIPT + REPERE_SCRIPT),
                         ('<div id="menu"><div class="panneau">\n', _ecran() + '<div id="menu"><div class="panneau">\n')):
        if html.count(repere) != 1:
            raise ValueError(f"repère « {repere.strip()} » trouvé {html.count(repere)} fois")
        html = html.replace(repere, neuf)
    return html
