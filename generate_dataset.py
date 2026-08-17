"""
Generation du jeu de donnees synthetique - Projet Sentinelle Fraternelle
Aucune donnee reelle n'est utilisee. Les scores simules representent des sorties
agregees d'une tache de classification implicite (temps de reaction), calibrees
sur les clusters de symptomes B a E du DSM-5-TR relatifs au trouble de stress
post-traumatique (hypervigilance, alteration du sommeil, evitement, emoussement
emotionnel), sans viser une equivalence diagnostique.

IMPORTANT : conformement au principe d'anonymat strict du dispositif, aucune
donnee RH ou biographique (grade, fonction, anciennete, nombre de projections
OPEX...) n'entre dans ce jeu de donnees ni dans le modele. La seule variable de
segmentation conservee est l'entite, qui n'est pas une donnee individuelle mais
un parametre saisi par l'administrateur au moment de l'installation de
l'application (au meme titre que l'adresse mail du N+1 destinataire), utilise
uniquement pour le routage des notifications et le suivi du taux d'usage — en
aucun cas comme variable predictive du modele.
"""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

N = 3000

ENTITES = [
    "DSEO Malakoff", "CLEO", "CSTA", "CETSEO Marseille", "BPIA Chalon-sur-Saone",
    "Depot Metropole Nord", "Depot Metropole Sud", "Antenne Outre-mer",
]

# ---------------------------------------------------------------------------
# 1. Parametre d'installation (admin), independant de la vulnerabilite
# ---------------------------------------------------------------------------
entite = rng.choice(ENTITES, size=N, p=[0.18, 0.14, 0.12, 0.10, 0.10, 0.14, 0.14, 0.08])

# ---------------------------------------------------------------------------
# 2. Variable latente de vulnerabilite (non observee, non basee sur une donnee
#    RH : elle represente uniquement l'etat psychologique reel simule d'un
#    individu, dont on ne dispose dans la vraie vie que via le signal
#    comportemental mesure par le test)
# ---------------------------------------------------------------------------
vulnerabilite_latente = rng.beta(a=1.6, b=4.2, size=N)  # distribution asymetrique realiste

# ---------------------------------------------------------------------------
# 3. Dimensions mesurees par la tache de classification implicite (0-100)
#    Chaque dimension = f(vulnerabilite latente) + bruit propre a la dimension
# ---------------------------------------------------------------------------
def score(weight=70, jitter=14):
    raw = 12 + weight * vulnerabilite_latente + rng.normal(0, jitter, size=N)
    return np.clip(raw, 0, 100).round(1)

anxiete_hypervigilance = score(weight=74, jitter=13)
epuisement_emoussement = score(weight=66, jitter=15)
sommeil_alteration = score(weight=68, jitter=16)
signal_tspt_global = score(weight=78, jitter=11)

temps_reponse_moyen_ms = np.clip(
    620 + 260 * vulnerabilite_latente + rng.normal(0, 60, size=N), 380, 1400
).round(0)

df = pd.DataFrame({
    "id_passation": [f"SF-{i:05d}" for i in range(1, N + 1)],
    "entite": entite,
    "score_anxiete_hypervigilance": anxiete_hypervigilance,
    "score_epuisement_emoussement": epuisement_emoussement,
    "score_sommeil_alteration": sommeil_alteration,
    "score_signal_tspt_global": signal_tspt_global,
    "temps_reponse_moyen_ms": temps_reponse_moyen_ms,
})

# ---------------------------------------------------------------------------
# 4. Variable cible : niveau de vigilance (5 classes, "meteo interieure")
#    construite a partir d'un score composite pondere des 4 dimensions
# ---------------------------------------------------------------------------
composite = (
    0.30 * df["score_anxiete_hypervigilance"]
    + 0.25 * df["score_epuisement_emoussement"]
    + 0.20 * df["score_sommeil_alteration"]
    + 0.25 * df["score_signal_tspt_global"]
)
quantiles = composite.quantile([0.45, 0.70, 0.87, 0.96]).values
labels = ["Ensoleille", "Voile", "Nuageux", "Orageux", "Tempetueux"]
niveau = pd.cut(composite, bins=[-np.inf, *quantiles, np.inf], labels=labels)
df["niveau_vigilance"] = niveau.astype(str)

# ---------------------------------------------------------------------------
# 5. Injection de cas realistes a nettoyer (valeurs manquantes, doublons,
#    incoherences) pour demontrer la phase de preparation des donnees.
#    Scenarios reels correspondants : reenvoi apres coupure reseau (doublons),
#    passation interrompue avant la fin d'un bloc de classification (valeurs
#    manquantes), bug d'horodatage cote client (temps de reponse negatif).
# ---------------------------------------------------------------------------
missing_idx = rng.choice(df.index, size=int(0.035 * N), replace=False)
df.loc[missing_idx, "score_sommeil_alteration"] = np.nan

missing_idx2 = rng.choice(df.index, size=int(0.02 * N), replace=False)
df.loc[missing_idx2, "score_epuisement_emoussement"] = np.nan

dup_rows = df.sample(n=25, random_state=7)
df = pd.concat([df, dup_rows], ignore_index=True)

incoh_idx = rng.choice(df.index, size=6, replace=False)
df.loc[incoh_idx, "temps_reponse_moyen_ms"] = -1

df.to_csv("dataset_sentinelle_fraternelle_brut.csv", index=False, encoding="utf-8")
print(f"Genere : {len(df)} lignes (dont doublons et valeurs manquantes injectes)")
print(df["niveau_vigilance"].value_counts())
