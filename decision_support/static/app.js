'use strict';
const $ = id => document.getElementById(id);
const form = $('profile-form');
let meta, revision = 0, controller = null;
// Deux façons d'utiliser la page (depuis le 01/12/2026), choisies en haut :
// - « salarie » : un salarié qu'on connaît. Sa situation actuelle est celle du fichier (aucune prédiction :
//   son salaire est connu). On construit sa situation cible en modifiant des cases de son profil (le modèle
//   prédit alors le salaire de ce nouveau profil) et son FR / IV mensuel (les montants se recalculent) ;
// - « nouveau » : un nouveau collaborateur. On remplit un profil, le modèle prédit son salaire.
let mode = 'salarie';
// Ce que la page garde du salarié cherché :
// - salarie : ce que le serveur sait de lui (profil, salaire en MAD, situation actuelle, détection) ;
// - vrai : son vrai profil, case par case, pour repérer les cases modifiées ;
// - predit : le salaire prédit pour son profil modifié (vide tant qu'aucune case n'est modifiée).
let salarie = null, vrai = null, predit = null;
const fmt = value => value == null ? 'Indisponible' : new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 2}).format(value);
// Un salaire s'écrit en MAD entiers, sans virgule : « 128 730 ».
const mad = value => value == null ? 'Indisponible' : new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 0}).format(value);
// Un écart s'écrit avec son signe : « +20 700 » ou « −62 770 ».
// Un montant avec son unité, dans les tableaux : « 128 730 MAD ».
const madU = value => mad(value) + ' MAD';
const signeMad = value => (value > 0 ? '+' : value < 0 ? '−' : '') + mad(Math.abs(value));
const signe = value => (value > 0 ? '+' : value < 0 ? '−' : '') + fmt(Math.abs(value));
const node = (tag, text, cls) => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e; };
// Les cases du profil : tout ce qui porte un nom dans le formulaire.
const champs = () => [...form.elements].filter(e => e.name);
function resetResult() {
  revision++;
  if (controller) controller.abort();
  $('result').hidden = true;
  $('empty').hidden = false;
  $('form-error').hidden = true;
  $('result-area').setAttribute('aria-busy', 'false');
}
// Les champs du profil, décrits par le serveur (ce que lit le modèle du salaire prédit) : une liste de
// choix pour une catégorie, un nombre borné pour le reste. Ils sont tous obligatoires : sans l'un
// d'eux, le modèle ne peut pas prédire, et la page n'aurait rien à montrer.
// Ils s'ajoutent à la suite du métier, du niveau et de l'ancienneté, sur la même ligne.
function renderModelFields(fields) {
  const box = $('profile-fields');
  for (const f of fields) {
    const id = 'model-' + f.name, label = node('label', '', 'field');
    label.htmlFor = id;
    label.append(node('span', f.label, 'field-name'));
    let input;
    if (f.kind === 'choice') {
      input = document.createElement('select');
      input.append(new Option('Choisir', ''), ...f.options.map(o => new Option(o, o)));
    } else {
      input = document.createElement('input');
      Object.assign(input, {type: 'number', min: f.min, max: f.max, step: f.step, placeholder: `De ${fmt(f.min)} à ${fmt(f.max)}`});
    }
    Object.assign(input, {id, name: f.name, required: true});
    // « was » : la place de la vraie valeur du salarié, écrite sous la case quand on la modifie.
    label.append(input, node('span', '', 'was'));
    box.append(label);
  }
}
function updateNiveaux() {
  $('niveau').replaceChildren(new Option('Choisir un niveau', ''));
  for (const niveau of meta.jobs[$('job').value] || []) $('niveau').append(new Option(niveau, niveau));
  $('niveau').disabled = !$('job').value;
}
// Dit si une case a encore la vraie valeur du salarié. Un nombre se compare en nombre : « 5 » et
// « 5.0 » sont la même ancienneté.
function pareil(champ, valeur) {
  if (valeur == null || valeur === '') return champ.value === '';
  return champ.type === 'number' ? champ.value !== '' && Number(champ.value) === Number(valeur) : champ.value === String(valeur);
}
// Passe en jaune les cases modifiées par rapport au vrai profil, écrit la vraie valeur dessous, et
// rend leur nombre. Sans salarié cherché, rien n'est « modifié » : il n'y a pas de vrai profil.
function marquer() {
  let nombre = 0;
  for (const champ of champs()) {
    const label = champ.closest('.field'), change = !!vrai && !pareil(champ, vrai[champ.name]);
    label.classList.toggle('changed', change);
    const valeur = vrai && vrai[champ.name];
    label.querySelector('.was').textContent = !change ? '' : `Actuel : ${ecrit(champ, valeur)}`;
    nombre += change;
  }
  $('restore').hidden = $('profile-foot').hidden = !nombre;
  $('changed-note').textContent = !nombre ? ''
    : `${nombre} ${nombre > 1 ? 'cases modifiées' : 'case modifiée'}`;
  $('profile-hint').textContent = vrai ? 'Modifier une case : la situation cible apparaît à droite, avec le salaire prédit pour ce profil.'
    : 'Le salaire prédit se refait dès qu’une case est validée.';
  return nombre;
}
// Écrit la valeur d'une case comme on la lit : un nombre avec sa virgule, « non renseigné » s'il n'y a rien.
function ecrit(champ, valeur) {
  return valeur == null || valeur === '' ? 'non renseigné' : champ.type === 'number' ? fmt(Number(valeur)) : valeur;
}
// Remet dans le formulaire le profil reçu du serveur. Le métier d'abord : c'est lui qui donne la
// liste des niveaux.
function remplir(profil) {
  $('job').value = profil.job_family;
  updateNiveaux();
  for (const champ of champs()) {
    if (champ.name !== 'job_family') champ.value = profil[champ.name] == null ? '' : profil[champ.name];
  }
}
// Dès qu'on touche une case : les cases modifiées sont remarquées, et le résultat affiché, qui est
// encore celui d'avant, pâlit. Le calcul repart quand la case est validée (événement change).
// Pourquoi pas à chaque touche : « 12 » passerait par « 1 », une ancienneté qu'on n'a pas voulue.
form.addEventListener('input', () => {
  marquer();
  $('form-error').hidden = true;
  $('result').classList.add('stale');
});
form.addEventListener('change', event => {
  if (event.target === $('job')) { updateNiveaux(); marquer(); }
  calculer();
});
const at = (el, name, value) => { el.style.setProperty(name, value + '%'); return el; };
// La figure : une seule ligne. La grille du poste (du Min au Max) et, dessus, le salaire prédit avec la
// fourchette où tombent 9 salariés sur 10 qui ont ce profil. Pour un salarié : un trait pour son salaire
// actuel. Sans salaire prédit (profil non modifié), il n'y a que la grille et ce trait.
// Pourquoi style.setProperty : la CSP interdit les attributs style, pas le CSSOM.
function renderRuler(band, r, reel) {
  const ruler = $('ruler'); ruler.replaceChildren();
  $('ruler-card').hidden = !band;
  if (!band) return;
  const values = [band.Min, band.Max, r.low, r.high, reel].filter(v => v != null);
  let lo = Math.min(...values), hi = Math.max(...values);
  // Un peu de marge de chaque côté, pour que la grille ne colle pas aux bords.
  const pad = (hi - lo) * .04 || 1;
  lo -= pad; hi += pad;
  const pos = v => (v - lo) / (hi - lo) * 100;
  const value = (v, cls, text) => at(node('span', text || mad(v), 'val ' + cls), '--x', pos(v));
  const track = node('div', '', 'track' + (reel != null ? ' with-real' : ''));
  track.append(at(at(node('span', '', 'bar band'), '--a', pos(band.Min)), '--b', pos(band.Max)),
    value(band.Min, 'below from', `Min ${mad(band.Min)}`), value(band.Max, 'below upto', `Max ${mad(band.Max)}`));
  const avecPredit = r.predicted != null;
  if (avecPredit) {
    // Les deux bouts de la fourchette s'écrivent vers l'extérieur, pour laisser la place au salaire
    // prédit, écrit au-dessus du point. Près d'un bord, ils reviennent vers l'intérieur.
    track.append(at(at(node('span', '', 'bar range'), '--a', pos(r.low)), '--b', pos(r.high)),
      at(node('span', '', 'pip target'), '--x', pos(r.predicted)),
      value(r.low, 'ends ' + (pos(r.low) < 12 ? 'from' : 'upto')), value(r.high, 'ends ' + (pos(r.high) > 88 ? 'upto' : 'from')),
      value(r.predicted, 'top'));
  }
  if (reel != null) {
    // Le salaire actuel s'écrit sous son trait, centré ; près d'un bord, il part vers l'intérieur.
    const x = pos(reel);
    track.append(at(node('span', '', 'tick'), '--x', x), value(reel, 'real ' + (x < 12 ? 'from' : x > 88 ? 'upto' : 'mid'), `Salaire actuel ${mad(reel)}`));
  }
  $('key-target').hidden = $('key-range').hidden = !avecPredit;
  $('key-real').hidden = reel == null;
  ruler.append(track);
}
// Le profil en une ligne : métier, niveau, ancienneté.
const ligneProfil = p => [`${p.job_family} · Niveau ${p.niveau}`,
  p.seniority == null || p.seniority === '' ? null : `${fmt(Number(p.seniority))} ${p.seniority < 2 ? 'an' : 'ans'} d’ancienneté`].filter(Boolean).join(' · ');
// La phrase sous un salaire prédit : sa fourchette habituelle et, s'il manque une information, laquelle.
// Sans salaire prédit, la phrase dit pourquoi.
const notePredit = r => r.predicted != null ? `Fourchette habituelle pour ce profil : entre ${madU(r.low)} et ${madU(r.high)}.`
    // Le niveau d'études non déterminé est signalé : le modèle ne met rien à sa place.
    + (r.education_unknown ? ' Niveau d’études non déterminé : le salaire est prédit sans cette information.' : '')
  : !r.available ? 'Le modèle n’a pas pu apprendre sur les fichiers chargés.'
  : r.missing.length ? `À renseigner : ${r.missing.join(', ')}.`
  : 'Pas de grille ou de marché exploitable pour ce métier et ce niveau.';
// Le salaire prédit est-il plus bas que le salaire actuel du salarié ? Jamais pour un nouveau collaborateur,
// qui n'a pas de salaire actuel.
const predictionPlusBasse = r => !!salarie && r && r.predicted != null && r.predicted < salarie.salary;
// Le salaire retenu pour la situation cible (demande du 01/12/2026) : on ne baisse pas un salaire. Si le salaire
// prédit est plus bas que l'actuel, on garde l'actuel ; sinon, c'est le salaire prédit.
const salaireRetenu = r => predictionPlusBasse(r) ? salarie.salary : r.predicted;
// Sous le grand chiffre de la situation cible, quand le salaire prédit est plus bas que l'actuel : la
// prédiction écrite en petit, barrée en rouge, et la raison pour laquelle elle n'est pas retenue.
function renderFlag(r) {
  const bas = predictionPlusBasse(r);
  $('flag').hidden = !bas;
  $('predit-titre').textContent = bas ? 'Salaire retenu' : 'Salaire prédit';
  if (bas) $('flag').replaceChildren(node('s', madU(r.predicted), 'barre'), ' prédit, plus bas que le salaire actuel : le salaire actuel est gardé.');
}

// ---------- Les montants de la situation actuelle et de la situation cible ----------
// Les lignes du tableau, dans l'ordre de lecture. Le FR et l'IV se paient chaque mois, en MAD ; l'annuel est
// le mensuel × 12. Le salaire annuel de référence est le brut + le FR annuel + l'IV annuel.
const LIGNES = [['brut', 'Salaire brut annuel'], ['fr_mensuel', 'FR mensuel'], ['iv_mensuel', 'IV mensuel'],
  ['fr_annuel', 'FR annuel'], ['iv_annuel', 'IV annuel'], ['reference', 'Salaire annuel de référence'],
  ['net_mensuel', 'Salaire net mensuel'], ['net_global', 'Salaire net mensuel global']];
// La situation cible : les cellules de montant (pour les remplir) et les deux cases FR / IV mensuels.
let cellules = {}, cibleSim = null, revisionCible = 0;
function renderActuelle() {
  const a = salarie.actuelle, table = $('actuelle-lignes');
  $('actuelle-profile').textContent = ligneProfil(salarie.profile);
  $('actuelle-salaire').textContent = mad(salarie.salary);
  $('actuelle-note').textContent = salarie.compa == null ? 'Pas de grille pour ce métier et ce niveau.'
    : `Position dans la grille : ${fmt(salarie.compa)} (milieu de la grille : ${madU(salarie.mid)}).`;
  table.replaceChildren(...LIGNES.map(([cle, nom]) => {
    const manque = (cle === 'fr_mensuel' && !salarie.fr_renseigne) || (cle === 'iv_mensuel' && !salarie.iv_renseigne);
    const tr = document.createElement('tr');
    tr.append(node('th', nom), node('td', manque ? 'Non renseigné' : madU(a[cle])));
    return tr;
  }));
}
// Construit le tableau de la situation cible : une ligne par montant, avec une case à modifier pour le FR et
// pour l'IV mensuels. Ces deux cases ne font pas partie du profil : on les change dans la situation cible, et
// les autres montants se recalculent. Pour un salarié, elles partent des valeurs du fichier ; pour un nouveau
// collaborateur, elles partent vides.
// Une case pour le FR ou l'IV mensuel : vide au départ pour un nouveau collaborateur, la valeur du fichier
// pour un salarié. Elle recalcule les montants quand on la valide.
function caseMensuelle(cle, nom) {
  const entree = document.createElement('input');
  Object.assign(entree, {type: 'number', min: 0, step: 1, id: 'cible-' + cle, placeholder: 'Non renseigné',
    value: salarie && salarie[cle === 'fr_mensuel' ? 'fr_renseigne' : 'iv_renseigne'] ? salarie.actuelle[cle] : ''});
  entree.setAttribute('aria-label', nom + ', en MAD');
  entree.addEventListener('change', majCible);
  return entree;
}
// Les six cartes du nouveau collaborateur, dans l'ordre de lecture. Le FR et l'IV annuels s'écrivent sous
// leur carte mensuelle (« soit 24 000 MAD par an »), plutôt que dans deux cartes de plus.
const TUILES = [
  {cle: 'brut', nom: 'Salaire brut annuel', note: 'Le salaire prédit pour ce profil'},
  {cle: 'fr_mensuel', nom: 'FR mensuel', annuel: 'fr_annuel'},
  {cle: 'iv_mensuel', nom: 'IV mensuel', annuel: 'iv_annuel'},
  {cle: 'reference', nom: 'Salaire annuel de référence', note: 'Brut + FR et IV annuels'},
  {cle: 'net_mensuel', nom: 'Salaire net mensuel', note: 'Calcul provisoire'},
  {cle: 'net_global', nom: 'Salaire net mensuel global', note: 'Net + FR et IV mensuels'}];
function construireTuiles() {
  cellules = {};
  // Une seule présentation à la fois : le tableau du mode salarié est vidé (ses cases FR / IV ont les mêmes noms).
  $('cible-lignes').replaceChildren();
  $('tuiles').replaceChildren(...TUILES.map(t => {
    const carte = node('div', '', 'tuile' + (t.annuel ? ' a-saisir' : '')), valeur = node('div', '', 'tuile-valeur');
    const note = node('p', t.note || '', 'tuile-note'), montant = node('span', '', 'montant');
    let entree = null;
    if (t.annuel) {
      entree = caseMensuelle(t.cle, t.nom);
      valeur.append(entree, node('span', 'MAD / mois', 'tuile-unite'));
      // L'équivalent annuel, sous la case : recalculé avec les autres montants.
      const annuel = node('span', '');
      note.append(annuel);
      cellules[t.annuel] = {tr: annuel, montant: annuel, delta: node('small', ''), entree: null, format: v => `Soit ${madU(v)} par an`};
    } else {
      valeur.append(montant);
    }
    carte.append(node('p', t.nom, 'tuile-nom'), valeur, note);
    cellules[t.cle] = {tr: carte, montant, delta: node('small', ''), entree};
    return carte;
  }));
}
function construireCible() {
  // Nouveau collaborateur : des cartes. Salarié : le tableau, aligné ligne à ligne sur la situation actuelle.
  if (mode === 'nouveau') return construireTuiles();
  cellules = {};
  $('tuiles').replaceChildren();
  $('cible-lignes').replaceChildren(...LIGNES.map(([cle, nom]) => {
    const tr = document.createElement('tr'), td = document.createElement('td');
    const entree = cle === 'fr_mensuel' || cle === 'iv_mensuel' ? caseMensuelle(cle, nom + ' de la situation cible') : null;
    const delta = node('small', '', 'delta'), montant = node('span', '', 'montant');
    // L'écart (ou « Actuel : ... » pour une case) s'écrit devant le montant, sur la même ligne.
    td.append(delta, entree || montant);
    cellules[cle] = {tr, montant, delta, entree};
    tr.append(node('th', nom), td);
    return tr;
  }));
}
// Ce qu'un FR ou un IV mensuel modifié changerait. Pour l'instant (demande du 01/12/2026), on ne le calcule
// pas et on ne le signale pas : aucune couleur. Le calcul viendra après. La liste sert seulement à écrire
// « Actuel : ... » devant une case FR ou IV modifiée.
const TOUCHES = {fr_mensuel: ['fr_mensuel', 'fr_annuel', 'reference', 'net_global'],
                 iv_mensuel: ['iv_mensuel', 'iv_annuel', 'reference', 'net_global']};
// Recalcule les montants de la situation cible à partir du salaire brut de la cible (le salaire prédit si le
// profil est modifié, sinon le salaire actuel). Le serveur fait un calcul banal pour l'instant (voir
// calcul_simple dans engine.py). Le FR et l'IV tapés n'entrent PAS dans le calcul : les montants gardent le FR
// et l'IV du fichier (rien pour un nouveau collaborateur), sans couleur.
// Pour un salarié, une ligne que le salaire brut fait changer passe en jaune, avec l'écart écrit devant.
async function majCible() {
  const predite = predit && predit.predicted != null ? predit.predicted : null;
  if (!salarie && predite == null) return;
  // Le salaire brut de la cible : le salaire retenu (jamais plus bas que l'actuel pour un salarié).
  const numero = ++revisionCible, brut = predite != null ? salaireRetenu(predit) : salarie.salary;
  // Le FR et l'IV de départ : ceux du fichier pour un salarié, rien pour un nouveau collaborateur.
  const depart = cle => salarie && salarie[cle === 'fr_mensuel' ? 'fr_renseigne' : 'iv_renseigne'] ? salarie.actuelle[cle] : null;
  // Les montants que le FR ou l'IV tapé toucherait : ceux de la case dont la valeur a changé.
  const touches = new Set(Object.keys(TOUCHES).filter(cle => {
    const tape = cellules[cle].entree.value;
    return tape === '' ? depart(cle) != null : Number(tape) !== depart(cle);
  }).flatMap(cle => TOUCHES[cle]));
  $('cible-note').hidden = true;
  try {
    cibleSim = await demander('/api/simuler', {brut, fr_mensuel: depart('fr_mensuel'), iv_mensuel: depart('iv_mensuel')});
  } catch (error) {
    if (numero === revisionCible) { $('cible-note').textContent = error.message; $('cible-note').hidden = false; }
    return;
  }
  if (numero !== revisionCible) return;
  const actuelle = salarie ? salarie.actuelle : null;
  for (const [cle] of LIGNES) {
    const c = cellules[cle], ecart = actuelle ? cibleSim[cle] - actuelle[cle] : 0;
    // change : le salaire brut fait bouger ce montant (calculé) ; touche : le FR ou l'IV tapé le ferait bouger
    // (pas calculé, seulement signalé en jaune).
    const change = !!actuelle && !c.entree && cibleSim[cle] !== actuelle[cle], touche = touches.has(cle);
    // Les cases FR et IV gardent ce qui est tapé (une case vide reste vide) ; les autres lignes s'écrivent.
    // Nouveau collaborateur : l'annuel n'est pas écrit sous la carte, puisque le FR et l'IV ne sont pas calculés.
    if (!c.entree) c.montant.textContent = c.format ? (salarie ? c.format(cibleSim[cle]) : '') : madU(cibleSim[cle]);
    // Jaune : seulement les montants que le salaire brut fait changer. Le FR et l'IV tapés ne colorent rien.
    c.tr.classList.toggle('changed', change);
    // L'écart (dû au salaire brut) se lit en pourcentage de la valeur actuelle ; si elle vaut 0, en MAD. Devant
    // une case FR ou IV modifiée : la valeur actuelle.
    c.delta.textContent = c.entree ? (touche && actuelle ? `Actuel : ${depart(cle) == null ? 'non renseigné' : madU(depart(cle))}` : '')
      : !change ? '' : actuelle[cle] ? `${signe(ecart / actuelle[cle] * 100)} %` : `${signeMad(ecart)} MAD`;
  }
}

// ---------- Le résultat ----------
// Pour un nouveau collaborateur : à gauche le salaire prédit et ses montants (brut, FR et IV à saisir,
// référence, net), présentés comme une situation cible ; à droite la figure. Les deux modes se lisent ainsi
// de la même façon.
function renderNouveau(data) {
  const {profile, band, regression: r} = data;
  $('empty').hidden = true;
  $('result').hidden = false;
  $('result').classList.remove('stale');
  $('sim').classList.remove('deux', 'seule');
  $('sim').classList.add('nouveau');
  $('actuelle').hidden = $('cible-note').hidden = $('cible-lignes').hidden = true;
  $('verdict').hidden = $('bloc-predit').hidden = $('cible-title').hidden = false;
  $('cible-title').textContent = 'Nouveau collaborateur';
  // Les montants n'ont de sens qu'avec un salaire prédit.
  $('tuiles').hidden = r.predicted == null;
  $('verdict').className = 'verdict' + (r.predicted == null ? ' insufficient' : '');
  $('result-profile').textContent = ligneProfil(profile);
  $('predicted').textContent = r.predicted == null ? '—' : mad(r.predicted);
  $('predicted-note').textContent = notePredit(r);
  $('flag').hidden = true;
  $('predit-titre').textContent = 'Salaire prédit';
  renderRuler(band, r, null);
  majCible();
}
// Pour un salarié : à gauche la situation actuelle (le fichier). Tant que rien n'est modifié, c'est tout :
// pas de situation cible, pas de figure. Une case du profil modifiée fait apparaître la situation cible à
// droite : le salaire prédit pour ce profil (il devient le brut de la cible), son étiquette s'il est plus bas
// que le salaire actuel, les montants avec le FR et l'IV modifiables, et la figure dessous.
// data : la réponse du modèle (profil modifié), sinon null. message : ce qu'il faut dire à la place du salaire
// prédit quand le profil modifié n'est pas complet. modifiees : le nombre de cases modifiées.
function renderSalarie(data, message, modifiees) {
  const r = data && data.regression;
  $('empty').hidden = true;
  $('result').hidden = false;
  $('result').classList.remove('stale');
  $('sim').classList.add('deux');
  $('sim').classList.remove('nouveau');
  $('tuiles').hidden = true;
  $('actuelle').hidden = false;
  renderActuelle();
  $('verdict').hidden = !modifiees;
  $('sim').classList.toggle('seule', !modifiees);
  $('cible-title').hidden = $('cible-lignes').hidden = false;
  $('cible-title').textContent = 'Situation cible';
  $('bloc-predit').hidden = !(r || message);
  $('verdict').className = 'verdict' + (r && r.predicted != null ? '' : ' insufficient');
  $('result-profile').textContent = ligneProfil(data ? data.profile : salarie.profile);
  // Le grand chiffre : le salaire retenu (le salaire actuel si la prédiction est plus basse).
  $('predicted').textContent = r && r.predicted != null ? mad(salaireRetenu(r)) : '—';
  $('predicted-note').textContent = r ? notePredit(r) : message || '';
  renderFlag(r || {});
  // La figure n'a de sens qu'avec un salaire prédit à placer dans la grille.
  if (r && r.predicted != null) renderRuler(data.band, r, salarie.salary); else $('ruler-card').hidden = true;
  if (modifiees) majCible();
}
async function demander(adresse, corps, signal) {
  const response = await fetch(adresse, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corps), signal});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Le calcul a échoué.');
  return data;
}
// Demande le salaire prédit pour le profil du formulaire et l'affiche.
// Pour un salarié, la situation actuelle ne prédit rien (le fichier donne son salaire). La situation cible
// non plus tant qu'aucune case du profil n'est modifiée : elle reprend alors les mêmes montants que la
// situation actuelle, sans salaire prédit. Le salaire prédit n'apparaît qu'après une modification.
async function calculer() {
  const modifiees = marquer();
  revision++;
  if (controller) controller.abort();
  const requestRevision = revision;
  $('form-error').hidden = true;
  if (mode === 'salarie') {
    if (!salarie) return;
    predit = null;
    if (!modifiees) return renderSalarie(null, null, 0);
    if (!form.checkValidity()) return renderSalarie(null, 'Remplir les cases vides du profil pour obtenir un salaire prédit.', modifiees);
  } else if (!form.checkValidity()) {
    return resetResult();
  }
  controller = new AbortController();
  $('result-area').setAttribute('aria-busy', 'true');
  try {
    const data = await demander('/api/analyze', Object.fromEntries(new FormData(form).entries()), controller.signal);
    if (requestRevision !== revision) return;
    if (mode === 'nouveau') { predit = data.regression; renderNouveau(data); }
    else { predit = data.regression; renderSalarie(data, null, modifiees); }
  } catch (error) {
    if (error.name !== 'AbortError' && requestRevision === revision) {
      $('form-error').textContent = error.message; $('form-error').hidden = false;
    }
  } finally {
    if (requestRevision === revision) $('result-area').setAttribute('aria-busy', 'false');
  }
}
// Pas de bouton pour lancer le calcul : il part tout seul quand une case est validée (voir plus haut).
// La touche Entrée dans une case ne doit donc pas envoyer le formulaire.
form.addEventListener('submit', event => event.preventDefault());
// Le bloc « Ce salarié aujourd'hui » : ce que le fichier et la détection disent de lui. Il ne bouge pas
// pendant la simulation.
const BADGES = {Critical: 'critical', Major: 'major', Minor: 'minor', Info: 'info', 'Outlier positif': 'outlier'};
function renderToday(s) {
  const d = s.detection;
  $('today').hidden = false;
  // Qui il est : son nom (ou son matricule si le fichier ne donne pas de nom), puis matricule, métier, niveau
  // et entité. Son salaire et sa position dans la grille sont dans la situation actuelle.
  $('today-nom').textContent = s.nom || s.matricule;
  $('today-id').textContent = [s.nom && s.matricule, s.profile.job_family, `Niveau ${s.profile.niveau}`, s.entite].filter(Boolean).join(' · ');
  $('today-severity').className = 'badge ' + (d ? BADGES[d.severity] || 'info' : 'none');
  $('today-severity').textContent = d ? d.label : s.detection_loading ? 'En cours de chargement' : 'Indisponible';
  $('today-score').textContent = d ? (d.score == null ? '' : `score ${fmt(d.score)} / 100`)
    : s.detection_loading ? 'chargement, relancer la recherche dans un instant'
    : 'pas de résultat : relancer la détection';
  $('today-reco').textContent = d && d.reco ? d.reco : d ? 'Aucune' : '—';
  $('today-cost').textContent = d && d.cost != null ? `(coût : ${madU(d.cost)} par an)` : '';
  // Le titre de la dernière case dépend du résultat. Un salarié « Info » ou payé au-dessus du Max ne
  // remonte pas : la détection ne demande rien pour lui. La case dit alors seulement ce qu'elle a relevé.
  $('today-why').textContent = d && ['Critical', 'Major', 'Minor'].includes(d.severity)
    ? 'Pourquoi la détection le fait remonter' : 'Ce que la détection a relevé';
  // Sans raison écrite par la détection : une phrase qui dit pourquoi il n'y en a pas.
  const raisons = !d ? [] : d.reasons.length ? d.reasons
    : d.severity === 'Outlier positif' ? ['Payé au-dessus du Max de sa grille : ce n’est pas une anomalie.']
    : ['Rien à signaler.'];
  // Les collègues comparables (combien, et la médiane de leurs salaires) : dans l'info-bulle des raisons, au
  // survol, pour que le bandeau tienne sur deux lignes.
  const collegues = d && d.peers != null && d.peer_median != null
    ? `${fmt(d.peers)} collègues comparables, médiane de leurs salaires : ${madU(d.peer_median)}` : '';
  $('today-reasons').textContent = raisons.join(' · ');
  $('today-reasons').title = [raisons.join('\n'), collegues].filter(Boolean).join('\n\n');
}

// ---------- Le choix du salarié ----------
// Retrouve le salarié, remplit le formulaire avec son vrai profil et montre sa situation actuelle.
async function charger(matricule) {
  fermer();
  $('lookup-error').hidden = true;
  $('recherche').disabled = true;
  try {
    const s = await demander('/api/salarie', {matricule});
    // Un métier absent de la grille n'est pas dans la liste : on ne peut pas remplir le formulaire.
    if (!(s.profile.job_family in meta.jobs)) throw new Error(`Pas de grille pour le métier de ce salarié (${s.profile.job_family}).`);
    salarie = s; predit = null;
    $('profile-panel').hidden = false;
    remplir(s.profile);
    // Le vrai profil est relu dans le formulaire : il est ainsi écrit comme les cases l'écrivent.
    vrai = Object.fromEntries(champs().map(c => [c.name, c.value]));
    $('recherche').value = [s.matricule, s.nom].filter(Boolean).join(' — ');
    renderToday(s);
    construireCible();
    marquer();
    resetResult();
    await calculer();
  } catch (error) {
    $('lookup-error').textContent = error.message; $('lookup-error').hidden = false;
  } finally {
    $('recherche').disabled = false;
  }
}
// Les propositions pendant la frappe : à chaque lettre tapée, le serveur renvoie les salariés dont le
// matricule, le nom ou le prénom contient ce texte (50 au plus, la liste défile), et la page les affiche sous la case, chacun
// avec son nom et son métier pour reconnaître la bonne personne. Un clic, ou les flèches puis Entrée, ouvre
// sa fiche : pas de bouton « Chercher ».
// Pourquoi demander au serveur à chaque lettre plutôt que charger tous les salariés à l'ouverture : avec des
// milliers de salariés, la liste serait lente et sans fin.
let propositions = [], actif = -1, derniereFrappe = 0;
function fermer() {
  propositions = []; actif = -1;
  $('suggestions').replaceChildren(); $('suggestions').hidden = true;
  $('recherche').setAttribute('aria-expanded', 'false'); $('recherche').removeAttribute('aria-activedescendant');
}
function activer(i) {
  actif = (i + propositions.length) % propositions.length;
  [...$('suggestions').children].forEach((li, n) => li.classList.toggle('actif', n === actif));
  // Avec les flèches, la liste défile pour garder la proposition choisie visible.
  $('suggestions').children[actif].scrollIntoView({block: 'nearest'});
  $('recherche').setAttribute('aria-activedescendant', 'proposition-' + actif);
}
function proposer(items) {
  propositions = items; actif = -1;
  $('suggestions').replaceChildren(...items.map((p, i) => {
    const li = document.createElement('li');
    li.id = 'proposition-' + i; li.setAttribute('role', 'option');
    li.append(node('strong', p.matricule), node('span', p.nom || 'Nom non renseigné', p.nom ? 'prop-nom' : 'prop-nom vide'), node('span', p.detail, 'prop-detail'));
    // mousedown et non click : la case perdrait le focus (et fermerait la liste) avant le clic.
    li.addEventListener('mousedown', event => { event.preventDefault(); charger(p.matricule); });
    return li;
  }));
  $('suggestions').hidden = !items.length;
  $('recherche').setAttribute('aria-expanded', String(!!items.length));
}
$('recherche').addEventListener('input', async () => {
  const texte = $('recherche').value.trim();
  if (!texte) return fermer();
  // Pourquoi numéroter les frappes : si la réponse à « Mat0 » arrive après celle à « Mat00 », on l'ignore.
  const frappe = ++derniereFrappe;
  try {
    const reponse = await demander('/api/matricules', {texte});
    if (frappe === derniereFrappe) proposer(reponse.matricules);
  } catch (error) {
    // Pas de proposition si le serveur ne répond pas : Entrée dira ce qui ne va pas.
  }
});
$('recherche').addEventListener('keydown', event => {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (!propositions.length) return;
    event.preventDefault();
    activer(actif < 0 ? (event.key === 'ArrowDown' ? 0 : -1) : actif + (event.key === 'ArrowDown' ? 1 : -1));
  } else if (event.key === 'Enter') {
    event.preventDefault();
    // La proposition choisie aux flèches, sinon la première, sinon ce qui est tapé (un matricule entier).
    const choix = propositions[actif] || propositions[0];
    if (choix) charger(choix.matricule);
    else if ($('recherche').value.trim()) charger($('recherche').value.trim());
  } else if (event.key === 'Escape') {
    fermer();
  }
});
$('recherche').addEventListener('blur', fermer);
// « Revenir à la situation actuelle » : toutes les cases reprennent les valeurs du salarié.
$('restore').addEventListener('click', () => {
  remplir(vrai);
  if (salarie) construireCible();
  calculer();
});
// Les deux modes. Changer de mode repart de zéro : on ne mélange pas un salarié et un nouveau collaborateur.
function choisirMode(nouveauMode) {
  mode = nouveauMode;
  $('mode-salarie').setAttribute('aria-pressed', String(mode === 'salarie'));
  $('mode-nouveau').setAttribute('aria-pressed', String(mode === 'nouveau'));
  salarie = vrai = predit = null;
  fermer();
  $('recherche').value = ''; $('lookup-error').hidden = true;
  form.reset();
  if (meta) updateNiveaux();
  // Le tableau des montants repart de zéro (FR et IV vides pour un nouveau collaborateur).
  construireCible();
  $('lookup-box').hidden = mode !== 'salarie';
  $('new-note').hidden = mode !== 'nouveau';
  // Un salarié : le profil n'apparaît qu'une fois le salarié trouvé. Un nouveau collaborateur : tout de suite.
  $('profile-panel').hidden = mode === 'salarie';
  $('today').hidden = true;
  $('empty-title').textContent = mode === 'salarie' ? 'La situation d’un salarié' : 'Le salaire prédit pour un nouveau collaborateur';
  $('empty-text').textContent = mode === 'salarie'
    ? 'Chercher un salarié par son matricule, son nom ou son prénom : sa situation actuelle s’affiche, puis on construit sa situation cible.'
    : 'Remplir le profil du nouveau collaborateur : le modèle donne le salaire prédit et sa fourchette, placés dans la grille du poste.';
  marquer(); resetResult();
  (mode === 'salarie' ? $('recherche') : $('job')).focus();
}
$('mode-salarie').addEventListener('click', () => mode !== 'salarie' && choisirMode('salarie'));
$('mode-nouveau').addEventListener('click', () => mode !== 'nouveau' && choisirMode('nouveau'));
(async () => {
  try {
    const response = await fetch('/api/metadata');
    if (!response.ok) throw new Error('Impossible de charger les références.');
    meta = await response.json();
    $('job').replaceChildren(new Option('Choisir un métier', ''));
    for (const job of Object.keys(meta.jobs)) $('job').append(new Option(job, job));
    $('job').disabled = false; $('recherche').disabled = false;
    renderModelFields(meta.fields || []);
    for (const label of document.querySelectorAll('.unit-label')) label.textContent = meta.unit;
    $('employees-count').textContent = `${fmt(meta.employees)} salaires`;
    marquer();
  } catch (error) {
    $('form-error').textContent = error.message; $('form-error').hidden = false;
    $('source-note').textContent = 'Références indisponibles. Vérifiez le serveur local.'; $('source-note').hidden = false;
  }
})();
