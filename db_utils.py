"""
Acces a la base locale des compteurs d'usage (partie VIII.5 et VI.1 du
memoire). Cette base ne contient qu'un compteur agrege de passations
reussies par entite et par mois : aucun score, aucun temps de reaction,
aucune donnee individuelle.
"""
import os
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE_DIR, "db", "compteurs.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "db", "schema_compteurs.sql")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    # Le schema utilise CREATE TABLE/INDEX IF NOT EXISTS : l'appliquer a
    # chaque connexion est donc sans effet si la base existe deja, et evite
    # de dependre d'une simple verification d'existence du fichier (fragile
    # si un fichier vide a pu etre cree lors d'une precedente tentative
    # avortee, par exemple sur un systeme de fichiers reseau).
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    return conn


def incrementer_compteur(entite):
    annee_mois = datetime.now().strftime("%Y-%m")
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO compteur_usage (entite, annee_mois, nb_passations)
        VALUES (?, ?, 1)
        ON CONFLICT(entite, annee_mois)
        DO UPDATE SET nb_passations = nb_passations + 1;
        """,
        (entite, annee_mois),
    )
    conn.commit()
    conn.close()


def total_passations(entite=None):
    conn = get_connection()
    cur = conn.cursor()
    if entite:
        cur.execute("SELECT COALESCE(SUM(nb_passations), 0) FROM compteur_usage WHERE entite = ?;", (entite,))
    else:
        cur.execute("SELECT COALESCE(SUM(nb_passations), 0) FROM compteur_usage;")
    total = cur.fetchone()[0]
    conn.close()
    return total
