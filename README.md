# Sentinelle Fraternelle — livrable technique

Prototype fonctionnel du dispositif décrit dans la thèse professionnelle
« Sentinelle Fraternelle » (Mastère Data & Intelligence Artificielle,
certification RNCP 37137). Ce dossier contient l'application web, le jeu de
données simulé, le modèle de classification entraîné, la base locale, et un
notebook de tests. Il complète le mémoire (parties VII et VIII) : chaque
choix de conception y est justifié en détail et n'est pas répété ici.

**Statut : prototype de recherche, données entièrement simulées, aucune
validation psychométrique clinique à ce stade (voir partie IX du mémoire).**

## Structure du dossier

```
sentinelle_fraternelle_app/
├── app.py                  # Application Flask (routes, orchestration)
├── model_utils.py          # Tirage des mots, D-score, classification
├── notifications.py        # Envoi de la notification au N+1 (dry-run par défaut)
├── db_utils.py              # Base locale des compteurs d'usage (SQLite)
├── config.py                # Configuration administrateur (entité, N+1, mot de passe)
├── requirements.txt
├── templates/                # Gabarits Jinja2 (accueil, test, confirmation, admin)
├── static/                   # CSS et JavaScript
├── resources/
│   └── dictionnaire_mots_test.json   # 120 mots, 30 par dimension (partie VII.1)
├── model/
│   ├── train_model.py        # Entraînement + sérialisation du modèle
│   ├── sentinelle_fraternelle_model.joblib   # Modèle retenu (généré)
│   └── model_meta.json       # Métadonnées (seuil de décision, variables, etc.)
├── data/
│   ├── generate_dataset.py   # Génération du jeu de données synthétique
│   ├── clean_and_load.py     # Nettoyage, chargement SQLite, mesure d'optimisation
│   ├── dataset_sentinelle_fraternelle_brut.csv
│   ├── dataset_sentinelle_fraternelle_propre.csv
│   └── sentinelle_fraternelle_dump.sql   # Dump SQL du jeu de données nettoyé
├── db/
│   └── schema_compteurs.sql  # Schéma de la base de compteurs (créée au 1er lancement)
└── notebook/
    └── sentinelle_fraternelle_tests.ipynb   # Tests exécutés (30/30) + visualisations
```

## Installation

Python 3.10 ou supérieur recommandé.

```bash
cd sentinelle_fraternelle_app
python -m venv venv
source venv/bin/activate        # Windows : venv\Scripts\activate
pip install -r requirements.txt
```

## Régénérer le jeu de données et le modèle (optionnel)

Le jeu de données et le modèle sont déjà fournis dans `data/` et `model/`.
Pour les régénérer à l'identique :

```bash
cd data
python generate_dataset.py
python clean_and_load.py
cd ../model
python train_model.py
```

`train_model.py` réentraîne les quatre candidats, sélectionne la régression
logistique, et écrit `sentinelle_fraternelle_model.joblib` ainsi que
`model_meta.json`, chargés par `model_utils.py` au démarrage de l'application.

## Lancer l'application

```bash
python app.py
```

L'application est accessible sur `http://127.0.0.1:5000`.

- **Parcours personnel** : accueil (trois cartes) → test « Un instant
  Sentinelle » (20 mots, touches A / P ou clic) → confirmation d'envoi
  uniquement. Aucun résultat individuel n'est jamais affiché au personnel.
- **Espace Encadrant** (`/admin`) : mot de passe par défaut `sentinelle`,
  **à changer immédiatement** depuis l'application une fois connecté.
  Permet de configurer l'entité et l'adresse du N+1, et affiche la dernière
  météo transmise pour l'entité configurée.

Au premier lancement, l'application crée automatiquement :
- `config.json` (entité par défaut + mot de passe par défaut, hashé) ;
- `db/compteurs.db` (base des compteurs d'usage, vide) ;
- `notifications.log` (journal des notifications envoyées).

Ces trois fichiers sont propres à chaque installation et ne doivent pas être
partagés tels quels entre plusieurs déploiements.

## Identifiants et accès (jury / évaluation)

- **Accès administrateur (Espace Encadrant)** : mot de passe de test
  `sentinelle` (voir ci-dessus). Aucun autre compte ni identifiant de
  connexion n'existe côté « Parcours personnel », qui ne demande aucune
  authentification, conformément au principe de participation anonyme et
  volontaire décrit en partie VI.3 du mémoire.
- **Base de données locale** : SQLite, fichier `db/compteurs.db`, sans
  serveur ni identifiants réseau (par nature, un fichier SQLite local ne
  requiert pas d'authentification). Pour l'inspecter directement :
  ```bash
  sqlite3 db/compteurs.db
  sqlite> .tables
  sqlite> SELECT * FROM compteur_usage;
  ```
  Le schéma est documenté dans `db/schema_compteurs.sql` et en annexe C du
  mémoire. Le fichier `data/sentinelle_fraternelle_dump.sql` fourni dans
  l'archive contient le dump SQL du jeu de données d'entraînement nettoyé.
- **Compatibilité navigateurs** : l'application a été développée et testée
  au fil du projet sous Chrome. Une vérification croisée sur au moins un
  second navigateur (Firefox, Safari ou Edge) reste à consigner avant la
  remise finale — voir la liste des vérifications manuelles ci-dessous.

## Exposer une démonstration accessible au jury

L'application est conçue pour un déploiement local (partie VIII.1 du
mémoire), cohérent avec les exigences de cybersécurité de défense du SEO.
Pour autant, si une URL temporaire accessible au jury est souhaitée en plus
de la démonstration en direct pendant la soutenance, la solution la plus
simple consiste à exposer le port local via un tunnel, par exemple avec
[ngrok](https://ngrok.com/) :

```bash
python app.py                 # dans un premier terminal
ngrok http 5000                # dans un second terminal, après installation de ngrok
```

`ngrok` affiche alors une URL publique temporaire (https://xxxxx.ngrok-free.app)
qui redirige vers l'application tournant en local. Cette URL n'est valable
que le temps où les deux commandes tournent sur la machine ; elle est donc à
générer juste avant la démonstration, pas à l'avance. Cette solution n'a pas
vocation à remplacer l'hébergement sécurisé prévu pour un déploiement réel
(Artémis IA, partie VIII.1) : elle sert uniquement de vitrine temporaire pour
l'évaluation.

## Notifications par mail

Par défaut, aucun serveur SMTP n'est configuré : les notifications sont
journalisées dans `notifications.log` et affichées dans la console
(mode « dry-run »), ce qui permet de tester l'application sans compte mail
réel. Pour activer un envoi effectif, définir avant le lancement :

```bash
export SF_SMTP_HOST=smtp.exemple.fr
export SF_SMTP_PORT=587
export SF_SMTP_USER=compte@exemple.fr
export SF_SMTP_PASSWORD=motdepasse
```

L'envoi utilise alors TLS, conformément à l'exigence de chiffrement en
transit (article 32 du RGPD, partie VIII.6 du mémoire).

## Tests

Le notebook `notebook/sentinelle_fraternelle_tests.ipynb` exécute 30
vérifications automatisées en réutilisant directement le code de production
(`model_utils.py`), pas une réimplémentation séparée : cohérence du
nettoyage des données, calcul du D-score, classification de bout en bout
sur des profils synthétiques, effet du seuil de décision ajusté, robustesse
par entité, intégrité du dictionnaire de mots. Toutes les cellules
s'exécutent sans erreur et affichent leurs résultats.

Pour le relancer :

```bash
cd notebook
jupyter notebook sentinelle_fraternelle_tests.ipynb
```

## Sécurité et confidentialité (rappel, voir partie VI.3 et VIII.6 du mémoire)

- Aucune donnée individuelle (score, temps de réaction, réponse) n'est
  jamais écrite sur disque : le calcul a lieu en mémoire, le temps d'une
  requête, puis est purgé après l'envoi de la notification.
- La seule donnée persistée par l'application est un compteur agrégé de
  passations par entité et par mois (`db/compteurs.db`), hors du champ des
  données de santé au sens de l'article 9 du RGPD.
- Le mot de passe administrateur est stocké sous forme hashée
  (`werkzeug.security`), jamais en clair.
- `app.secret_key` est fixée à une valeur de développement dans `app.py` :
  la remplacer par une valeur aléatoire (variable d'environnement
  `SF_SECRET_KEY`) avant tout déploiement au-delà d'un usage local de test.

## Dépannage

**Message affiché : « AttributeError: Can't get attribute '_RemainderColsList' »
(ou toute autre `AttributeError`/`ModuleNotFoundError` mentionnant
`sklearn`) lors de l'envoi du test.**

Ce n'est pas un problème de serveur mail (le message n'a en fait rien à voir
avec les notifications, qui interviennent plus tard dans le traitement) :
c'est une incompatibilité de version de scikit-learn. Le fichier
`sentinelle_fraternelle_model.joblib` fourni a été sérialisé avec une version
de scikit-learn donnée ; si la version installée sur votre machine (via
`pip install -r requirements.txt`) diffère, Python peut échouer à recharger
l'objet.

**Depuis cette mise à jour, l'application corrige ce cas automatiquement** :
si `model_utils.py` ne parvient pas à charger le fichier `.joblib` fourni, il
réentraîne un modèle équivalent directement dans votre environnement local
(quelques secondes, au premier appel de `/api/soumettre`), l'utilise, et le
sauvegarde pour les lancements suivants. Un message l'indique dans le
terminal (`[model_utils] Impossible de charger le modèle fourni...`). Aucune
action n'est requise ; si vous préférez repartir d'un modèle fraîchement
entraîné dans tous les cas, vous pouvez aussi relancer manuellement
`python model/train_model.py` avant `python app.py`.

**La police Poppins ne s'affiche pas (le texte reste en police système).**

`templates/base.html` charge Poppins depuis Google Fonts (CDN), ce qui exige
un accès Internet au moment du chargement de la page — c'est une limite du
prototype tel que livré (voir aussi partie VIII.1 du mémoire sur les
contraintes d'installation locale). Si la police ne s'affiche pas :
- vérifiez la connexion Internet du poste et faites un rechargement forcé du
  navigateur (Cmd+Maj+R sur macOS, Ctrl+Maj+R sur Windows/Linux) pour éviter
  un fichier CSS mis en cache ;
- ouvrez les outils de développement du navigateur (F12), onglet Réseau, et
  vérifiez qu'aucune requête vers `fonts.googleapis.com` ou
  `fonts.gstatic.com` n'est bloquée (pare-feu, extension de blocage de
  publicités/traqueurs, proxy d'entreprise) ;
- pour un déploiement sans dépendance à Internet, il faudrait héberger les
  fichiers de police localement dans `static/fonts/` et adapter la règle
  `@font-face` dans `style.css` — non fait dans ce prototype par souci de
  simplicité.

**Message affiché : « SSLCertVerificationError: ... unable to get local issuer
certificate » lors de l'envoi du test.**

Cette erreur ne signifie pas que vos identifiants SMTP sont incorrects : elle
signale que Python, sur votre machine, ne trouve pas de magasin de
certificats racine valide pour établir la connexion chiffrée (fréquent avec
les installations de Python téléchargées depuis python.org sur macOS, dont
le magasin de certificats système n'est pas relié à Python par défaut).
`requirements.txt` inclut désormais le paquet `certifi`, et `notifications.py`
l'utilise automatiquement pour la vérification TLS : après un
`pip install -r requirements.txt` à jour, cette erreur ne devrait plus
apparaître. Si elle persiste malgré tout, la solution alternative côté
système (macOS) consiste à exécuter le script fourni avec l'installateur
Python, généralement situé dans `/Applications/Python 3.x/Install Certificates.command`.

## Limites connues de ce prototype

- Le jeu de données est entièrement simulé (voir partie VII.1 du mémoire) :
  les performances du modèle ne préjugent pas de sa performance sur données
  réelles.
- Le serveur de développement Flask (`app.run(debug=True)`) ne doit pas être
  utilisé tel quel en production ; un serveur WSGI dédié (Gunicorn, Waitress)
  est recommandé pour le déploiement visé en partie VIII.1.
- La base de compteurs utilise SQLite en fichier local : certains systèmes
  de fichiers réseau ou sandboxés refusent l'écriture directe de fichiers
  SQLite (erreur « disk I/O error ») ; ce n'est pas le cas d'une installation
  locale standard (Windows, macOS, Linux).
