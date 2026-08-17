"""
Configuration administrateur de l'application Sentinelle Fraternelle.

Conformement a la partie VIII.2 du memoire, un petit nombre de parametres
sont enregistres ici : l'entite d'affectation et l'adresse mail du N+1
destinataire des notifications (avec, en complement facultatif, une
seconde adresse destinataire, par exemple pour un binome d'encadrement ou
un remplacant), modifiables a tout moment via l'Espace Encadrant, protege
par un mot de passe defini a l'installation (hashe, jamais stocke en
clair).

Aucune autre donnee (grade, fonction, anciennete, nombre de projections
OPEX...) n'est ni demandee ni stockee ici ou ailleurs dans l'application.
"""
import json
import os
from werkzeug.security import generate_password_hash

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")

# Mot de passe par defaut a la premiere installation. A CHANGER IMMEDIATEMENT
# depuis l'Espace Encadrant (le hash est recalcule des le premier changement).
DEFAULT_PASSWORD = "sentinelle"

DEFAULT_CONFIG = {
    "entite": "Direction du Service de l'Energie Operationnelle (DSEO) - Malakoff",
    # Valeur volontairement non fonctionnelle : elle doit etre remplacee par
    # la vraie adresse du N+1 depuis l'Espace Encadrant avant tout envoi
    # reel (voir README.md). Le prefixe "A-CONFIGURER" evite de confondre
    # ce placeholder avec une adresse valide dans les apercus/mails de test.
    "email_n1": "A-CONFIGURER@remplacer-cette-adresse.fr",
    # Seconde adresse destinataire, facultative (chaine vide si non utilisee).
    # Recoit une copie strictement identique de la notification envoyee a
    # l'adresse principale : ni la logique de calcul, ni le principe de
    # non-stockage ne changent, seul le nombre de destinataires varie.
    "email_n1_secondaire": "",
    "password_hash": generate_password_hash(DEFAULT_PASSWORD),
}


def load_config():
    if not os.path.exists(CONFIG_PATH):
        save_config(DEFAULT_CONFIG)
        return dict(DEFAULT_CONFIG)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    # Complete une config existante (ecrite par une version anterieure de
    # l'application, avant l'ajout de la seconde adresse destinataire) avec
    # les cles par defaut manquantes, plutot que de lever une KeyError.
    modifie = False
    for cle, valeur in DEFAULT_CONFIG.items():
        if cle not in cfg:
            cfg[cle] = valeur
            modifie = True
    if modifie:
        save_config(cfg)
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def update_entite_email(entite, email_n1, email_n1_secondaire=""):
    cfg = load_config()
    cfg["entite"] = entite
    cfg["email_n1"] = email_n1
    cfg["email_n1_secondaire"] = email_n1_secondaire
    save_config(cfg)
    return cfg


def update_password(new_password):
    cfg = load_config()
    cfg["password_hash"] = generate_password_hash(new_password)
    save_config(cfg)
    return cfg
