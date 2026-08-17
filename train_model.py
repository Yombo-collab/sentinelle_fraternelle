"""
Entrainement, evaluation et serialisation du modele de classification
multi-classe (5 niveaux de vigilance) - Projet Sentinelle Fraternelle.

Ce script reprend a l'identique la demarche documentee en partie VII.2 du
memoire (comparaison de 4 candidats, selection par accuracy, ajustement du
seuil de decision sur la classe Tempetueux) et ajoute la serialisation du
pipeline retenu (model.joblib) pour une integration directe dans l'application
Flask (app/model_utils.py), qui charge ce fichier une seule fois au demarrage.

Usage :
    cd sentinelle_fraternelle_app/model
    python train_model.py
"""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, classification_report, recall_score

DATA_PATH = "../data/dataset_sentinelle_fraternelle_propre.csv"
MODEL_PATH = "sentinelle_fraternelle_model.joblib"
META_PATH = "model_meta.json"

df = pd.read_csv(DATA_PATH)

LABELS = ["Ensoleille", "Voile", "Nuageux", "Orageux", "Tempetueux"]

# Aucune donnee RH/biographique : uniquement les signaux comportementaux
# mesures par le test lui-meme. L'entite (parametre d'installation, non
# individuel) est conservee dans le jeu de donnees pour le suivi d'usage
# mais volontairement exclue des variables predictives du modele.
num_features = [
    "score_anxiete_hypervigilance", "score_epuisement_emoussement",
    "score_sommeil_alteration", "score_signal_tspt_global", "temps_reponse_moyen_ms",
]

X = df[num_features]
y = pd.Categorical(df["niveau_vigilance"], categories=LABELS, ordered=True)

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.30, random_state=42, stratify=y
)

preprocess = ColumnTransformer([
    ("num", StandardScaler(), num_features),
])

models = {
    "Regression logistique": LogisticRegression(max_iter=1000, multi_class="multinomial"),
    "K plus proches voisins (k=15)": KNeighborsClassifier(n_neighbors=15),
    "Arbre de decision": DecisionTreeClassifier(max_depth=8, random_state=42),
    "Foret aleatoire (Random Forest)": RandomForestClassifier(
        n_estimators=300, max_depth=12, random_state=42, class_weight="balanced"
    ),
}

results = {}
print("--- Comparaison des candidats (accuracy sur jeu de test, 30%) ---")
for name, clf in models.items():
    pipe = Pipeline([("prep", preprocess), ("clf", clf)])
    pipe.fit(X_train, y_train)
    y_pred = pipe.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    recall_tempetueux = recall_score(y_test, y_pred, labels=["Tempetueux"], average="macro")
    results[name] = (acc, recall_tempetueux, pipe)
    print(f"{name:38s} accuracy = {acc:.3f}   rappel classe 'Tempetueux' = {recall_tempetueux:.3f}")

best_name = max(results, key=lambda k: results[k][0])
best_acc, best_recall, best_pipe = results[best_name]
print(f"\nModele retenu : {best_name} (accuracy = {best_acc:.3f})")

y_pred_best = best_pipe.predict(X_test)
report = classification_report(y_test, y_pred_best, labels=LABELS, digits=3)
print("\n--- Rapport de classification (modele retenu) ---")
print(report)
with open("classification_report.txt", "w", encoding="utf-8") as f:
    f.write(f"Modele retenu : {best_name}\n\n")
    f.write(report)

# ---------------------------------------------------------------------------
# Matrice de confusion
# ---------------------------------------------------------------------------
cm = confusion_matrix(y_test, y_pred_best, labels=LABELS)
fig, ax = plt.subplots(figsize=(5.6, 5.0), dpi=200)
im = ax.imshow(cm, cmap="Blues")
ax.set_xticks(range(len(LABELS)))
ax.set_yticks(range(len(LABELS)))
ax.set_xticklabels(LABELS, rotation=40, ha="right", fontsize=9)
ax.set_yticklabels(LABELS, fontsize=9)
ax.set_xlabel("Classe predite", fontsize=10)
ax.set_ylabel("Classe reelle", fontsize=10)
for i in range(len(LABELS)):
    for j in range(len(LABELS)):
        ax.text(j, i, cm[i, j], ha="center", va="center",
                 color="white" if cm[i, j] > cm.max() / 2 else "black", fontsize=9)
plt.title(f"Matrice de confusion — {best_name}", fontsize=10)
plt.tight_layout()
plt.savefig("confusion_matrix.png", facecolor="white")
plt.close()

# ---------------------------------------------------------------------------
# Importance des variables (explicabilite)
# ---------------------------------------------------------------------------
all_names = num_features
clf_final = best_pipe.named_steps["clf"]

if hasattr(clf_final, "feature_importances_"):
    importances = clf_final.feature_importances_
    xlabel = "Importance relative (Gini)"
elif hasattr(clf_final, "coef_"):
    importances = np.abs(clf_final.coef_).mean(axis=0)
    xlabel = "Poids moyen (valeur absolue des coefficients, |beta|)"
else:
    importances = None

if importances is not None:
    order = np.argsort(importances)[::-1][:10]
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=200)
    ax.barh([all_names[i] for i in order][::-1], importances[order][::-1], color="#2E5266")
    ax.set_xlabel(xlabel, fontsize=9)
    plt.title(f"Importance des variables — {best_name}", fontsize=10)
    plt.tight_layout()
    plt.savefig("feature_importance.png", facecolor="white")
    plt.close()

# ---------------------------------------------------------------------------
# Verification de la robustesse du modele par entite de deploiement
# ---------------------------------------------------------------------------
X_test_copy = X_test.copy()
X_test_copy["entite"] = df.loc[X_test.index, "entite"].values
X_test_copy["y_true"] = np.array(y_test)
X_test_copy["y_pred"] = y_pred_best
print("\n--- Verification de robustesse par entite de deploiement (accuracy par sous-groupe) ---")
robustesse = []
for ent, grp in X_test_copy.groupby("entite"):
    acc_grp = accuracy_score(grp["y_true"], grp["y_pred"])
    robustesse.append((ent, len(grp), acc_grp))
    print(f"{ent:24s} n={len(grp):4d}  accuracy = {acc_grp:.3f}")

with open("equite_par_groupe.txt", "w", encoding="utf-8") as f:
    for ent, n, acc_grp in robustesse:
        f.write(f"{ent};{n};{acc_grp:.3f}\n")

# ---------------------------------------------------------------------------
# Application du principe ethique "priorite aux faux positifs" (charte, art. 6)
# ---------------------------------------------------------------------------
proba = best_pipe.predict_proba(X_test)
classes_order = list(best_pipe.named_steps["clf"].classes_)
idx_tempetueux = classes_order.index("Tempetueux")

SEUIL_ALERTE = 0.22
override = proba[:, idx_tempetueux] > SEUIL_ALERTE
y_pred_ajuste = np.where(override, "Tempetueux", y_pred_best)

recall_avant = recall_score(y_test, y_pred_best, labels=["Tempetueux"], average="macro")
recall_apres = recall_score(y_test, y_pred_ajuste, labels=["Tempetueux"], average="macro")
acc_avant = accuracy_score(y_test, y_pred_best)
acc_apres = accuracy_score(y_test, y_pred_ajuste)

print("\n--- Ajustement du seuil de decision (priorite aux faux positifs, seuil = %.2f) ---" % SEUIL_ALERTE)
print(f"Rappel classe 'Tempetueux' avant ajustement : {recall_avant:.3f}")
print(f"Rappel classe 'Tempetueux' apres ajustement  : {recall_apres:.3f}")
print(f"Accuracy globale avant ajustement : {acc_avant:.3f}")
print(f"Accuracy globale apres ajustement  : {acc_apres:.3f}")

with open("ajustement_seuil.txt", "w", encoding="utf-8") as f:
    f.write(f"Seuil d'alerte Tempetueux;{SEUIL_ALERTE}\n")
    f.write(f"Rappel avant;{recall_avant:.4f}\n")
    f.write(f"Rappel apres;{recall_apres:.4f}\n")
    f.write(f"Accuracy avant;{acc_avant:.4f}\n")
    f.write(f"Accuracy apres;{acc_apres:.4f}\n")

with open("model_summary.txt", "w", encoding="utf-8") as f:
    f.write("Comparaison des candidats :\n")
    for name, (acc, rec, _) in results.items():
        f.write(f"{name};{acc:.4f};{rec:.4f}\n")
    f.write(f"\nModele retenu : {best_name}\n")
    f.write(f"Accuracy test (30%) : {best_acc:.4f}\n")
    f.write(f"Rappel classe Tempetueux : {best_recall:.4f}\n")

# ---------------------------------------------------------------------------
# Serialisation du pipeline retenu + metadonnees, pour integration Flask
# ---------------------------------------------------------------------------
joblib.dump(best_pipe, MODEL_PATH)

meta = {
    "modele_retenu": best_name,
    "features": num_features,
    "labels": LABELS,
    "seuil_alerte_tempetueux": SEUIL_ALERTE,
    "classe_a_seuil_ajuste": "Tempetueux",
    "accuracy_test": round(float(best_acc), 4),
    "rappel_tempetueux_avant_ajustement": round(float(recall_avant), 4),
    "rappel_tempetueux_apres_ajustement": round(float(recall_apres), 4),
}
with open(META_PATH, "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print(f"\nModele serialise : {MODEL_PATH}")
print(f"Metadonnees ecrites : {META_PATH}")
