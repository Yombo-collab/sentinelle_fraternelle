// Deroulement du test "Un instant Sentinelle" (partie VIII.5 du memoire).
// Le serveur a deja tire les 20 mots de la session (MOTS, injecte par
// test.html) ; ce script se contente d'afficher les mots, de chronometrer
// les reponses avec l'horloge haute precision du navigateur, puis d'envoyer
// l'ensemble des reponses en une seule requete a /api/soumettre a la fin de
// la passation. Le calcul du score et la classification ont lieu cote
// serveur (voir model_utils.py), jamais dans ce script.

let index = 0;
let debut = 0;
const reponses = [];

function afficherMot() {
  const total = MOTS.length;
  document.getElementById('progress-fill').style.width = (index / total * 100) + '%';
  document.getElementById('test-hint').textContent =
    'Mot ' + (index + 1) + ' sur ' + total + ' — touches A / P du clavier, ou cliquez.';
  document.getElementById('word-display').textContent = MOTS[index].mot;
  debut = performance.now();
}

function repondre(choix) {
  if (index >= MOTS.length) return;
  const rt_ms = performance.now() - debut;
  reponses.push({ index: index, choix: choix, rt_ms: rt_ms });
  index++;
  if (index < MOTS.length) {
    afficherMot();
  } else {
    terminerTest();
  }
}

document.addEventListener('keydown', (e) => {
  const k = e.key.toLowerCase();
  if (k === 'a') repondre('MOI');
  if (k === 'p') repondre('AUTRES');
});

function terminerTest() {
  document.getElementById('word-display').textContent = '…';
  document.getElementById('test-hint').textContent = 'Envoi en cours…';
  fetch('/api/soumettre', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reponses: reponses })
  })
    .then(async (r) => {
      const data = await r.json().catch(() => null);
      if (!r.ok || !data || !data.ok) {
        const detail = data && data.erreur ? data.erreur : ('HTTP ' + r.status);
        throw new Error(detail);
      }
      if (data.valide === false) {
        window.location.href = '/test/non-valide';
        return;
      }
      window.location.href = '/confirmation';
    })
    .catch((err) => {
      console.error('Echec de /api/soumettre :', err);
      document.getElementById('test-hint').textContent =
        "Une erreur est survenue lors de l'envoi (" + err.message + "). Voir la console du navigateur (F12) et le terminal du serveur pour le détail.";
    });
}

afficherMot();
