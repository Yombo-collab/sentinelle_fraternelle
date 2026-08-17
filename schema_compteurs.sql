-- Schema de la base locale de l'application Sentinelle Fraternelle.
--
-- Cette base est strictement distincte du jeu de donnees d'entrainement
-- (voir data/sentinelle_fraternelle_dump.sql). Elle ne contient et ne
-- contiendra jamais aucun score individuel, aucun temps de reaction, ni
-- aucune donnee permettant de rattacher un resultat a une personne,
-- conformement a l'article 3 de la charte ethique (partie VI.3 du memoire)
-- et au flux decrit en partie VIII.5.
--
-- Elle se limite a un compteur agrege de passations reussies par entite et
-- par mois, utilise pour l'indicateur de suivi d'usage presente en VI.1,
-- ce qui la maintient hors du champ des donnees de sante au sens de
-- l'article 9 du RGPD.

CREATE TABLE IF NOT EXISTS compteur_usage (
    entite        TEXT    NOT NULL,
    annee_mois    TEXT    NOT NULL,   -- format 'YYYY-MM'
    nb_passations INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (entite, annee_mois)
);

CREATE INDEX IF NOT EXISTS idx_compteur_entite ON compteur_usage(entite);
