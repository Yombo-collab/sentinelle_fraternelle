"""
Coeur de calcul de l'application Sentinelle Fraternelle : tirage des mots,
calcul du D-score par dimension (Greenwald, Nosek & Banaji, 2003), puis
classification par le modele de regression logistique multinomiale entraine
en partie VII.2 du memoire, avec ajustement du seuil de decision sur la
classe Tempetueux (charte ethique, article 6).

Ce module est charge une seule fois au demarrage de l'application (voir
app.py), conformement au principe decrit en partie VIII.5 : le modele et le
dictionnaire de mots sont charges en memoire au demarrage plutot qu'a chaque
passation, ce qui limite le temps de calcul et evite toute dependance a un
service distant.
"""
import json
import math
import os
import random

import joblib
import pandas as pd

BASE_DIR = os.path.dirname(__file__)
DICTIONNAIRE_PATH = os.path.join(BASE_DIR, "resources", "dictionnaire_mots_test.json")
MODEL_PATH = os.path.join(BASE_DIR, "model", "sentinelle_fraternelle_model.joblib")
META_PATH = os.path.join(BASE_DIR, "model", "model_meta.json")

# ---------------------------------------------------------------------------
# Chargement du dictionnaire de mots (120 mots, 30 par dimension)
# ---------------------------------------------------------------------------
with open(DICTIONNAIRE_PATH, "r", encoding="utf-8") as f:
    DICTIONNAIRE = json.load(f)["dimensions"]

# Correspondance entre la cle du dictionnaire de mots et la colonne du jeu
# de donnees / variable d'entree du modele (partie VII.1 du memoire).
MAP_DIM_TO_FEATURE = {
    "anxiete_hypervigilance": "score_anxiete_hypervigilance",
    "epuisement_emoussement": "score_epuisement_emoussement",
    "alteration_sommeil": "score_sommeil_alteration",
    "signal_global_sspt": "score_signal_tspt_global",
}

DIMENSION_LABELS = {
    "anxiete_hypervigilance": "Charge mentale",
    "epuisement_emoussement": "Énergie disponible",
    "alteration_sommeil": "Qualité du repos",
    "signal_global_sspt": "Signal à surveiller",
}

DIMENSIONS = list(MAP_DIM_TO_FEATURE.keys())

MOTS_ASSOCIES_PAR_DIMENSION = 3
MOTS_OPPOSES_PAR_DIMENSION = 2

# ---------------------------------------------------------------------------
# Niveaux de la meteo interieure (memoire, partie VIII.3 et VIII.4)
# ---------------------------------------------------------------------------
METEO = [
    {"cle": "Ensoleille", "nom": "Ensoleillé", "niveau": 1, "seuil": 30, "couleur": "#3FA96A",
     "description": "Aucun signal particulier détecté. Suivi de routine."},
    {"cle": "Voile", "nom": "Voilé", "niveau": 2, "seuil": 48, "couleur": "#8BB43F",
     "description": "Quelques signaux isolés. Vigilance de routine suffisante."},
    {"cle": "Nuageux", "nom": "Nuageux", "niveau": 3, "seuil": 64, "couleur": "#E0A52C",
     "description": "Signaux à surveiller. Un temps d'échange informel est recommandé dans les prochains jours."},
    {"cle": "Orageux", "nom": "Orageux", "niveau": 4, "seuil": 80, "couleur": "#E0752C",
     "description": "Plusieurs signaux convergents. Un entretien rapproché avec l'agent est conseillé."},
    {"cle": "Tempetueux", "nom": "Tempétueux", "niveau": 5, "seuil": 999, "couleur": "#C94444",
     "description": "Signaux marqués sur plusieurs dimensions. Orientation vers le service de santé recommandée sans délai."},
]
METEO_BY_CLE = {m["cle"]: m for m in METEO}

# Ponderation du score composite (partie VII, generate_dataset.py / VIII.5).
# Centralisee ici pour que la meteo affichee (intitule + niveau) et la
# position du curseur sur la jauge (partie VIII.4) soient TOUJOURS calculees
# a partir de la meme valeur, plutot que recalculees separement au risque
# de diverger.
POIDS_COMPOSITE = {
    "anxiete_hypervigilance": 0.30,
    "epuisement_emoussement": 0.25,
    "alteration_sommeil": 0.20,
    "signal_global_sspt": 0.25,
}


def calculer_composite(scores_par_dimension):
    return sum(POIDS_COMPOSITE[dim] * scores_par_dimension[dim] for dim in DIMENSIONS)


def classer_composite(composite):
    for m in METEO:
        if composite < m["seuil"]:
            return m
    return METEO[-1]


def curseur_depuis_niveau(niveau):
    """
    Position (en %, 0-100) du curseur sur la jauge a 5 paliers, centree sur
    le palier correspondant au niveau retenu par le modele. Fonction
    partagee entre l'Espace Encadrant (app.py) et l'image de jauge integree
    au mail de notification (gauge_image.py), afin que les deux
    representations soient toujours strictement identiques (partie VIII.4
    du memoire).
    """
    return (niveau - 1) * 20 + 10

# Entites reelles du SEO, utilisees dans le selecteur de l'Espace Encadrant
# (partie VIII.2). Cette liste est distincte des 8 entites agregees utilisees
# pour la verification de robustesse du modele en partie VII.2 : elle offre
# la granularite complete necessaire au routage des notifications, tandis que
# le controle de robustesse du modele s'appuie sur un regroupement plus large,
# suffisant pour verifier l'absence de biais par contexte de deploiement.
ENTITES_DISPONIBLES = {
    "Directions et centres": [
        "Direction du Service de l'Énergie Opérationnelle (DSEO) — Malakoff",
        "Commandement de la Logistique de l'Énergie Opérationnelle (CLEO) — Nancy",
        "Centre de Soutien Technique et Administratif (CSTA) — Nancy",
        "Centre de Soutien Logistique du Service de l'Énergie Opérationnelle (CSLSEO) — Montereau",
        "Base Pétrolière Interarmées (BPIA) — Chalon-sur-Saône",
        "Centre d'Expertise Technique du Service de l'Énergie Opérationnelle (CETSEO) — Marseille",
    ],
    "Dépôts": [
        f"Dépôt de {ville}" for ville in [
            "Cherbourg", "Landivisiau", "Brest", "Lann Bihoué", "Evreux", "Villacoublay",
            "Orléans", "Saint-Dizier", "Etain-Rouvres", "Phalsbourg", "Nancy", "Luxeuil",
            "Avord", "Aulnat", "Cognac", "Cazaux", "Mont de Marsan", "Dax", "Pau", "Orange",
            "Istres", "Canjuers", "Le Cannet", "Toulon", "Solenzara", "Satory", "Bouy",
            "Sarrebourg", "Chaumont", "Lanvéoc-Poulmic", "Mérignac", "Salon", "Hyères",
            "Bordeaux", "Marseille", "Metz", "Saint-Germain-en-Laye", "Rennes",
        ]
    ],
}

# ---------------------------------------------------------------------------
# Chargement du modele (une seule fois, au demarrage du module)
# ---------------------------------------------------------------------------
_MODEL = None
_META = None


def _entrainer_modele_secours():
    """
    Reentraine un modele de secours directement dans l'environnement
    d'execution courant. Appelee automatiquement si le modele serialise
    livre avec l'application (model/sentinelle_fraternelle_model.joblib) ne
    peut pas etre charge — typiquement une AttributeError ou ModuleNotFoundError
    lorsque la version de scikit-learn installee localement differe de celle
    utilisee pour serialiser le fichier a l'origine (voir README, section
    Depannage). Reproduit les parametres de la regression logistique
    retenue en partie VII.2 du memoire, en entrainant sur l'integralite du
    jeu de donnees propre plutot que sur le seul jeu d'entrainement, puisque
    l'objectif ici est la disponibilite du service, pas une nouvelle
    evaluation (celle-ci reste documentee dans model/train_model.py).
    """
    from sklearn.pipeline import Pipeline
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression

    print("[model_utils] Reentrainement automatique du modele dans l'environnement local...")

    data_path = os.path.join(BASE_DIR, "data", "dataset_sentinelle_fraternelle_propre.csv")
    df = pd.read_csv(data_path)
    features = [
        "score_anxiete_hypervigilance", "score_epuisement_emoussement",
        "score_sommeil_alteration", "score_signal_tspt_global", "temps_reponse_moyen_ms",
    ]
    X = df[features]
    y = df["niveau_vigilance"]

    pipe = Pipeline([
        ("prep", ColumnTransformer([("num", StandardScaler(), features)])),
        ("clf", LogisticRegression(max_iter=1000, multi_class="multinomial")),
    ])
    pipe.fit(X, y)

    meta = {
        "modele_retenu": "Régression logistique (réentraînée automatiquement — voir README, Dépannage)",
        "features": features,
        "labels": ["Ensoleille", "Voile", "Nuageux", "Orageux", "Tempetueux"],
        "seuil_alerte_tempetueux": 0.22,
        "classe_a_seuil_ajuste": "Tempetueux",
    }

    try:
        joblib.dump(pipe, MODEL_PATH)
        with open(META_PATH, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print(f"[model_utils] Modele reentraine et sauvegarde dans {MODEL_PATH}")
    except OSError as e:
        # Si l'ecriture echoue (droits, systeme de fichiers en lecture
        # seule...), le modele reste utilisable en memoire pour la session
        # en cours, mais devra etre reentraine a chaque redemarrage.
        print(f"[model_utils] Modele reentraine mais non sauvegarde sur disque ({e}).")

    return pipe, meta


def get_model():
    global _MODEL, _META
    if _MODEL is not None:
        return _MODEL, _META

    if os.path.exists(MODEL_PATH):
        try:
            _MODEL = joblib.load(MODEL_PATH)
            with open(META_PATH, "r", encoding="utf-8") as f:
                _META = json.load(f)
            return _MODEL, _META
        except Exception as e:
            print(f"[model_utils] Impossible de charger le modele fourni "
                  f"({type(e).__name__}: {e}). Cause probable : version de "
                  f"scikit-learn differente de celle utilisee a l'entrainement.")

    _MODEL, _META = _entrainer_modele_secours()
    return _MODEL, _META


# ---------------------------------------------------------------------------
# Tirage aleatoire de la session de test (partie VII.1 : 5 mots par
# dimension, 3 associes + 2 opposes, soit 20 mots au total)
# ---------------------------------------------------------------------------
def tirer_session_mots():
    session = []
    for dim in DIMENSIONS:
        entree = DICTIONNAIRE[dim]
        pool_associes = entree["associes_explicites"] + entree["associes_implicites"]
        pool_opposes = entree["opposes_explicites"] + entree["opposes_implicites"]
        for mot in random.sample(pool_associes, MOTS_ASSOCIES_PAR_DIMENSION):
            session.append({"mot": mot, "dimension": dim, "pole": "associe"})
        for mot in random.sample(pool_opposes, MOTS_OPPOSES_PAR_DIMENSION):
            session.append({"mot": mot, "dimension": dim, "pole": "oppose"})
    random.shuffle(session)
    return session


# ---------------------------------------------------------------------------
# Calcul du D-score (Greenwald, Nosek & Banaji, 2003), partie VII.1
# ---------------------------------------------------------------------------
def _moyenne(valeurs):
    return sum(valeurs) / len(valeurs)


def _ecart_type(valeurs):
    m = _moyenne(valeurs)
    variance = sum((v - m) ** 2 for v in valeurs) / len(valeurs)
    return math.sqrt(variance)


def calculer_dscore(reponses_dimension):
    """reponses_dimension : liste de dict {rt_ms, congruent (bool)}"""
    tous_rt = [r["rt_ms"] for r in reponses_dimension]
    rt_congruents = [r["rt_ms"] for r in reponses_dimension if r["congruent"]]
    rt_incongruents = [r["rt_ms"] for r in reponses_dimension if not r["congruent"]]
    if not rt_congruents or not rt_incongruents:
        return 0.0
    sd = _ecart_type(tous_rt) or 1.0
    return (_moyenne(rt_incongruents) - _moyenne(rt_congruents)) / sd


def score_depuis_dscore(d):
    return max(0.0, min(100.0, 50 + 25 * d))


# ---------------------------------------------------------------------------
# Controle de validite des reponses (partie VI.3 et IX du memoire)
#
# Le D-score n'a de sens que si le repondant lit effectivement chaque mot et
# repond en fonction de son contenu. Un repondant qui appuie systematiquement
# sur la meme touche sans lire ne produit pas un score neutre : le partage
# congruent/incongruent restant fixe par le materiel de test (appartenance
# lexicale du mot, effet d'apprentissage moteur au fil de la passation), un
# score non nul et reproductible peut apparaitre sans refleter une
# association implicite reelle. C'est un biais connu des mesures de type IAT
# (Greenwald, Nosek & Banaji, 2003) : les protocoles serieux excluent les
# passations "au hasard" ou trop rapides plutot que de les interpreter.
#
# Le controle porte sur la DUREE TOTALE de la passation (somme des 20 temps
# de reponse), et non sur leur seule moyenne : un "martelage" rythmique des
# touches A/P (alternance rapide sans lecture des mots) produit des appuis
# individuellement compris entre 150 et 350 ms selon la dexterite de la
# personne, un intervalle qui peut rester, pris isolement, au-dessus d'un
# seuil moyen fixe trop bas pour etre discriminant, tout en ne correspondant
# a aucune lecture reelle du mot affiche. Exiger une duree totale minimale
# equivaut, sur 20 essais, a un seuil moyen plus eleve (400 ms/essai) que le
# seuil de 300 ms par essai habituellement retenu pour exclure un essai
# individuel dans les protocoles IAT de reference, ce qui laisse une marge
# de securite deliberee plutot que de se caler exactement sur ce minimum.
# ---------------------------------------------------------------------------
TEMPS_TOTAL_MIN_MS = 8000   # duree totale minimale plausible pour lire et
                             # categoriser les 20 mots de la passation (soit
                             # 400 ms/mot en moyenne). Une passation plus
                             # courte que ce seuil, y compris un "martelage"
                             # rythmique des touches sans lecture, est rejetee.
ECART_TYPE_RT_MIN_MS = 25   # variabilite minimale attendue entre 20 reponses
                             # humaines ; en dessous, les temps sont trop
                             # uniformes pour etre credibles (clic mecanique).


def verifier_validite_reponses(reponses):
    """
    reponses : liste de dict {mot, dimension, pole, choix, rt_ms}
    Retourne (valide: bool, motif: str ou None).
    """
    tous_rt = [r["rt_ms"] for r in reponses]
    tous_choix = {r["choix"] for r in reponses}

    if len(tous_choix) <= 1:
        return False, "Vous avez répondu la même chose à tous les mots."

    if sum(tous_rt) < TEMPS_TOTAL_MIN_MS:
        return False, "La passation a été trop rapide pour correspondre à une lecture réelle des mots."

    if _ecart_type(tous_rt) < ECART_TYPE_RT_MIN_MS:
        return False, "Les temps de réponse sont anormalement uniformes d'un mot à l'autre."

    return True, None


# ---------------------------------------------------------------------------
# Calcul des scores dimensionnels + classification finale
# ---------------------------------------------------------------------------
def calculer_scores_et_classe(reponses):
    """
    reponses : liste de dict {mot, dimension, pole, choix, rt_ms}
    Retourne (scores: dict[dimension_label -> 0..100], temps_moyen_ms,
              classe_info: dict du niveau METEO retenu, probabilites: dict,
              composite: score agrege 0..100 utilise pour la position du
              curseur sur la jauge — partie VIII.4 du memoire)
    """
    for r in reponses:
        r["congruent"] = (r["pole"] == "associe" and r["choix"] == "MOI") or \
                          (r["pole"] == "oppose" and r["choix"] == "AUTRES")

    scores_par_dimension = {}
    for dim in DIMENSIONS:
        reponses_dim = [r for r in reponses if r["dimension"] == dim]
        d = calculer_dscore(reponses_dim)
        scores_par_dimension[dim] = score_depuis_dscore(d)

    temps_moyen_ms = _moyenne([r["rt_ms"] for r in reponses])

    model, meta = get_model()
    features = meta["features"]
    row = {
        "score_anxiete_hypervigilance": scores_par_dimension["anxiete_hypervigilance"],
        "score_epuisement_emoussement": scores_par_dimension["epuisement_emoussement"],
        "score_sommeil_alteration": scores_par_dimension["alteration_sommeil"],
        "score_signal_tspt_global": scores_par_dimension["signal_global_sspt"],
        "temps_reponse_moyen_ms": temps_moyen_ms,
    }
    X = pd.DataFrame([row], columns=features)

    proba = model.predict_proba(X)[0]
    classes = list(model.named_steps["clf"].classes_) if hasattr(model, "named_steps") else list(model.classes_)
    proba_par_classe = dict(zip(classes, proba))

    classe_predite = classes[int(proba.argmax())]

    seuil = meta.get("seuil_alerte_tempetueux", 0.22)
    classe_ajustee = meta.get("classe_a_seuil_ajuste", "Tempetueux")
    if proba_par_classe.get(classe_ajustee, 0.0) > seuil:
        classe_predite = classe_ajustee

    classe_info = METEO_BY_CLE[classe_predite]
    composite = calculer_composite(scores_par_dimension)

    scores_affichage = {
        DIMENSION_LABELS[dim]: round(val, 1) for dim, val in scores_par_dimension.items()
    }

    return scores_affichage, round(temps_moyen_ms, 1), classe_info, proba_par_classe, round(composite, 1)
