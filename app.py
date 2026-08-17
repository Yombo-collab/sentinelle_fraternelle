"""
Sentinelle Fraternelle — application Flask (prototype d'installation locale).

Reprend l'architecture decrite en partie VIII du memoire : trois familles de
routes (parcours personnel, reception des reponses, espace administrateur
protege), calcul du score et de la classification entierement cote serveur,
notification chiffree au N+1, et absence de toute persistance individuelle
(voir model_utils.py, notifications.py, db_utils.py).

Lancement (voir README.md) :
    pip install -r requirements.txt
    python model/train_model.py      # une seule fois, genere le modele
    python app.py
"""
import json
import os
import random
import string

from flask import Flask, Response, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

import config as cfg_module
import db_utils
import gauge_image
import model_utils
import notifications

app = Flask(__name__)
app.secret_key = os.environ.get("SF_SECRET_KEY", "dev-secret-key-a-changer-en-production")

# Dernier resultat transmis (memoire uniquement, jamais ecrit sur disque,
# perdu au redemarrage de l'application — partie VIII.5 du memoire).
LAST_RESULT = None


def _reference_anonyme():
    return "SF-" + "".join(random.choices(string.digits, k=4))


def _quitter_espace_encadrant():
    # Le mot de passe doit toujours etre redemande pour consulter l'Espace
    # Encadrant : des qu'on revient sur le parcours personnel (accueil,
    # test), la session admin en cours est invalidee, meme si elle etait
    # encore active. Evite qu'un poste partage reste connecte a l'espace
    # encadrant apres que l'encadrant soit reparti sans se deconnecter
    # explicitement.
    session.pop("admin_authentifie", None)


@app.route("/")
def accueil():
    _quitter_espace_encadrant()
    return render_template("accueil.html")


@app.route("/test")
def test():
    _quitter_espace_encadrant()
    mots = model_utils.tirer_session_mots()
    session["mots"] = mots
    session["reference"] = _reference_anonyme()
    return render_template("test.html", mots_json=json.dumps(mots, ensure_ascii=False))


@app.route("/api/soumettre", methods=["POST"])
def api_soumettre():
    mots = session.get("mots")
    if not mots:
        return jsonify({"ok": False, "erreur": "Session de test expirée."}), 400

    payload = request.get_json(force=True)
    reponses_brutes = payload.get("reponses", [])

    reponses = []
    for r in reponses_brutes:
        i = r["index"]
        if i < 0 or i >= len(mots):
            continue
        reponses.append({
            "mot": mots[i]["mot"],
            "dimension": mots[i]["dimension"],
            "pole": mots[i]["pole"],
            "choix": r["choix"],
            "rt_ms": float(r["rt_ms"]),
        })

    if len(reponses) < len(mots):
        return jsonify({"ok": False, "erreur": "Passation incomplète."}), 400

    reference = session.get("reference", "SF-0000")

    # Controle de validite (partie VI.3 du memoire) : une passation "au
    # hasard" (meme reponse partout, temps trop uniformes ou trop rapides)
    # n'est pas interpretable et ne doit ni generer de notification au N+1,
    # ni etre comptabilisee. On purge quand meme la session pour forcer un
    # nouveau tirage de mots a la reprise, plutot que de permettre un
    # nouvel essai sur le meme jeu de mots.
    valide, motif = model_utils.verifier_validite_reponses(reponses)
    if not valide:
        session.pop("mots", None)
        session.pop("reference", None)
        return jsonify({"ok": True, "valide": False, "motif": motif})

    try:
        scores, temps_moyen, classe_info, proba, composite = model_utils.calculer_scores_et_classe(reponses)

        cfg = cfg_module.load_config()
        mode = notifications.envoyer_notification(
            cfg["email_n1"], cfg["entite"], classe_info, reference,
            email_n1_secondaire=cfg.get("email_n1_secondaire", ""),
        )
        db_utils.incrementer_compteur(cfg["entite"])
    except Exception as e:
        # En prototype local, on remonte le message d'erreur au navigateur
        # (visible dans la console developpeur) plutot que de laisser Flask
        # renvoyer sa page de debug HTML, que le JavaScript ne peut pas
        # interpreter comme du JSON. Le detail complet reste par ailleurs
        # affiche dans le terminal qui execute "python app.py".
        app.logger.exception("Echec du traitement de la passation")
        return jsonify({"ok": False, "erreur": f"{type(e).__name__}: {e}"}), 500

    global LAST_RESULT
    LAST_RESULT = {
        "entite": cfg["entite"],
        "reference": reference,
        "scores": scores,
        "temps_moyen_ms": temps_moyen,
        "classe": classe_info,
        "composite": composite,
        "mode_notification": mode,
    }

    # Purge immediate de la session de test (partie VIII.5 : aucune trace
    # des reponses individuelles au-dela de l'envoi de la notification).
    session.pop("mots", None)
    session.pop("reference", None)

    return jsonify({"ok": True})


@app.route("/confirmation")
def confirmation():
    _quitter_espace_encadrant()
    return render_template("confirmation.html")


@app.route("/test/non-valide")
def test_non_valide():
    _quitter_espace_encadrant()
    return render_template("test_non_valide.html")


# ---------------------------------------------------------------------------
# Espace Encadrant (protege par mot de passe, partie VIII.2 du memoire)
# ---------------------------------------------------------------------------
def _dashboard_actuel(cfg):
    """
    Construit le dictionnaire d'affichage (nom/niveau/couleur/scores/etc.)
    pour l'entite couramment configuree — soit la derniere passation reelle
    recue, soit un exemple de demonstration s'il n'y en a aucune. Factorise
    entre la route /admin (tableau de bord HTML) et /admin/apercu-jauge.png
    (image utilisee a la fois dans l'apercu du panneau et dans le mail de
    notification reellement envoye), afin que les deux representations
    soient toujours construites a partir des memes donnees.

    Important : la classe affichee (nom/niveau) provient toujours du modele
    entraine (calculer_scores_et_classe), pas d'un simple seuil sur le score
    composite — le modele apprend sa propre frontiere de decision a
    l'entrainement (partie VII.2), qui ne correspond pas exactement aux
    seuils illustratifs utilises ailleurs. La position du curseur sur la
    jauge est donc calculee a partir du NIVEAU retenu (centre de la bande 1
    a 5 correspondante, model_utils.curseur_depuis_niveau) plutot que du
    score composite brut, afin que l'intitule, les points de severite et le
    curseur soient toujours coherents entre eux.
    """
    if LAST_RESULT and LAST_RESULT["entite"] == cfg["entite"]:
        niveau = LAST_RESULT["classe"]["niveau"]
        return {
            "est_exemple": False,
            "reference": LAST_RESULT["reference"],
            "meta": f"Passation la plus récente reçue pour cette entité (réf. anonyme {LAST_RESULT['reference']}).",
            "nom": LAST_RESULT["classe"]["nom"],
            "niveau": niveau,
            "couleur": LAST_RESULT["classe"]["couleur"],
            "description": LAST_RESULT["classe"]["description"],
            "scores": LAST_RESULT["scores"],
            "composite_pct": model_utils.curseur_depuis_niveau(niveau),
        }
    exemple = model_utils.METEO_BY_CLE["Nuageux"]
    return {
        "est_exemple": True,
        "reference": "SF-0000",
        "meta": "Aucune passation reçue pour le moment pour cette entité — exemple de démonstration ci-dessous.",
        "nom": exemple["nom"],
        "niveau": exemple["niveau"],
        "couleur": exemple["couleur"],
        "description": exemple["description"],
        "scores": {"Charge mentale": 60, "Énergie disponible": 55, "Qualité du repos": 50, "Signal à surveiller": 58},
        "composite_pct": model_utils.curseur_depuis_niveau(exemple["niveau"]),
    }


@app.route("/admin")
def admin():
    if not session.get("admin_authentifie"):
        return render_template("admin_login.html")

    cfg = cfg_module.load_config()
    dashboard = _dashboard_actuel(cfg)

    mode_notification = "SMTP configuré" if all(
        os.environ.get(k) for k in ("SF_SMTP_HOST", "SF_SMTP_PORT", "SF_SMTP_USER", "SF_SMTP_PASSWORD")
    ) else "dry-run (voir notifications.log)"

    return render_template(
        "admin_panel.html",
        cfg=cfg,
        entites_disponibles=model_utils.ENTITES_DISPONIBLES,
        dashboard=dashboard,
        total_entite=db_utils.total_passations(cfg["entite"]),
        total_global=db_utils.total_passations(),
        mode_notification=mode_notification,
        enregistre=request.args.get("enregistre"),
        mot_de_passe_change=request.args.get("mdp_change"),
    )


@app.route("/admin/apercu-jauge.png")
def apercu_jauge():
    # Meme image que celle integree au mail de notification (gauge_image.py) :
    # permet de la verifier visuellement depuis l'Espace Encadrant sans
    # attendre un envoi SMTP reel. Protegee par la meme authentification que
    # le reste de l'Espace Encadrant.
    if not session.get("admin_authentifie"):
        return Response(status=403)
    cfg = cfg_module.load_config()
    dashboard = _dashboard_actuel(cfg)
    png = gauge_image.generer_image_jauge(dashboard["niveau"], dashboard["couleur"])
    return Response(png, mimetype="image/png")


@app.route("/admin/login", methods=["POST"])
def admin_login():
    cfg = cfg_module.load_config()
    mot_de_passe = request.form.get("mot_de_passe", "")
    if check_password_hash(cfg["password_hash"], mot_de_passe):
        session["admin_authentifie"] = True
        return redirect(url_for("admin"))
    return render_template("admin_login.html", erreur="Mot de passe incorrect.")


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("admin_authentifie", None)
    return redirect(url_for("accueil"))


@app.route("/admin/config", methods=["POST"])
def admin_config():
    if not session.get("admin_authentifie"):
        return redirect(url_for("admin"))
    entite = request.form.get("entite", "")
    email_n1 = request.form.get("email_n1", "")
    email_n1_secondaire = request.form.get("email_n1_secondaire", "").strip()
    cfg_module.update_entite_email(entite, email_n1, email_n1_secondaire)
    return redirect(url_for("admin", enregistre="1"))


@app.route("/admin/mot-de-passe", methods=["POST"])
def admin_password():
    if not session.get("admin_authentifie"):
        return redirect(url_for("admin"))
    nouveau = request.form.get("nouveau_mot_de_passe", "").strip()
    if nouveau:
        cfg_module.update_password(nouveau)
    return redirect(url_for("admin", mdp_change="1"))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
