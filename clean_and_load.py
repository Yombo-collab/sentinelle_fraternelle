"""
Nettoyage du jeu de donnees brut + chargement dans une base SQLite (prototype local)
"""
import sqlite3
import time
import pandas as pd
import numpy as np

df = pd.read_csv("dataset_sentinelle_fraternelle_brut.csv")
n_brut = len(df)

report = []

# 1. Doublons exacts
n_dup = df.duplicated(subset=[c for c in df.columns if c != "id_passation"]).sum()
df = df.drop_duplicates(subset=[c for c in df.columns if c != "id_passation"]).reset_index(drop=True)
report.append(("Doublons exacts detectes et supprimes", n_dup))

# 2. Valeurs manquantes
n_missing_sommeil = df["score_sommeil_alteration"].isna().sum()
n_missing_epuisement = df["score_epuisement_emoussement"].isna().sum()
df["score_sommeil_alteration"] = df["score_sommeil_alteration"].fillna(
    df.groupby("entite")["score_sommeil_alteration"].transform("median")
)
df["score_epuisement_emoussement"] = df["score_epuisement_emoussement"].fillna(
    df.groupby("entite")["score_epuisement_emoussement"].transform("median")
)
report.append(("Valeurs manquantes — score sommeil (imputation par mediane d'entite)", n_missing_sommeil))
report.append(("Valeurs manquantes — score epuisement/emoussement (imputation par mediane d'entite)", n_missing_epuisement))

# 3. Incoherences physiques (temps de reponse negatif)
n_incoh = (df["temps_reponse_moyen_ms"] < 0).sum()
df.loc[df["temps_reponse_moyen_ms"] < 0, "temps_reponse_moyen_ms"] = np.nan
df["temps_reponse_moyen_ms"] = df["temps_reponse_moyen_ms"].fillna(df["temps_reponse_moyen_ms"].median())
report.append(("Incoherences physiques — temps de reponse negatif (recalcule par mediane)", n_incoh))

n_propre = len(df)
df.to_csv("dataset_sentinelle_fraternelle_propre.csv", index=False, encoding="utf-8")

print(f"Lignes brutes : {n_brut} -> Lignes apres nettoyage : {n_propre}")
for label, val in report:
    print(f" - {label} : {val}")

# ---------------------------------------------------------------------------
# Chargement SQLite (base locale, prototype)
# ---------------------------------------------------------------------------
conn = sqlite3.connect(":memory:")
df.to_sql("passations", conn, if_exists="replace", index=False)

cur = conn.cursor()
print("\n--- Requetes SQL de controle ---")
cur.execute("SELECT niveau_vigilance, COUNT(*) FROM passations GROUP BY niveau_vigilance ORDER BY COUNT(*) DESC;")
for row in cur.fetchall():
    print(row)

cur.execute("""
    SELECT entite, ROUND(AVG(score_signal_tspt_global), 1) AS score_moyen
    FROM passations GROUP BY entite ORDER BY score_moyen DESC;
""")
print("\nScore signal TSPT moyen par entite :")
for row in cur.fetchall():
    print(row)

# ---------------------------------------------------------------------------
# Demonstration optimisation de requete (index) sur un volume etendu
# ---------------------------------------------------------------------------
big = pd.concat([df] * 70, ignore_index=True)  # volumetrie etendue pour rendre l'ecart mesurable
big["id_passation"] = [f"SF-{i:06d}" for i in range(len(big))]
big.to_sql("passations_volumetrie_test", conn, if_exists="replace", index=False)
print(f"\nTable de test volumetrique : {len(big)} lignes")

def timed_query(sql, n_runs=5):
    times = []
    for _ in range(n_runs):
        t0 = time.perf_counter()
        cur.execute(sql)
        cur.fetchall()
        times.append(time.perf_counter() - t0)
    return sum(times) / len(times)

sql_filter = "SELECT * FROM passations_volumetrie_test WHERE entite = 'CETSEO Marseille' AND niveau_vigilance = 'Orageux';"

t_sans_index = timed_query(sql_filter)
cur.execute("CREATE INDEX idx_entite_niveau ON passations_volumetrie_test(entite, niveau_vigilance);")
conn.commit()
t_avec_index = timed_query(sql_filter)

print(f"\nTemps moyen sans index : {t_sans_index*1000:.2f} ms")
print(f"Temps moyen avec index : {t_avec_index*1000:.2f} ms")
print(f"Gain : {(1 - t_avec_index/t_sans_index)*100:.1f} %")

# Export du dump SQL (schema + donnees de la table principale, pour livraison ZIP)
cur.execute("DROP TABLE passations_volumetrie_test;")
conn.commit()
with open("sentinelle_fraternelle_dump.sql", "w", encoding="utf-8") as f:
    for line in conn.iterdump():
        f.write(f"{line}\n")

conn.close()
print("\nDump SQL ecrit : sentinelle_fraternelle_dump.sql")
