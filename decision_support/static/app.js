'use strict';
const $ = id => document.getElementById(id);
const form = $('profile-form');
let meta, revision = 0, controller = null;
// Deux façons d'utiliser la page (depuis le 01/12/2026), choisies en haut :
// - « salarie » : un salarié qu'on connaît. Sa situation actuelle est celle du fichier (aucune prédiction :
//   son salaire est connu). On construit sa situation cible en modifiant des cases de son profil (le modèle
//   prédit alors le salaire de ce nouveau profil) et son FR / IV annuel ;
// - « nouveau » : un nouveau collaborateur. On remplit un profil, le modèle prédit son salaire.
let mode = 'salarie';
// Ce que la page garde du salarié cherché :
// - salarie : ce que le serveur sait de lui (profil, salaire en MAD, situation actuelle, détection) ;
// - vrai : son vrai profil, case par case, pour repérer les cases modifiées ;
// - predit : le salaire prédit pour son profil modifié (vide tant qu'aucune case n'est modifiée).
let salarie = null, vrai = null, predit = null;
// La grille (Min / Mid / Max) du profil de la situation cible, pour avertir quand sa référence dépasse le Max.
let grilleCible = null;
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
  $('proposition').hidden = true;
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
// Pour une liste, le libellé de l'option (« Oui » pour O dans l'exonération d'IR).
function ecrit(champ, valeur) {
  if (valeur == null || valeur === '') return 'non renseigné';
  if (champ.tagName === 'SELECT') return [...champ.options].find(o => o.value === String(valeur))?.textContent ?? valeur;
  return champ.type === 'number' ? fmt(Number(valeur)) : valeur;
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
// Le grade (depuis le 16/12/2026) : une donnée du fichier, qu'on lit telle quelle. Il n'est plus tiré du niveau
// (règle du 11/12/2026 retirée) : changer le niveau ne change pas le grade, les deux ne sont pas liés.
form.addEventListener('input', event => {
  marquer();
  $('form-error').hidden = true;
  $('result').classList.add('stale');
});
form.addEventListener('change', event => {
  if (event.target === $('job')) { updateNiveaux(); marquer(); }
  calculer();
});
const at = (el, name, value) => { el.style.setProperty(name, value + '%'); return el; };
// La figure (depuis le 03/12/2026, concept A) : deux lignes sur la même échelle en MAD, pour lire la grille et les
// comparables dans le même langage.
// - Ligne « Grille du poste » : la zone de référence du Min au Max, le Mid en trait fin, et la fourchette
//   habituelle du profil en moustaches dorées autour du salaire cible.
// - Ligne « Comparables » : la zone de référence du P25 au P75, la médiane en trait fin, et la fourchette de
//   négociation en cadre doré.
// Le point (salaire cible) et le trait (salaire actuel) sont sur les deux lignes, reliés par un pointillé ; leurs
// montants s'écrivent au-dessus. À droite de chaque ligne, la synthèse : l'écart au Mid en % (salaire ÷ Mid − 1) et le rang
// parmi les comparables, de l'actuel vers la cible. L'échelle prend tous les montants : un salaire hors de la
// grille reste visible, au bord.
// band : la grille (Min, Mid, Max) ; r : la prédiction (sa fourchette low / high), ou null ; cible : le salaire
// cible (le point), ou null ; reel : le salaire actuel (le trait), ou null ; comp : les comparables ; nego : la
// fourchette de négociation, ou undefined.
// Pourquoi style.setProperty : la CSP interdit les attributs style, pas le CSSOM.
// Le rang d'un salaire parmi les comparables, à partir de leurs centiles P5 à P95 (arrondi de 5 en 5).
function rang(v, comp) {
  const c = comp && comp.centiles;
  if (!c || !c.length || v == null) return null;
  if (v < c[0]) return '< P5';
  if (v > c[c.length - 1]) return '> P95';
  for (let i = 0; i < c.length - 1; i++) {
    if (v <= c[i + 1]) {
      const t = c[i + 1] > c[i] ? (v - c[i]) / (c[i + 1] - c[i]) : 1;
      return 'P' + Math.round((5 * (i + 1) + 5 * t) / 5) * 5;
    }
  }
  return 'P95';
}
// Un pas d'axe lisible (1, 2 ou 5 × 10^k) pour environ n graduations.
function pasAxe(etendue, n = 5) {
  const brut = etendue / n, p = 10 ** Math.floor(Math.log10(brut)), m = brut / p;
  return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
}
function renderFigure(band, r, cible, reel, comp, nego) {
  const fig = $('fig'); fig.replaceChildren();
  const pairs = comp && comp.available && !comp.masked ? comp : null;
  // La fourchette habituelle : seulement pour un salaire prédit (nouveau collaborateur), pas pour le salaire
  // cible d'un salarié (voir versCible), qui n'en a pas.
  const avecPredit = !!(r && r.predicted != null && r.low != null);
  $('figure').hidden = !band && !pairs;
  if (!band && !pairs) return;
  const negoOk = !!(pairs && nego && nego.low != null);
  const values = [band && band.Min, band && band.Max, pairs && pairs.p25, pairs && pairs.p75,
    avecPredit ? r.low : null, avecPredit ? r.high : null, cible, reel].filter(v => v != null);
  let lo = Math.min(...values), hi = Math.max(...values);
  // Un peu de marge de chaque côté, pour que rien ne colle aux bords.
  const pad = (hi - lo) * .04 || 1;
  lo -= pad; hi += pad;
  const pos = v => (v - lo) / (hi - lo) * 100;
  const cell = (cls, col, row) => { const e = node('div', '', cls); e.classList.add('c' + col, 'r' + row); fig.append(e); return e; };
  // Une étiquette : centrée sur son repère ; « from » part du repère vers la droite, « upto » s'y arrête.
  const label = (v, text, cls) => at(node('span', text, 'lab ' + cls), '--x', pos(v));
  // Un repère des zones (Min, P75...) : son nom en petit et discret, son montant en gras, pour lire le montant
  // d'abord (demande du 03/12/2026).
  const repere = (v, nom, cls) => { const e = label(v, '', cls); e.append(node('i', nom), node('b', mad(v))); return e; };
  const centre = x => x < 8 ? 'from' : x > 92 ? 'upto' : 'mid';
  // Les bouts d'une zone s'écrivent vers l'extérieur ; près d'un bord, ils reviennent vers l'intérieur.
  const bout = (v, gauche) => { const x = pos(v); return gauche ? (x < 15 ? 'from' : 'upto') : (x > 85 ? 'upto' : 'from'); };
  const zone = (a, b, cls) => at(at(node('span', '', 'zone ' + cls), '--a', pos(a)), '--b', pos(b));
  const trait = (v, cls) => at(node('span', '', cls), '--x', pos(v));
  // L'étage du haut : les montants du salaire actuel et du salaire cible.
  const tete = cell('fig-tete', 2, 1);
  // Le salaire cible égal à l'actuel (prédiction plus basse, salaire gardé) : une seule étiquette.
  const egaux = reel != null && cible === reel;
  const xs = egaux ? [['cible', cible, `Actuel = cible ${mad(cible)}`]]
    : [reel != null ? ['actuel', reel, `Actuel ${mad(reel)}`] : null,
      cible != null ? ['cible', cible, `${propose != null ? 'Proposé' : mode === 'nouveau' ? 'Prédit' : 'Cible'} ${mad(cible)}`] : null].filter(Boolean);
  const proches = xs.length === 2 && Math.abs(pos(xs[0][1]) - pos(xs[1][1])) < 18;
  xs.sort((a, b) => a[1] - b[1]).forEach(([cls, v, text], i) =>
    tete.append(label(v, text, cls + ' ' + (proches ? (i === 0 ? 'upto' : 'from') : centre(pos(v))))));
  // Les pointillés qui relient le point et le trait d'une ligne à l'autre.
  const guides = cell('fig-guides', 2, 1);
  if (reel != null) guides.append(trait(reel, 'guide g-actuel'));
  if (cible != null) guides.append(trait(cible, 'guide g-cible'));
  // Une ligne de la figure : son nom à gauche, sa piste au milieu, sa synthèse à droite.
  const ligne = (row, nom, sous, remplir, statNom, statValeur) => {
    const n = cell('fig-nom', 1, row); n.append(node('strong', nom), ...[].concat(sous).map(t => node('small', t)));
    const piste = cell('fig-piste', 2, row); remplir(piste);
    const s = cell('fig-stat', 3, row);
    if (statValeur) s.append(node('small', statNom), node('strong', statValeur));
  };
  const marqueurs = (piste, moustaches) => {
    if (moustaches && avecPredit) piste.append(zone(r.low, r.high, 'habituelle'));
    if (reel != null) piste.append(trait(reel, 'm-actuel'));
    if (cible != null) piste.append(trait(cible, 'm-cible'));
  };
  const fleche = (a, b, f) => a != null && b != null && f(a) !== f(b) ? `${f(a)} → ${f(b)}` : a != null ? f(a) : b != null ? f(b) : '';
  if (band) {
    // L'écart VR, l'écart au Mid en pourcentage (demande du 07/12/2026, nom choisi par l'utilisateur), à la place du compa-ratio : (salaire ÷ Mid − 1) × 100.
    // Un compa-ratio de 0,88 s'écrit « −12 % » : 12 % sous le milieu de la grille.
    const ecartMid = v => {
      if (v == null || !band.Mid) return null;
      const e = Math.round((v / band.Mid - 1) * 1000) / 10;
      return (e > 0 ? '+' : e < 0 ? '−' : '') + new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 1}).format(Math.abs(e)) + ' %';
    };
    ligne(2, 'Grille du poste', 'Min · Mid · Max', piste => {
      piste.append(zone(band.Min, band.Max, 'ref'), trait(band.Mid, 'milieu'),
        repere(band.Min, 'Min', 'bas ' + bout(band.Min, true)),
        repere(band.Max, 'Max', 'bas ' + bout(band.Max, false)),
        repere(band.Mid, 'Mid', 'haut ' + centre(pos(band.Mid))));
      marqueurs(piste, true);
    }, 'Écart VR', fleche(ecartMid(reel), ecartMid(cible), x => x));
  }
  if (pairs) {
    ligne(3, 'Comparables', [pairs.scope, `${fmt(pairs.count)} ${pairs.count > 1 ? 'personnes' : 'personne'}`], piste => {
      piste.append(zone(pairs.p25, pairs.p75, 'ref'));
      if (negoOk) piste.append(zone(nego.low, nego.high, 'nego'));
      piste.append(trait(pairs.median, 'milieu'),
        repere(pairs.p25, 'P25', 'bas ' + bout(pairs.p25, true)),
        repere(pairs.p75, 'P75', 'bas ' + bout(pairs.p75, false)),
        repere(pairs.median, 'Médiane', 'haut ' + centre(pos(pairs.median))));
      marqueurs(piste, false);
    }, 'Rang parmi eux', fleche(rang(reel, pairs), rang(cible, pairs), x => x));
  }
  // L'axe, en MAD.
  // Une graduation tous les 90 px environ : sur une figure étroite, moins de graduations, qui ne se touchent pas.
  const axe = cell('fig-axe', 2, 4), pas = pasAxe(hi - lo, Math.max(2, Math.floor((axe.clientWidth || 450) / 90)));
  for (let v = Math.ceil(lo / pas) * pas; v <= hi; v += pas) {
    axe.append(label(v, fmt(v), 'grad ' + centre(pos(v))));
  }
  // Deux bouts trop proches (P25 et P75 d'un groupe serré, Min près du bord) : les deux étiquettes du bas se
  // touchent. Le bout de gauche s'écrit alors à gauche de son repère, celui de droite à droite ; si elles se
  // touchent encore, celle de droite descend d'un étage.
  for (const piste of fig.querySelectorAll('.fig-piste')) {
    const [g, d] = [...piste.querySelectorAll('.lab.bas')];
    if (!g || !d) continue;
    const touche = () => g.getBoundingClientRect().right + 4 > d.getBoundingClientRect().left;
    if (!touche()) continue;
    g.classList.remove('from'); g.classList.add('upto');
    d.classList.remove('upto'); d.classList.add('from');
    if (touche()) { d.classList.add('bas2'); piste.classList.add('haute'); }
  }
  fig.classList.toggle('sans-tete', !xs.length);
  $('key-target').hidden = cible == null;
  $('key-target').querySelector('span').textContent = propose != null ? 'Salaire proposé' : mode === 'nouveau' ? 'Salaire prédit' : 'Salaire cible';
  $('key-real').hidden = reel == null;
  $('key-range').hidden = !avecPredit;
  $('key-nego').hidden = !negoOk;
}
// Le profil en une ligne : métier, niveau, ancienneté, entité.
const ligneProfil = p => [`${p.job_family} · Niveau ${p.niveau}`,
  p.seniority == null || p.seniority === '' ? null : `${fmt(Number(p.seniority))} ${p.seniority < 2 ? 'an' : 'ans'} d’ancienneté`,
  p.entite || null].filter(Boolean).join(' · ');
// Un montant qui peut manquer : « Non disponible », jamais 0.
const madN = value => value == null ? 'Non disponible' : madU(value);

// ---------- Les repères internes (depuis le 02/12/2026) ----------
// D'après les règles de proposition de la N+2 : les comparables (même entité et même poste, sinon même entité
// et même niveau, le salarié lui-même retiré), leurs salaires P25, médiane et P75 (plus de seuil de
// confidentialité depuis le 03/12/2026), la fourchette de négociation (la grille cible ∩ P25-P75 des comparables) et la place du
// salaire retenu dans cette fourchette et dans la grille. Ce sont des repères : ils ne changent pas le salaire.
// Depuis le 03/12/2026, tout se lit sur la figure : le périmètre et le nombre des comparables sont écrits sur leur
// ligne, la fourchette de négociation et la place du salaire se voient. Sous la figure, il ne reste qu'une phrase
// quand il n'y a pas de comparables : pourquoi (pas d'entité choisie, personne dans l'entité).
function renderReperes(comp) {
  const sans = !!comp && !comp.available;
  $('reperes').hidden = !sans;
  if (!sans) return;
  $('rep-titre').textContent = 'Comparables';
  $('rep-scope').textContent = '';
  $('rep-ligne1').textContent = comp.reason || '';
  $('rep-ligne2').textContent = '';
}
// La phrase sous un salaire prédit : sa fourchette habituelle et, s'il manque une information, laquelle.
// Sans salaire prédit, la phrase dit pourquoi.
const notePredit = r => r.predicted != null ? `Fourchette habituelle pour ce profil : entre ${madU(r.low)} et ${madU(r.high)}.`
    // Le niveau d'études non déterminé est signalé : le modèle ne met rien à sa place.
    + (r.education_unknown ? ' Niveau d’études non déterminé : le salaire est prédit sans cette information.' : '')
  : !r.available ? 'Le modèle n’a pas pu apprendre sur les fichiers chargés.'
  : r.missing.length ? `À renseigner : ${r.missing.join(', ')}.`
  : 'Pas de grille ou de marché exploitable pour ce métier et ce niveau.';
// Pour un salarié (demande du 03/12/2026) : le salaire de la cible est son salaire actuel + l'effet de la
// modification (le modèle pour le profil modifié moins le modèle pour son profil actuel ; voir analyze dans
// engine.py). r.cible devient le « predicted » de la page ; modele garde ce que le modèle donne pour le profil
// modifié. La fourchette habituelle du profil ne s'applique pas à lui : elle n'est pas dessinée.
const versCible = r => ({...r, modele: r.predicted, predicted: r.cible ?? null, low: null, high: null});
// La phrase sous le salaire cible d'un salarié : d'où vient le chiffre. Sans cible, la raison.
// La phrase qui détaillait l'effet (« Salaire actuel +6 090 MAD : l'effet de la modification… ») est retirée
// le 03/12/2026 : elle encombrait. Restent seulement ce qu'il faut signaler : un niveau d'études non déterminé,
// ou la raison pour laquelle il n'y a pas de salaire cible.
const noteCible = r => r.predicted != null
  ? (r.education_unknown ? 'Niveau d’études non déterminé : le salaire est prédit sans cette information.' : '')
  : r.modele != null ? 'Pas de salaire prédit pour son profil actuel : l’effet de la modification ne se calcule pas.'
  : notePredit(r);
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
  $('predit-titre').textContent = bas ? 'Salaire retenu' : 'Salaire cible';
  // Un effet négatif (le modèle donne moins pour le profil modifié que pour le profil actuel) : la cible
  // calculée est plus basse que le salaire actuel ; règle du 01/12/2026, on garde le salaire actuel.
  if (bas) $('flag').replaceChildren(node('s', madU(r.predicted), 'barre'), ` (effet ${signeMad(r.effet)} MAD), plus bas que le salaire actuel : le salaire actuel est gardé.`);
}

// ---------- Les montants de la situation actuelle et de la situation cible ----------
// Les lignes du tableau, dans l'ordre de lecture : depuis le 16/12/2026, le salaire annuel de référence en premier
// (c'est le salaire du fichier, du modèle et de la proposition), le FR et l'IV en annuel, puis le salaire annuel de
// base (le brut = référence − FR annuel − IV annuel, celui que le simulateur de paie attend), le net mensuel global
// (net + FR et IV mensuels). Le bonus cible et le total cash ne s'affichent plus depuis le 03/12/2026.
// Exemple : référence 444 314, FR annuel 24 000, IV annuel 36 000 -> brut 384 314, net global 25 560.
// Depuis le 09/12/2026, le net vient du vrai calcul de paie (simulateur Excel, decision_support/paie.py), et trois
// lignes s'ajoutent : l'IR mensuel, les cotisations salariales mensuelles et le salaire social annuel estimé (le coût employeur). Sans le
// simulateur dans input/, ces trois lignes disent « Non disponible » et le net reste provisoire.
const LIGNES = [['reference', 'Salaire annuel de référence'], ['fr_annuel', 'FR annuel'], ['iv_annuel', 'IV annuel'],
  ['brut', 'Salaire annuel de base (brut)'],
  ['cotisations_mensuelles', 'Cotisations salariales mensuelles'], ['ir_mensuel', 'IR mensuel'],
  // Plus de ligne « Salaire net mensuel » (retirée le 09/12/2026 à la demande de l'utilisateur) : le net global
  // (net + FR + IV) suffit, et c'est lui qu'on modifie.
  ['net_global', 'Salaire net mensuel global'],
  ['cout_employeur', 'Salaire social annuel estimé']];
// Le détail des cotisations salariales mensuelles (demande du 16/12/2026) : les six retenues, sous les noms de la
// fiche Simulateur_Indiv de l'Excel (B16 à B21), pour comparer ligne à ligne. Replié par défaut : un clic sur la
// ligne « Cotisations salariales mensuelles » le déplie dans les deux situations à la fois (les tableaux restent
// alignés). Sans le simulateur dans input/, pas de détail, donc pas de bouton.
const DETAIL_COTISATIONS = [['cnss', 'Retenue CNSS (mensuelle)'], ['mutuelle', 'Retenue Mutuelle (mensuelle)'],
  ['assurances', 'Retenue Assurances (mensuelle)'], ['cimr', 'Cotisation C.I.M.R. (mensuelle)'],
  ['retraite_complementaire', 'Retraite complémentaire (mensuelle)'], ['fonds_solidarite', 'Fonds de solidarité (mensuel)']];
let detailOuvert = false;
function appliquerDetail() {
  document.querySelectorAll('.sous-cotisation').forEach(el => { el.hidden = !detailOuvert; });
  document.querySelectorAll('.detail-bascule').forEach(b => b.setAttribute('aria-expanded', String(detailOuvert)));
}
// Le bouton à mettre devant le nom de la ligne des cotisations : le nom lui-même devient cliquable.
function boutonDetail(nom) {
  const bouton = node('button', '', 'detail-bascule');
  bouton.type = 'button';
  bouton.title = 'Voir le détail des cotisations, comme dans le simulateur';
  bouton.setAttribute('aria-expanded', String(detailOuvert));
  bouton.append(node('span', '▸', 'detail-chevron'), nom);
  bouton.addEventListener('click', () => { detailOuvert = !detailOuvert; appliquerDetail(); });
  return bouton;
}
// Les six lignes du détail, sous la ligne des cotisations. valeurs : {cnss: ..., ...}, ou null (montants vides).
// Rend les lignes et les cellules de montant, pour les remplir plus tard (situation cible).
function lignesDetail(valeurs) {
  const montants = {};
  const lignes = DETAIL_COTISATIONS.map(([k, nom]) => {
    const tr = document.createElement('tr'), td = document.createElement('td');
    tr.className = 'sous-cotisation';
    tr.hidden = !detailOuvert;
    montants[k] = node('span', valeurs ? madN(valeurs[k]) : '', 'montant');
    td.append(montants[k]);
    tr.append(node('th', nom), td);
    return tr;
  });
  return {lignes, montants};
}
// La situation cible : les cellules de montant (pour les remplir) et les deux cases FR / IV mensuels.
let cellules = {}, cellulesDetail = {}, cibleSim = null, revisionCible = 0;
function renderActuelle() {
  const a = salarie.actuelle, table = $('actuelle-lignes');
  $('actuelle-profile').textContent = ligneProfil(salarie.profile);
  $('actuelle-salaire').textContent = mad(salarie.salary);
  // La position dans la grille n'est plus écrite sous le salaire (retirée le 03/12/2026 : elle encombrait).
  // Reste seulement l'absence de grille, qui explique pourquoi la figure manque.
  $('actuelle-note').textContent = salarie.compa == null ? 'Pas de grille pour ce métier et ce niveau.' : '';
  $('actuelle-note').hidden = salarie.compa != null;
  // D'où viennent le FR et l'IV (depuis le 02/12/2026) : le barème de son code poste, sinon 0, avec « non régi
  // par un barème indemnitaire » (mots du 03/12/2026).
  const ORIGINE = {'barème': 'barème du poste', 'sans barème': SANS_BAREME};
  table.replaceChildren(...LIGNES.flatMap(([cle, nom]) => {
    const detail = cle === 'cotisations_mensuelles' && a.cotisations_detail;
    const tr = document.createElement('tr'), th = detail ? node('th', '') : node('th', nom);
    if (detail) th.append(boutonDetail(nom));
    tr.className = 'ligne-' + cle;
    const origine = cle === 'fr_annuel' ? salarie.fr_source : cle === 'iv_annuel' ? salarie.iv_source : null;
    if (ORIGINE[origine]) th.append(' ', node('span', ORIGINE[origine], 'propose'));
    tr.append(th, node('td', madN(a[cle])));
    return detail ? [tr, ...lignesDetail(a.cotisations_detail).lignes] : [tr];
  }));
}
// Construit le tableau de la situation cible : une ligne par montant, avec une case à modifier pour le FR et
// pour l'IV mensuels. Ces deux cases ne font pas partie du profil : on les change dans la situation cible, et
// les autres montants se recalculent. Pour un salarié, elles partent des valeurs du fichier ; pour un nouveau
// collaborateur, elles partent vides.
// Une case pour le FR ou l'IV annuel (en annuel depuis le 03/12/2026) : pour un salarié, son montant actuel
// (barème de son poste × 12, sinon 0) ; pour un nouveau collaborateur, 0 (son poste n'est pas connu, donc pas de
// barème). Depuis le 02/12/2026, une absence de barème vaut 0, plus « non renseigné ».
function caseAnnuelle(cle, nom) {
  const entree = document.createElement('input');
  Object.assign(entree, {type: 'number', min: 0, step: 1, id: 'cible-' + cle, placeholder: '0',
    value: salarie ? salarie.actuelle[cle] : 0});
  entree.setAttribute('aria-label', nom + ', en MAD');
  // Une case vidée reprend son montant de départ (celui du salarié, 0 pour un nouveau collaborateur).
  entree.addEventListener('change', () => { if (entree.value === '') entree.value = departCase(cle); majCible(); });
  return entree;
}
// La case du salaire net mensuel global (net + FR + IV, depuis le 09/12/2026 ; d'abord le net mensuel, remplacé
// le même jour à la demande de l'utilisateur) : elle montre le net global calculé. On y tape un net global, et le
// serveur cherche le brut annuel qui le donne (paie.net_vers_brut, comme la macro « Brut depuis net » du
// simulateur), avec le FR et l'IV de la cible. Une case vidée rend la
// main au salaire proposé.
// La case du salaire annuel de base (brut), sur le même modèle (demande du 16/12/2026) : elle montre le brut calculé
// (référence − FR − IV). On y tape un brut, et toute la simulation repart de lui avec le FR et l'IV en place : la
// référence devient brut + FR + IV annuels, puis cotisations, IR, net global et salaire social. Tant qu'il est imposé,
// changer le FR ou l'IV garde ce brut et fait bouger la référence. Une case vidée rend la main au salaire proposé.
// force : le net global ou le brut tapé (null = calculé). Les deux ne s'imposent pas en même temps : taper l'un
// libère l'autre.
const force = {net_global: null, brut: null};
const CASES_FORCEES = ['net_global', 'brut'];
const TITRES_FORCES = {
  net_global: 'Tape un net global : le brut et la référence se recalculent. Vide la case pour revenir au salaire proposé.',
  brut: 'Tape un brut annuel : la référence devient brut + FR + IV, et tout se recalcule. Vide la case pour revenir au salaire proposé.'};
function caseForcee(cle, nom) {
  const entree = document.createElement('input');
  Object.assign(entree, {type: 'number', min: 0, step: 1, id: 'cible-' + cle, placeholder: 'calculé'});
  entree.setAttribute('aria-label', nom + ', en MAD');
  entree.title = TITRES_FORCES[cle];
  entree.addEventListener('change', () => {
    const v = entree.value === '' ? null : Number(entree.value);
    // Le même montant que celui déjà calculé ne force rien.
    force[cle] = v != null && force[cle] == null && cibleSim && v === cibleSim[cle] ? null : v;
    if (force[cle] != null) for (const autre of CASES_FORCEES) if (autre !== cle) force[autre] = null;
    majCible();
  });
  return entree;
}
// ---------- Le barème du poste de la cible (depuis le 02/12/2026) ----------
// Un seul barème, par code poste (input/bareme_iv_fr.xlsx) ; pas de barème par niveau. Quand le poste de la
// cible est connu (le salarié garde son métier et son niveau) et qu'il a un barème, ses montants s'écrivent à
// côté du nom de la case, en annuel comme la case (« barème : 24 000 » pour 2 000 par mois), pour comparer.
// Rien ne remplace ce qui est dans la case, et rien ne se recalcule (règle du 01/12/2026).
const CLE_PROPOSEE = {fr_annuel: 'fr', iv_annuel: 'iv'};
// Un poste connu qui n'est pas dans le barème (demande du 03/12/2026), écrit pareil des deux côtés.
const SANS_BAREME = 'non régi par un barème indemnitaire';
function proposerIvFr(p) {
  for (const [cle, champ] of Object.entries(CLE_PROPOSEE)) {
    const c = cellules[cle];
    if (!c || !c.source) continue;
    c.source.textContent = !p ? '' : p.regi ? `barème : ${mad(p[champ] * 12)}` : SANS_BAREME;
    c.source.title = p && p.regi ? `D’après le ${p.source}` : '';
  }
}
// Les six cartes du nouveau collaborateur, dans l'ordre du tableau (depuis le 03/12/2026). Les cartes FR et IV
// annuels se remplissent (saisir : true).
const TUILES = [
  {cle: 'reference', nom: 'Salaire annuel de référence', note: 'Le salaire prédit pour ce profil'},
  {cle: 'fr_annuel', nom: 'FR annuel', saisir: true},
  {cle: 'iv_annuel', nom: 'IV annuel', saisir: true},
  {cle: 'brut', nom: 'Salaire annuel de base (brut)', note: 'Référence − FR et IV annuels. Tape un montant : la référence suit', brut: true},
  {cle: 'cotisations_mensuelles', nom: 'Cotisations salariales mensuelles', note: 'CNSS, mutuelle, CIMR, assurances'},
  {cle: 'ir_mensuel', nom: 'IR mensuel', note: 'Barème de l’année du simulateur'},
  {cle: 'net_global', nom: 'Salaire net mensuel global', note: 'Brut − cotisations − IR, + FR et IV mensuels. Tape un montant : la référence suit', net: true},
  {cle: 'cout_employeur', nom: 'Salaire social annuel estimé', note: 'Référence + charges patronales'}];
function construireTuiles() {
  cellules = {};
  cellulesDetail = {};
  // Une seule présentation à la fois : le tableau du mode salarié est vidé (ses cases FR / IV ont les mêmes noms).
  $('cible-lignes').replaceChildren();
  $('tuiles').replaceChildren(...TUILES.map(t => {
    const carte = node('div', '', `tuile tuile-${t.cle}` + (t.saisir || t.net || t.brut ? ' a-saisir' : '')), valeur = node('div', '', 'tuile-valeur');
    const note = node('p', t.note || '', 'tuile-note'), montant = node('span', '', 'montant');
    let entree = null;
    if (t.saisir) {
      entree = caseAnnuelle(t.cle, t.nom);
      valeur.append(entree, node('span', 'MAD / an', 'tuile-unite'));
    } else if (t.net || t.brut) {
      entree = caseForcee(t.cle, t.nom);
      valeur.append(entree, node('span', t.net ? 'MAD / mois' : 'MAD / an', 'tuile-unite'));
    } else {
      valeur.append(montant);
    }
    const nom = node('p', '', 'tuile-nom');
    nom.append(t.cle === 'cotisations_mensuelles' ? boutonDetail(t.nom) : t.nom);
    // Sous la carte des cotisations : le détail des six retenues, replié (voir DETAIL_COTISATIONS).
    let liste = null;
    if (t.cle === 'cotisations_mensuelles') {
      liste = node('dl', '', 'tuile-detail sous-cotisation');
      liste.hidden = !detailOuvert;
      for (const [k, n] of DETAIL_COTISATIONS) {
        cellulesDetail[k] = node('dd', '');
        liste.append(node('dt', n), cellulesDetail[k]);
      }
    }
    // Sous les cartes FR et IV : le montant du barème du poste, s'il y en a un.
    const source = t.saisir ? node('span', '', 'propose') : null;
    if (source) note.prepend(source);
    carte.append(nom, valeur, note);
    if (liste) carte.append(liste);
    cellules[t.cle] = {tr: carte, montant, delta: node('small', ''), entree, th: nom, source};
    return carte;
  }));
}
function construireCible() {
  // Un nouveau tableau repart sans brouillon : la version gardée sera celle de ses cases (voir majCible).
  gardees = null;
  force.net_global = force.brut = null;
  // Nouveau collaborateur : des cartes. Salarié : le tableau, aligné ligne à ligne sur la situation actuelle.
  if (mode === 'nouveau') return construireTuiles();
  cellules = {};
  cellulesDetail = {};
  $('tuiles').replaceChildren();
  $('cible-lignes').replaceChildren(...LIGNES.flatMap(([cle, nom]) => {
    const tr = document.createElement('tr'), td = document.createElement('td');
    tr.className = 'ligne-' + cle;
    const entree = cle === 'fr_annuel' || cle === 'iv_annuel' ? caseAnnuelle(cle, nom + ' de la situation cible')
      : CASES_FORCEES.includes(cle) ? caseForcee(cle, nom + ' de la situation cible') : null;
    const delta = node('small', '', 'delta'), montant = node('span', '', 'montant');
    // L'écart (ou « Actuel : ... » pour une case) s'écrit devant le montant, sur la même ligne.
    td.append(delta, entree || montant);
    const th = node('th', '');
    th.append(cle === 'cotisations_mensuelles' ? boutonDetail(nom) : nom);
    // À côté du nom des cases FR et IV : le montant proposé et d'où il vient.
    const source = entree ? node('span', '', 'propose') : null;
    if (source) th.append(' ', source);
    cellules[cle] = {tr, montant, delta, entree, th, source};
    tr.append(th, td);
    if (cle !== 'cotisations_mensuelles') return [tr];
    const detail = lignesDetail(null);
    cellulesDetail = detail.montants;
    return [tr, ...detail.lignes];
  }));
}
// Les lignes qu'une case FR ou IV modifiée fait bouger. Sert à écrire « Actuel : ... » devant la case.
// Le brut reste fixe (décision du 16/12/2026 au soir) : un FR ou un IV de plus s'ajoute, et la référence suit.
const TOUCHES = {fr_annuel: ['fr_annuel', 'reference', 'net_global', 'cout_employeur'],
                 iv_annuel: ['iv_annuel', 'reference', 'net_global', 'cout_employeur']};
const CASES = ['fr_annuel', 'iv_annuel'];
// ---------- Avant / après (concept A, retenu le 09/12/2026) ----------
// On change le FR ou l'IV de la situation cible : chaque ligne touchée montre l'ancien montant barré, l'écart et
// le nouveau, et une barre sous le tableau propose « Revenir à avant » ou « Garder ce changement ». « Avant »,
// c'est la dernière version gardée (au départ : les cases telles qu'elles s'affichent). Garder : la version
// tapée devient la référence, plus rien n'est barré. Revenir : les cases reprennent la version gardée.
// gardees : les montants annuels gardés des deux cases (null = case vide), et le net global et le brut imposés gardés
// (null = calculé). Un net ou un brut tapé compte comme un changement, avec le même avant / après.
let gardees = null;
// Une case FR ou IV vidée vaut son montant de départ (0 pour un nouveau collaborateur) : elle ne compte pas comme
// un changement.
const departCase = cle => salarie ? salarie.actuelle[cle] ?? 0 : 0;
const valeurCase = cle => cellules[cle].entree.value === '' ? departCase(cle) : Number(cellules[cle].entree.value);
const garderCases = () => { gardees = {...Object.fromEntries(CASES.map(cle => [cle, valeurCase(cle)])), net_global: force.net_global, brut: force.brut}; };
const forceModifiee = cle => !!gardees && force[cle] !== gardees[cle];
const enBrouillon = () => !!gardees && (CASES.some(cle => valeurCase(cle) !== gardees[cle]) || CASES_FORCEES.some(forceModifiee));
// La barre « Revenir à avant / Garder ce changement », créée une fois, posée sous le tableau ou sous les cartes.
function barreBrouillon() {
  let barre = $('brouillon');
  if (!barre) {
    barre = node('div', '', 'brouillon');
    barre.id = 'brouillon';
    barre.setAttribute('role', 'status');
    const texte = node('span', '', 'brouillon-texte'), revenir = node('button', 'Revenir à avant', 'bouton-revenir');
    const garder = node('button', 'Garder ce changement', 'bouton-garder');
    revenir.type = garder.type = 'button';
    revenir.addEventListener('click', () => {
      for (const cle of CASES) cellules[cle].entree.value = gardees[cle] == null ? '' : gardees[cle];
      force.net_global = gardees.net_global;
      force.brut = gardees.brut;
      majCible();
    });
    garder.addEventListener('click', () => { garderCases(); majCible(); });
    const boutons = node('div', '', 'brouillon-boutons');
    boutons.append(revenir, garder);
    barre.append(texte, boutons);
  }
  // Sous le tableau (salarié) ou sous les cartes (nouveau collaborateur).
  (mode === 'nouveau' ? $('tuiles') : $('cible-note')).after(barre);
  return barre;
}
// Recalcule les montants de la situation cible à partir du salaire annuel de référence de la cible (le salaire
// proposé, sinon le salaire prédit, sinon le salaire actuel ; tous sont des références depuis le 16/12/2026).
// Le serveur en retire le FR et l'IV DE DÉPART (ceux du salarié, 0 pour un nouveau collaborateur) pour trouver le
// brut, qui ne bouge plus ; un FR ou un IV modifié s'ajoute ensuite à ce brut, et la référence suit. Le serveur fait le calcul de paie du simulateur Excel (voir
// calcul_simple dans engine.py et paie.py), avec le FR et l'IV tapés (depuis le 09/12/2026).
// Une ligne que le salaire brut fait changer par rapport à l'actuel passe en jaune, avec l'écart en %. Un FR ou un
// IV tapé et pas encore gardé : avant / après sur chaque ligne touchée (voir plus haut).
async function majCible() {
  const predite = predit && predit.predicted != null ? predit.predicted : null;
  if (!salarie && predite == null && propose == null) return;
  // Le salaire annuel de référence de la cible : le salaire retenu (jamais plus bas que l'actuel pour un salarié).
  // Depuis le 04/12/2026, le salaire proposé ; sans proposition, comme avant.
  const numero = ++revisionCible, reference = propose ?? (predite != null ? salaireRetenu(predit) : salarie.salary);
  // Le FR et l'IV annuels de départ : ceux du fichier pour un salarié, rien pour un nouveau collaborateur.
  const depart = cle => salarie && salarie[cle === 'fr_annuel' ? 'fr_renseigne' : 'iv_renseigne'] ? salarie.actuelle[cle] : null;
  if (!gardees) garderCases();
  // Le serveur compte en mensuel : l'annuel / 12. Une case vide reprend la valeur de départ.
  const mensuelDe = valeurs => cle => { const v = valeurs[cle] ?? depart(cle); return v == null ? null : v / 12; };
  const tapees = Object.fromEntries(CASES.map(cle => [cle, valeurCase(cle)]));
  // L'âge du profil, s'il est saisi : il compte pour la retraite complémentaire du calcul de paie.
  const age = document.getElementById('model-Age')?.value || (salarie && salarie.profile.Age) || null;
  // Le grade du profil (depuis le 10/12/2026) : sa classe (0602 -> 6) choisit la retraite complémentaire du calcul
  // de paie. Vide : la classe de config/paie.yaml.
  const grade = $('grade').value.trim() || null;
  // L'exonération d'IR du profil (depuis le 16/12/2026) : O, l'IR vaut 0. Vide : non.
  const exo_ir = $('exo-ir').value || null;
  // Un net imposé : le serveur part de ce net et retrouve le brut. Un brut imposé : la référence = brut + FR + IV.
  tapees.net_global = force.net_global;
  tapees.brut = force.brut;
  const corps = valeurs => ({reference, fr_depart: departCase('fr_annuel') / 12, iv_depart: departCase('iv_annuel') / 12,
                             fr_mensuel: mensuelDe(valeurs)('fr_annuel'), iv_mensuel: mensuelDe(valeurs)('iv_annuel'),
                             niveau: $('niveau').value, age, grade, exo_ir, net_global: valeurs.net_global, brut: valeurs.brut});
  const brouillon = enBrouillon();
  // Les montants que le FR ou l'IV tapé touche : ceux de la case dont la valeur diffère du fichier.
  const touches = new Set(CASES.filter(cle => valeurCase(cle) !== departCase(cle)).flatMap(cle => TOUCHES[cle]));
  $('cible-note').hidden = true;
  let avant = null;
  try {
    // Deux calculs en brouillon : la version tapée et la version gardée (« avant »), avec la même référence.
    [cibleSim, avant] = await Promise.all([demander('/api/simuler', corps(tapees)),
                                           brouillon ? demander('/api/simuler', corps(gardees)) : null]);
  } catch (error) {
    if (numero === revisionCible) { $('cible-note').textContent = error.message; $('cible-note').hidden = false; }
    return;
  }
  if (numero !== revisionCible) return;
  const actuelle = salarie ? salarie.actuelle : null;
  let lignesTouchees = 0;
  for (const [cle] of LIGNES) {
    const c = cellules[cle];
    if (!c) continue;
    const ecart = actuelle ? cibleSim[cle] - actuelle[cle] : 0;
    // Avant / après : la ligne a bougé depuis la version gardée.
    const bouge = !!avant && avant[cle] != null && cibleSim[cle] != null && avant[cle] !== cibleSim[cle];
    // change : la ligne diffère de la situation actuelle (le salaire brut a bougé). Un montant non disponible
    // d'un côté (sans simulateur) n'a pas d'écart.
    const comparable = actuelle && cibleSim[cle] != null && actuelle[cle] != null;
    const change = !!comparable && !c.entree && cibleSim[cle] !== actuelle[cle], touche = touches.has(cle);
    c.tr.classList.toggle('changed', change || bouge);
    if (CASES_FORCEES.includes(cle) && c.entree) {
      // La case du net ou du brut : le montant imposé, sinon le calculé. Changé et pas gardé : l'ancien barré devant.
      const modifie = forceModifiee(cle), differe = !!comparable && cibleSim[cle] !== actuelle[cle];
      c.tr.classList.toggle('changed', differe || bouge || modifie);
      c.tr.classList.toggle('brouillon-ligne', modifie);
      c.entree.value = force[cle] ?? cibleSim[cle] ?? '';
      if (modifie) {
        lignesTouchees += 1;
        c.delta.replaceChildren(node('s', avant ? mad(avant[cle]) : '', 'avant'));
      } else {
        // L'écart du net mensuel global s'écrit en MAD (demande du 17/12/2026 : l'augmentation du net se lit en
        // montant) ; celui du brut reste en pourcentage de l'actuel (en MAD si l'actuel vaut 0).
        c.delta.textContent = !differe ? '' : cle === 'net_global' || !actuelle[cle] ? `${signeMad(ecart)} MAD`
          : `${signe(ecart / actuelle[cle] * 100)} %`;
      }
      c.th.querySelector('.badge-modifie, .badge-impose')?.remove();
      if (modifie) c.th.append(' ', node('span', 'modifié', 'badge-modifie'));
      else if (force[cle] != null) c.th.append(' ', node('span', 'imposé, la référence suit', 'badge-impose'));
      continue;
    }
    c.tr.classList.toggle('brouillon-ligne', bouge || (!!c.entree && brouillon && valeurCase(cle) !== gardees[cle]));
    if (c.entree) {
      // Une case modifiée et pas gardée : son ancienne valeur barrée devant, et « modifié » à côté de son nom.
      const modifiee = brouillon && valeurCase(cle) !== gardees[cle];
      if (modifiee) {
        lignesTouchees += 1;
        c.delta.replaceChildren(node('s', madN(gardees[cle] ?? depart(cle) ?? 0), 'avant'));
      } else {
        c.delta.textContent = touche && actuelle ? `Actuel : ${depart(cle) == null ? 'non renseigné' : madU(depart(cle))}` : '';
      }
      c.th.querySelector('.badge-modifie')?.remove();
      if (modifiee) c.th.append(' ', node('span', 'modifié', 'badge-modifie'));
      continue;
    }
    // Nouveau collaborateur sans salarié : le montant s'écrit tel quel.
    const texte = c.format ? (salarie ? c.format(cibleSim[cle]) : '') : madN(cibleSim[cle]);
    if (bouge) {
      c.montant.replaceChildren(node('s', mad(avant[cle]), 'avant'), node('span', signeMad(cibleSim[cle] - avant[cle]), 'ecart-brouillon'), texte);
      c.delta.textContent = '';
    } else {
      c.montant.textContent = texte;
      // L'écart avec l'actuel se lit en pourcentage de la valeur actuelle ; si elle vaut 0, en MAD.
      if (c.delta) c.delta.textContent = !change ? '' : actuelle[cle] ? `${signe(ecart / actuelle[cle] * 100)} %` : `${signeMad(ecart)} MAD`;
    }
  }
  // Le détail des cotisations de la cible ; une retenue différente de la situation actuelle passe en jaune.
  // Sans le simulateur (pas de détail), les boutons du détail disparaissent.
  const detailCible = cibleSim.cotisations_detail, detailActuel = actuelle && actuelle.cotisations_detail;
  for (const [k] of DETAIL_COTISATIONS) {
    const cellule = cellulesDetail[k];
    if (!cellule) continue;
    cellule.textContent = detailCible ? madN(detailCible[k]) : '';
    cellule.closest('tr')?.classList.toggle('changed', !!detailCible && !!detailActuel && detailCible[k] !== detailActuel[k]);
  }
  document.querySelectorAll('.detail-bascule').forEach(b => { b.disabled = !detailCible; });
  // Une référence au-dessus du Max de la grille (un FR ou un IV ajouté, un brut ou un net tapé) : on le dit.
  if (grilleCible && grilleCible.Max != null && cibleSim.reference > grilleCible.Max) {
    $('cible-note').textContent = `Le salaire annuel de référence (${madU(cibleSim.reference)}) dépasse le Max de la grille (${madU(grilleCible.Max)}).`;
    $('cible-note').hidden = false;
  }
  const barre = barreBrouillon();
  barre.hidden = !brouillon;
  barre.querySelector('.brouillon-texte').textContent = `${lignesTouchees} changement${lignesTouchees > 1 ? 's' : ''} non gardé${lignesTouchees > 1 ? 's' : ''}`;
}

// ---------- La proposition salariale (depuis le 04/12/2026, concept C « reçu ») ----------
// Ligne par ligne : le coefficient α (lu dans la matrice ou le barème de config/proposition.yaml), puis les ancrages
// avec leur formule écrite avec les vrais chiffres (Salaire ML, Salaire Pairs, Salaire Grille, Historique dossiers en
// cours), puis le calcul complet de S_Proposition et de S_Final, et le salaire proposé. Les mots sont ceux de
// l'utilisateur (Ŷ cible, P25, P75, Min, Mid). Exemple (Mat00015) : α 0,625, ML 187 030, Pairs
// 234 534, Grille 186 589 -> 0,40 × 187 030 + 0,40 × 234 534 + 0,20 × 186 589 = 205 943.
const virgule = (v, n = 3) => new Intl.NumberFormat('fr-FR', {maximumFractionDigits: n}).format(v);
const pct = w => `${Math.round(w * 100)} %`;
// Un morceau de formule : le texte gris, et les nombres en noir (<em>).
function formule(...morceaux) {
  const span = node('span', '', 'recu-f');
  for (const m of morceaux) span.append(typeof m === 'string' || m instanceof Node ? m : node('em', m[0]));
  return span;
}
function ligneRecu(nom, f, valeur, cls) {
  const div = node('div', '', 'recu-ligne' + (cls ? ' ' + cls : ''));
  const n = node('span', '', 'recu-n');
  n.append(...(Array.isArray(nom) ? nom : [nom]));
  div.append(n, f, node('span', valeur, 'recu-v'));
  return div;
}
const sous = (lettre, indice) => { const s = document.createElement('span'); s.append(lettre, node('sub', indice)); return s; };
// La proposition par taux (demandes du 17 et du 18/12/2026, concept A) : trois taux, ML, Grille (matrice compétence ×
// positionnement dans la grille) et Pairs (matrice compétence × rang parmi les pairs), chacun avec sa formule écrite
// avec les vrais chiffres ; les trois ancrages à venir restent « En cours » ; puis le taux global pondéré et
// S_Final = min(Max ; Fixe × (1 + taux global)). Exemple (Mat00015, profil modifié) : note 4, −12,2 % du Mid,
// payé plus que 37 % de ses pairs -> 0 %, 5,46 %, 3,90 %.
const pc = v => `${new Intl.NumberFormat('fr-FR', {minimumFractionDigits: 2, maximumFractionDigits: 2}).format(v)} %`;
const puiss = (base, exp) => { const s = document.createElement('span'); s.append(virgule(base, 2), node('sup', String(exp))); return s; };
function renderTaux(p) {
  const t = p.taux, g = t.grille, pr = t.pairs, [wMl, wPairs, wGrille] = t.poids;
  const corps = $('recu-corps');
  $('recu-pairs').textContent = `Pairs retenus : ${p.pairs.scope}, ${p.pairs.count} personne${p.pairs.count > 1 ? 's' : ''}`
    + ` · Note de compétence N-1 : ${g.note}${g.note_defaut ? ' (inconnue : note par défaut)' : ''}`;
  const matrice = (m, dec, central = t.taux_central) => [` → ${virgule(central, 2)} % × `, puiss(t.differenciation, `(${m.note}−${t.note_centrale})`), ' × ', puiss(dec, -m.k)];
  const lignes = [];
  const ml = p.ancres[0];
  lignes.push(ligneRecu('Taux ML', ml.y_cible != null && ml.y_actuel != null
    ? formule('max(0, Ŷ', node('sub', 'cible'), ' − Ŷ', node('sub', 'actuel'), ') / Fixe = ',
        [`max(0, ${mad(ml.y_cible)} − ${mad(ml.y_actuel)}) / ${mad(p.actuel)}`])
    : formule('max(0, Ŷ', node('sub', 'cible'), ' − Ŷ', node('sub', 'actuel'), ') / Fixe = ', [`${mad(t.effet)} / ${mad(p.actuel)}`]), pc(t.ml)));
  if (!t.composantes.includes('grille'))
    lignes.push(ligneRecu('Taux Positionnement', formule(node('span', 'En cours', 'en-cours'), ' pas pris en compte'), '—', 'recu-off'));
  else lignes.push(ligneRecu('Taux Positionnement', formule('compétence × positionnement : Fixe / Mid − 1 = ', [`${mad(p.actuel)} / ${mad(g.mid)} − 1 = ${signe(g.positionnement)} %`],
    `, colonne « ${g.colonne} »`, ...matrice(g, t.deceleration)), pc(g.taux)));
  // En mots courants depuis le 18/12/2026 : la part des pairs payés moins que lui, plutôt que « 37e percentile », et le
  // milieu des pairs (de leur P25 à leur P75) plutôt que « P25 = … · P75 = … ».
  lignes.push(pr ? ligneRecu('Taux Pairs', formule('compétence × payé plus que ', [`${pr.rang} %`],
      ` des pairs (milieu : ${mad(pr.p25)} à ${mad(pr.p75)}), colonne « ${pr.colonne} »`, ...matrice(pr, t.deceleration_pairs, t.taux_central_pairs)), pc(pr.taux))
    : ligneRecu('Taux Pairs', formule(p.ancres[1].detail), '—', 'recu-off'));
  // La grille hors du calcul se range avec les lignes « En cours », après les pairs.
  if (!t.composantes.includes('grille')) [lignes[1], lignes[2]] = [lignes[2], lignes[1]];
  for (const nom of ['Historique dossiers', 'Prétention', 'Situation actuelle'])
    lignes.push(ligneRecu(nom, formule(node('span', 'En cours', 'en-cours'), ' à définir'), '—', 'recu-off'));
  const termes = [['Taux ML', wMl, t.ml], ['Taux Pairs', wPairs, pr ? pr.taux : 0], ['Taux Positionnement', wGrille, g.taux]].filter(x => x[1] > 0);
  const calc = node('div', '', 'recu-calc');
  calc.append(node('p', 'Taux global = ' + termes.map(x => `${pct(x[1])} × ${x[0]}`).join(' + ')));
  const l2 = node('p', '', 'recu-gris');
  l2.append(node('span', '= ' + termes.map(x => `${virgule(x[1], 2)} × ${pc(x[2])}`).join(' + ')
    + ' = ' + termes.map(x => pc(x[1] * x[2])).join(' + ')), node('b', '= ' + pc(t.global_brut)));
  calc.append(l2);
  if (t.global < t.global_brut) calc.append(node('p', `Plafonné à ${pc(t.plafond)}.`, 'recu-bornage'));
  const l4 = node('p', '', 'recu-total'), gauche = node('span', '');
  gauche.append(sous('S', 'Final'), ` = min(Max de la grille ; Fixe × (1 + Taux global)) = min(${mad(p.max)} ; ${mad(p.actuel)} × ${virgule(1 + t.global / 100, 4)})`);
  l4.append(gauche, node('span', '= ' + mad(p.final)));
  calc.append(l4);
  if (p.bornage && !p.bornage.startsWith('taux plafonné')) calc.append(node('p', `Bornage : ${p.bornage}.`, 'recu-bornage' + (p.hors_grille ? ' hors-grille' : '')));
  $('recu-resume').replaceChildren(sous('S', 'Final'), ` = ${mad(p.final)}`);
  corps.replaceChildren(node('p', 'Taux', 'recu-sec'), ...lignes, node('p', 'Calcul', 'recu-sec'), calc);
}
function renderProposition(p) {
  const corps = $('recu-corps');
  if (!p || !p.available) {
    $('recu-pairs').textContent = '';
    $('recu-resume').textContent = '';
    corps.replaceChildren(node('p', p ? p.reason : 'Pas de proposition pour ce profil.', 'predicted-note'));
    return;
  }
  if (p.taux) return renderTaux(p);
  const a = p.alpha, [ml, pairs, grille] = p.ancres;
  $('recu-pairs').textContent = `Pairs retenus : ${p.pairs.scope}, ${p.pairs.count} personne${p.pairs.count > 1 ? 's' : ''}`;
  const lignes = [];
  // α : comme une ligne de calcul (option 1 du 04/12/2026).
  const fAlpha = a.defaut ? formule(`${a.detail}`)
    : a.methode === 'matrice' ? formule('matrice(Compétence N-1 = ', [a.competence], ', Performance N-1 = ', [a.performance], ')')
    : formule(`barème(Compétence N-1 = `, [a.competence], ', Performance N-1 = ', [a.performance], ')');
  lignes.push(ligneRecu('Coefficient α', fAlpha, virgule(a.valeur)));
  // Salaire ML.
  let fMl;
  if (p.actuel != null) {
    const yc = ml.y_cible, ya = ml.y_actuel;
    fMl = formule('Salaire actuel + max(0, Ŷ', node('sub', 'cible'), ' − Ŷ', node('sub', 'actuel'), ') = ',
      [yc != null && ya != null ? `${mad(p.actuel)} + max(0, ${mad(yc)} − ${mad(ya)})` : `${mad(p.actuel)} + 0`]);
  } else fMl = formule('Ŷ = salaire prédit pour le profil');
  lignes.push(ligneRecu('Salaire ML', fMl, mad(ml.valeur)));
  // Salaire Pairs.
  lignes.push(pairs.valeur == null ? ligneRecu('Salaire Pairs', formule(pairs.detail), '—', 'recu-off')
    : ligneRecu('Salaire Pairs', formule('P25 = ', [mad(pairs.p25)], ' · P75 = ', [mad(pairs.p75)], ' → ',
        [`${mad(pairs.p25)} + ${virgule(a.valeur)} × (${mad(pairs.p75)} − ${mad(pairs.p25)})`]), mad(pairs.valeur)));
  // Salaire Grille.
  const haut = p.grille_haut;
  lignes.push(ligneRecu('Salaire Grille', formule('Min = ', [mad(grille.bas)], ` · ${haut} = `, [mad(grille.haut)], ' → ',
    [`${mad(grille.bas)} + ${virgule(a.valeur)} × (${mad(grille.haut)} − ${mad(grille.bas)})`]), mad(grille.valeur)));
  // Trois ancrages à venir (demande du 04/12/2026), chacun sur sa ligne comme le Salaire ML : en cours, sans valeur
  // ni poids, ils ne comptent pas encore dans le calcul.
  for (const nom of ['Historique dossiers', 'Prétention', 'Situation actuelle'])
    lignes.push(ligneRecu(nom, formule(node('span', 'En cours', 'en-cours'), ' à définir'), '—', 'recu-off'));
  // Le calcul.
  const termes = p.ancres.filter(x => x.poids > 0);
  const calc = node('div', '', 'recu-calc');
  const l1 = node('p', ''), t1 = node('span', '');
  t1.append(sous('S', 'Proposition'), ' = ' + termes.map(x => `${pct(x.poids)} × Salaire ${x.cle === 'ml' ? 'ML' : x.nom}`).join(' + '));
  l1.append(t1);
  const l2 = node('p', '= ' + termes.map(x => `${x.poids.toFixed(2).replace('.', ',')} × ${mad(x.valeur)}`).join(' + '), 'recu-gris');
  const l3 = node('p', '', 'recu-gris');
  l3.append(node('span', '= ' + termes.map(x => mad(x.poids * x.valeur)).join(' + ')), node('b', '= ' + mad(p.proposition)));
  // S_Final (demande du 07/12/2026) : une seule ligne, avec les mots courants (salaire actuel, Max de la grille) et
  // non les noms de colonnes, puis les chiffres. Pour un nouveau collaborateur, pas de salaire actuel : seul le Max.
  const l4 = node('p', '', 'recu-total');
  const gauche = node('span', '');
  gauche.append(sous('S', 'Final'), p.actuel != null
    ? ' = max(Salaire actuel ; min(Max de la grille ; S_Proposition))'
      + ` = max(${mad(p.actuel)} ; min(${mad(p.max)} ; ${mad(p.proposition)}))`
    : ` = min(Max de la grille ; S_Proposition) = min(${mad(p.max)} ; ${mad(p.proposition)})`);
  l4.append(gauche, node('span', '= ' + mad(p.final)));
  calc.append(l1, l2, l3, l4);
  if (p.bornage) calc.append(node('p', `Bornage : ${p.bornage}.`, 'recu-bornage' + (p.hors_grille ? ' hors-grille' : '')));
  // Le salaire proposé s'écrit en grand dans la situation cible (option 2 du 04/12/2026), pas ici. Sur la ligne
  // du calcul replié, seulement le résultat.
  $('recu-resume').replaceChildren(sous('S', 'Final'), ` = ${mad(p.final)}`);
  corps.replaceChildren(node('p', 'Ancrages', 'recu-sec'), ...lignes, node('p', 'Calcul', 'recu-sec'), calc);
}
// Le calcul se replie (demande du 10/12/2026) : déplié, il ne tient pas sur un écran 1366 × 768 avec les deux
// situations et la figure. Replié, une ligne avec S_Final ; déplié, le détail prend la place de la figure.
// Le choix reste le même d'un salarié à l'autre, jusqu'au rechargement de la page.
let recuOuvert = false;
function montrerRecu() {
  // La figure ne s'efface que si le calcul est bien affiché (voir .calcul-ouvert dans style.css).
  $('recu-bascule').setAttribute('aria-expanded', String(recuOuvert));
  $('recu-detail').hidden = !recuOuvert;
  $('sim').classList.toggle('calcul-ouvert', recuOuvert);
}
$('recu-bascule').addEventListener('click', () => { recuOuvert = !recuOuvert; montrerRecu(); });
// La situation cible EST la proposition salariale (demande du 04/12/2026) : son salaire brut est le salaire proposé
// (S_Final). propose : ce montant, ou null s'il n'y a pas de proposition (pas de grille, profil incomplet).
let propose = null;
const finalDe = p => p && p.available ? p.final : null;
// La phrase sous le salaire proposé : l'écart avec le salaire actuel, et le bornage s'il a joué.
const noteProposee = p => [p.augmentation != null ? `${signeMad(p.augmentation)} MAD (${signe(p.augmentation_pct)} %) par rapport au salaire actuel.` : '',
  p.taux ? `Taux global : ${virgule(p.taux.global, 2)} %.` : '',
  p.bornage ? `Bornage : ${p.bornage}.` : ''].filter(Boolean).join(' ');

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
  // Un nouveau collaborateur : la prédiction seule, sans proposition ni calcul (demande du 04/12/2026).
  propose = null;
  $('proposition').hidden = true;
  // Les montants n'ont de sens qu'avec un salaire prédit.
  $('tuiles').hidden = r.predicted == null;
  $('verdict').className = 'verdict' + (r.predicted == null ? ' insufficient' : '');
  $('result-profile').textContent = ligneProfil(profile);
  // Le grand chiffre : le salaire prédit.
  $('predicted').textContent = r.predicted == null ? '—' : mad(r.predicted);
  $('predicted-note').textContent = notePredit(r);
  $('flag').hidden = true;
  $('predit-titre').textContent = 'Salaire prédit';
  renderFigure(band, r, r.predicted, null, data.comparables, data.negociation);
  renderReperes(data.comparables, 'Comparables', r.predicted, 'Salaire prédit', data.negociation, band);
  proposerIvFr(data.iv_fr);
  majCible();
}
// Pour un salarié : à gauche la situation actuelle (le fichier). Tant que rien n'est modifié, c'est tout :
// pas de situation cible, pas de figure. Une case du profil modifiée fait apparaître la situation cible à
// droite : le salaire prédit pour ce profil (il devient le brut de la cible), son étiquette s'il est plus bas
// que le salaire actuel, les montants avec le FR et l'IV modifiables, et la figure dessous.
// data : la réponse du modèle (profil modifié), sinon null. message : ce qu'il faut dire à la place du salaire
// prédit quand le profil modifié n'est pas complet. modifiees : le nombre de cases modifiées.
function renderSalarie(data, message, modifiees) {
  const r = data && versCible(data.regression);
  $('empty').hidden = true;
  $('result').hidden = false;
  $('result').classList.remove('stale');
  $('sim').classList.add('deux');
  $('sim').classList.remove('nouveau');
  $('tuiles').hidden = true;
  $('actuelle').hidden = false;
  renderActuelle();
  // La situation cible est la proposition salariale (option 2 du 04/12/2026) : à droite, son brut est le salaire
  // proposé ; le calcul (ancrages, poids, bornage) s'écrit en pleine largeur sous les deux situations, avant la
  // figure. Rien de modifié dans le profil : ni situation cible ni calcul, la situation actuelle seule (demande du
  // 04/12/2026).
  const prop = data ? data.proposition : null;
  propose = modifiees ? finalDe(prop) : null;
  $('verdict').hidden = !modifiees;
  $('sim').classList.toggle('seule', !modifiees);
  $('proposition').hidden = !(modifiees && prop);
  renderProposition(prop);
  montrerRecu();
  $('cible-title').hidden = $('cible-lignes').hidden = false;
  $('cible-title').textContent = 'Situation cible';
  $('bloc-predit').hidden = false;
  $('verdict').className = 'verdict' + (propose != null ? '' : ' insufficient');
  $('result-profile').textContent = ligneProfil(data ? data.profile : salarie.profile);
  $('predit-titre').textContent = 'Salaire proposé';
  $('predicted').textContent = propose != null ? mad(propose) : '—';
  $('predicted-note').textContent = propose != null ? noteProposee(prop) : message || (prop ? prop.reason : r ? noteCible(r) : '');
  $('flag').hidden = true;
  // La figure : la grille et les comparables du profil cible, le salaire proposé (le point) et le salaire actuel (le trait).
  if (data) renderFigure(data.band, r, propose, salarie.salary, data.comparables, data.negociation);
  else renderFigure(salarie.band, null, propose, salarie.salary, salarie.comparables);
  if (data) renderReperes(data.comparables);
  else renderReperes(salarie.comparables);
  if (data) proposerIvFr(data.iv_fr);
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
    grilleCible = salarie.band;
    if (!modifiees) return renderSalarie(null, null, 0);
    if (!form.checkValidity()) return renderSalarie(null, 'Remplir les cases vides du profil pour obtenir un salaire prédit.', modifiees);
  } else if (!form.checkValidity()) {
    return resetResult();
  }
  controller = new AbortController();
  $('result-area').setAttribute('aria-busy', 'true');
  try {
    // Pour un salarié, son matricule part avec le profil : il est retiré de ses propres comparables.
    const corps = Object.fromEntries(new FormData(form).entries());
    if (mode === 'salarie' && salarie) corps.matricule = salarie.matricule;
    const data = await demander('/api/analyze', corps, controller.signal);
    if (requestRevision !== revision) return;
    grilleCible = data.band;
    if (mode === 'nouveau') { predit = data.regression; renderNouveau(data); }
    else { predit = versCible(data.regression); renderSalarie(data, null, modifiees); }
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
  propose = null;
  fermer();
  $('lookup-error').hidden = true;
  $('recherche').disabled = true;
  try {
    const s = await demander('/api/salarie', {matricule});
    // Un métier absent de la grille n'est pas dans la liste : on ne peut pas remplir le formulaire.
    if (!(s.profile.job_family in meta.jobs)) throw new Error(`Pas de grille pour le métier de ce salarié (${s.profile.job_family}).`);
    salarie = s; predit = null; grilleCible = s.band;
    $('profile-panel').hidden = false;
    remplir(s.profile);
    // Le vrai profil est relu dans le formulaire : il est ainsi écrit comme les cases l'écrivent.
    vrai = Object.fromEntries(champs().map(c => [c.name, c.value]));
    $('recherche').value = [s.matricule, s.nom].filter(Boolean).join(' : ');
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
  salarie = vrai = predit = grilleCible = null;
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
    // Les entités, pour les comparables internes.
    $('entite').replaceChildren(new Option('Choisir une entité', ''), ...(meta.entites || []).map(e => new Option(e, e)));
    $('entite').disabled = !(meta.entites || []).length;
    renderModelFields(meta.fields || []);
    for (const label of document.querySelectorAll('.unit-label')) label.textContent = meta.unit;
    $('employees-count').textContent = `${fmt(meta.employees)} salaires`;
    marquer();
  } catch (error) {
    $('form-error').textContent = error.message; $('form-error').hidden = false;
    $('source-note').textContent = 'Références indisponibles. Vérifiez le serveur local.'; $('source-note').hidden = false;
  }
})();
