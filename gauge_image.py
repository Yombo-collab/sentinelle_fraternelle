"""
Generation de l'image de jauge (niveau 1 a 5) integree au mail de
notification envoye au N+1, et affichee en apercu dans l'Espace Encadrant
(partie VIII.4 et VIII.6 du memoire).

L'image reprend le meme degrade de couleurs et la meme position de curseur
que la jauge HTML de l'Espace Encadrant (voir model_utils.curseur_depuis_niveau,
utilise ici comme dans app.py pour garantir une position identique dans les
deux representations). Elle est generee en memoire (jamais ecrite sur
disque) avec matplotlib, deja present dans requirements.txt.
"""
import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

import model_utils

# Degrade de couleurs des 5 paliers, identique aux variables CSS
# --low/--watch/--mod/--high/--crit de static/css/style.css.
COULEURS_PALIERS = ["#3FA96A", "#8BB43F", "#E0A52C", "#E0752C", "#C94444"]


def generer_image_jauge(niveau, couleur_niveau="#10233D"):
    """
    Retourne les octets PNG (transparents) d'une jauge horizontale a 5
    paliers colores, avec un curseur triangulaire centre sur le palier du
    niveau retenu (1 a 5). couleur_niveau est utilisee pour le triangle du
    curseur, afin qu'il reprenne la couleur du niveau affiche.
    """
    fig, ax = plt.subplots(figsize=(6.2, 1.35), dpi=160)
    fig.patch.set_alpha(0)
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 1)

    # Barre a coins arrondis (memes proportions que .gauge-scale en CSS :
    # border-radius: 99px + overflow: hidden, c'est-a-dire une forme en
    # "pilule"). Plutot que d'arrondir chaque segment individuellement, ce
    # qui laisserait des coins arrondis parasites entre les paliers, on
    # decoupe (clip) les cinq rectangles colores dans un unique contour
    # arrondi englobant : les coins ne restent visibles qu'aux deux
    # extremites de la barre, exactement comme en CSS.
    bar_y, bar_h = 0.42, 0.28
    contour = FancyBboxPatch(
        (0, bar_y), 5, bar_h,
        boxstyle=f"round,pad=0,rounding_size={bar_h / 2}",
        linewidth=0, facecolor="none", transform=ax.transData,
    )
    ax.add_patch(contour)

    for i, couleur in enumerate(COULEURS_PALIERS):
        segment = plt.Rectangle((i, bar_y), 1, bar_h, facecolor=couleur, edgecolor="none")
        segment.set_clip_path(contour)
        ax.add_patch(segment)

    # Curseur : centre sur le palier correspondant au niveau (meme formule
    # que model_utils.curseur_depuis_niveau, exprimee ici en abscisses 0-5
    # plutot qu'en pourcentage 0-100).
    x_curseur = (niveau - 1) + 0.5
    ax.plot(
        [x_curseur], [0.82], marker="v", markersize=20,
        color=couleur_niveau, markeredgecolor="none", clip_on=False,
    )

    for i in range(1, 6):
        poids = "bold" if i == niveau else "normal"
        couleur_txt = couleur_niveau if i == niveau else "#6B7A89"
        ax.text(i - 0.5, 0.18, str(i), ha="center", va="center",
                 fontsize=13, color=couleur_txt, fontweight=poids,
                 fontfamily="sans-serif")

    ax.axis("off")
    buf = io.BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight", pad_inches=0.15, transparent=True)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def generer_image_jauge_pour_classe(classe_info):
    """Raccourci : genere l'image directement depuis un dict METEO (classe_info)."""
    return generer_image_jauge(classe_info["niveau"], classe_info["couleur"])
