# Aide à la décision salariale

Pour un métier, un niveau et un profil, l'application donne **le salaire prédit par le modèle** et la fourchette où tombent 9 salariés sur 10 qui ont ce profil, placés dans la grille du poste.

Le salaire prédit est son seul résultat. La fourchette et la cible tirées des règles ont été retirées le 17/11/2026, car elles faisaient un deuxième résultat à côté du salaire prédit, et la page montrait trop de chiffres. Du 26/11 au 27/11/2026, la page a aussi donné un salaire proposé et un tableau de repères (le bloc « Conclusion : repères pour décider ») : il a été retiré le 27/11/2026, pour la même raison. Le mode « vérifier un salaire » et le champ Matricule avaient été retirés le 09/11/2026.

![Aperçu de l'application : le salaire prédit, et sa place dans la grille du poste](static/apercu.png)

## Démarrer

Depuis la racine du projet, dans PowerShell :

```powershell
.\.venv\Scripts\python.exe -m decision_support.app
```

Ouvrir **http://127.0.0.1:8791**. Arrêter avec `Ctrl+C`.
Si le port est occupé, ajouter `--port 8766`. Aucune dépendance supplémentaire n'est nécessaire.

L'application sert aussi les autres pages de l'interface, aux mêmes chemins que dans le projet : l'écran d'accueil (`/accueil.html`), l'exploration (`/visualisation/exploration_salaires.html`) et les tableaux de bord (`/output/dashboard/...`). Seules des pages, leurs scripts et leurs images sortent, jamais un fichier Excel. Dans l'aide à la décision, « Repères », en haut à gauche, ramène à l'écran d'accueil.

Le bouton « Refaire la détection » du tableau de bord passe par elle (`POST /api/detection`) : elle relance `src/detect_salary_anomalies.py`, puis relit les fichiers de `input/` pour l'aide à la décision. Il n'y a donc plus besoin de la redémarrer après avoir changé ces fichiers.

Pour ouvrir une de ces pages dès que l'application est prête, ajouter `--ouvrir` suivi de la page. C'est ce que fait `lancer_interface.bat`, à la racine du projet, avec l'écran d'accueil (`--ouvrir accueil.html`) : un double-clic sur ce fichier refait la détection, démarre l'application et ouvre l'écran d'accueil.

## Utilisation

1. Choisir le métier et le niveau (ceux du nouveau poste, pour une promotion).
2. Remplir le profil de la personne : ancienneté, niveau d'études, âge, compétence N-1, performance N-1 et Hot job. C'est ce que lit le modèle, avec les valeurs du fichier des salariés : un choix dans une liste, ou un nombre entre le plus petit et le plus grand du fichier. Tous les champs sont obligatoires : sans l'un d'eux, le modèle ne peut pas prédire.
3. Lire le salaire prédit.

Pour une **nouvelle recrue**, cliquer sur « Nouvelle recrue (profil vide) » et remplir le profil avec ses caractéristiques. À savoir : le modèle lit la compétence et la performance de l'an dernier, qu'une recrue n'a pas. Il faut donc saisir une hypothèse (par exemple « A l'objectif »), et la garder en tête en lisant le résultat.

### Partir d'un salarié (depuis le 23/11/2026)

Au lieu de remplir le profil à la main, taper un **matricule** en haut de la page, puis « Chercher » :

- le bloc **« Ce salarié aujourd'hui »** s'affiche : son salaire réel, sa position dans la grille (salaire ÷ milieu de la grille), sa priorité dans la détection, la recommandation de la détection avec son coût, et les raisons de la détection écrites en clair. Ce bloc ne bouge pas ensuite : c'est le vrai salarié ;
- le **profil** se remplit avec ses informations, sur une ligne ;
- le bloc **« Situation actuelle »** s'affiche : le salaire prédit pour son profil du fichier, avec son salaire réel en face et sur la figure (le trait noir).

Ensuite, **modifier une case** (l'ancienneté, la performance, le niveau…) construit la **« Situation cible »**, à côté de la situation actuelle, qui ne bouge pas. La case passe en jaune et la valeur actuelle reste écrite dessous. Depuis le 03/12/2026, le **salaire cible** d'un salarié part de son salaire actuel et n'ajoute que **l'effet de la modification** : salaire cible = salaire actuel + (salaire prédit par le modèle pour le profil modifié − salaire prédit pour son profil actuel). Exemple : actuel 262 080, le modèle donne 291 780 avec 9 ans d'ancienneté au lieu de 3 et 285 690 pour le profil actuel : effet +6 090, salaire cible 268 170. Pourquoi : le salaire prédit seul mélangeait l'effet de la case modifiée et l'écart qui existait déjà entre le vrai salaire et ce que le modèle prédit pour quelqu'un comme lui. Une case que le modèle ne lit pas (l'entité) n'a pas d'effet : la cible garde le salaire actuel, seuls les comparables changent. Un effet négatif (salaire cible plus bas que l'actuel) ne baisse pas le salaire : le salaire actuel est gardé (« Salaire retenu »), et le salaire cible calculé est écrit barré en rouge avec l'effet. Les montants de la cible (brut, net, net global) se refont à partir de ce salaire annuel de référence, avec le FR et l'IV actuels. « Revenir à l'actuel » remet tout. Pour un nouveau collaborateur, rien ne change : pas de salaire actuel, donc le salaire prédit pour son profil, avec sa fourchette habituelle.

Pourquoi deux blocs : avant, un seul grand chiffre changeait de sens dès qu'une case était modifiée, et on ne savait plus si on lisait le salaire prédit du vrai profil ou celui du profil modifié.

Trois choses à savoir pour bien lire :

- le salaire prédit dit **ce que gagnent les salariés qui ont ce profil**. Ce n'est pas l'augmentation à donner à cette personne si sa situation change ;
- l'effet est donné **pour toutes les cases modifiées ensemble**, pas case par case : les effets ne s'additionnent pas ;
- **la priorité de la détection ne suit pas la simulation**. Elle se calcule en comparant le salarié à ses collègues sur tout le fichier : elle reste celle du vrai profil. Elle est lue dans `output/detection/anomalies.xlsx` ; ce gros fichier se charge en arrière-plan, donc pendant une vingtaine de secondes après le démarrage la page dit que la priorité se charge. Le « salaire attendu » de la détection n'est pas affiché : il vient d'une autre régression et ferait un deuxième chiffre à côté du salaire prédit.

## Lire le résultat

- **Le salaire prédit**, en grand, et dessous sa « fourchette habituelle pour ce profil » : 9 salariés sur 10 qui ont ce profil gagnent entre ces deux montants. Le modèle donne toujours le même salaire prédit pour un même profil : la fourchette dit de combien les vrais salaires s'en écartent d'habitude.
- **Dans la grille du poste** : une seule ligne. La barre grise est la grille, du Min au Max. Le point est le salaire prédit, et la barre dorée autour de lui est sa fourchette. On voit d'un coup d'œil si le salaire prédit est en bas, au milieu ou en haut de la grille, et si sa fourchette en sort.
- **Sous la figure**, une phrase donne les deux autres repères : la médiane du marché, et la médiane des collègues comparables, avec leur nombre et le groupe retenu.

### La figure : grille et comparables dans le même langage (depuis le 03/12/2026)

Sous les situations, la figure a deux lignes sur **la même échelle en MAD** (concept A retenu le 03/12/2026, parmi trois aperçus) :

- **Grille du poste** : la zone de référence du Min au Max (gris), le **Mid** en trait fin, et la **fourchette habituelle du profil** en moustaches dorées autour du salaire cible ;
- **Comparables** : la zone de référence du P25 au P75 (gris), la **médiane** en trait fin, la **fourchette de négociation** en cadre doré, et leur nombre ;
- le **salaire cible** est un point et le **salaire actuel** un trait, sur les deux lignes, reliés par un pointillé ; leurs montants sont écrits en haut ;
- à droite, la synthèse de chaque ligne : l'**écart VR**, l'écart au Mid en pourcentage (salaire ÷ Mid − 1, soit le compa-ratio moins 1 : « −12 % » = 12 % sous le milieu de la grille) et le **rang parmi les comparables** (P5 à P95, de 5 en 5, calculé avec leurs centiles ; « < P5 » ou « > P95 » au-delà), de l'actuel vers la cible ;
- les montants des repères s'écrivent en gras, leur nom (MIN, P75...) en petit et discret ;
- l'échelle prend tous les montants : un salaire hors de la grille ou des comparables reste visible.

Sans cible (rien de modifié), la figure montre la grille et les comparables du salarié avec son seul salaire actuel. Sous la figure, les comparables retenus, la fourchette de négociation et la place du salaire restent écrits en clair.

**Tenir sur un écran 1366 × 768** (depuis le 10/12/2026) : entre les deux situations et la figure, le calcul du salaire proposé (ancrages, formule, bornage) est **replié** sur une ligne, « Comment le salaire proposé est calculé », avec son résultat S_Final à droite. Un clic le déplie **à la place de la figure** ; un autre clic revient à la figure. Déplié, il ne tient pas sur un petit écran : la page défile alors. Sur un petit écran, les marges, les lignes des tableaux et les pistes de la figure se resserrent un peu ; sur un écran plus haut, elles reprennent leur taille.

### Nouveau collaborateur : la mise en page (depuis le 03/12/2026)

Concept B, retenu le 03/12/2026 parmi trois aperçus : à gauche le salaire prédit puis le détail des montants en tableau, une ligne par montant (le FR et l'IV annuels, à saisir, sont surlignés) ; à droite la figure, plus grande. Le package se lit comme le tableau d'un salarié, et tout tient sur un écran.

### Repères internes et package (depuis le 02/12/2026)

Repris des règles de proposition de l'outil de calibrage salarial de la N+2, sans changer le reste de la page :

- **Comparables internes**, sur la deuxième ligne de la figure (voir plus haut) : même entité et même poste en priorité, sinon même entité et même niveau. L'entité est la plus fine du fichier (`Entite_N4`, sinon N3, N2, N1 ; dans le jeu fictif, `Entite_N3`) et se choisit dans le profil (nouvelle case « Entité ») ; le poste est `Code_Poste` (10 caractères, par exemple `AWB0002824`, lu en texte) s'il existe, sinon `Job_Title`, et ne compte que tant que le métier et le niveau ne changent pas. Le salarié n'est jamais son propre comparable. La figure donne leur nombre, le P25, la médiane et le P75 de leurs salaires bruts annuels, et la fourchette de négociation (la mini-figure du 03/12/2026 est remplacée par la figure à deux lignes le même jour).
- **Pas de seuil de confidentialité** (retiré le 03/12/2026, pas utile pour l'instant) : les P25, médiane et P75 s'affichent quel que soit le nombre de comparables, toujours écrit à côté. Le même poste passe avant le même niveau dès qu'il compte une autre personne. Avec une seule personne, les trois valent son salaire : le nombre écrit à côté le montre. Personne dans l'entité pour ce poste ni ce niveau : la page le dit, et la fourchette de négociation reste à arbitrer.
- **Fourchette de négociation** (situation cible et nouveau collaborateur) : la partie commune entre la grille cible (Min à Max) et le P25-P75 des comparables. Sans comparables, ou si les deux ne se recoupent pas, elle reste « à arbitrer ».
- **Place du salaire** : pour la situation actuelle, où se trouve le salaire actuel parmi les comparables (sous le P25, entre le P25 et la médiane...) ; pour la cible, si le salaire retenu est dans la fourchette, en dessous ou au-dessus (avec l'écart en %), et s'il sort de la grille cible. Ce sont des repères : ils ne changent pas le salaire.
- **Montants** (depuis le 16/12/2026) : le salaire du fichier (`Fixe_Annuel_MAD`) est le **salaire annuel de référence** (SAR), et non le brut ; le salaire prédit et le salaire proposé le sont donc aussi. Le grand chiffre en haut est ce salaire annuel de référence. Le tableau (les cartes pour un nouveau collaborateur) donne, dans l'ordre : le salaire annuel de référence, le FR annuel, l'IV annuel, puis le **salaire annuel de base (brut)** = référence − FR annuel − IV annuel, celui que le simulateur de paie attend, et ce que le simulateur en tire (cotisations, IR, net mensuel global, salaire social annuel estimé). Exemple : référence 444 314, FR 24 000, IV 36 000 → brut 384 314, net global 25 560. Un FR et un IV plus grands que la référence sont refusés (le brut serait nul ou négatif). Le bonus cible et le total cash ne s'affichent plus ; leur taux reste lu dans `input/taux_bonus.xlsx` (colonnes `Niveau`, `Taux`, 0,15 = 15 %).

Les deux tables de `input/` (`taux_bonus.xlsx`, taux fictifs de 1 % à 3 %, et `bareme_iv_fr.xlsx`) ont des **valeurs fictives** : à remplacer par les vraies, avec les mêmes colonnes.

- **IV et FR par barème** : un seul barème, par code poste (`bareme_iv_fr.xlsx` : `Code_Poste`, `IV_Bareme`, `FR_Bareme`, en MAD par mois). Il ne liste que les postes qui ont un barème ; il n'y a pas de barème par niveau. Le FR et l'IV actuels d'un salarié : ceux du fichier s'il a les colonnes `FR_Mensuel` / `IV_Mensuel` remplies, sinon le barème de son code poste, sinon **0**, avec « non régi par un barème indemnitaire » ; la situation actuelle écrit d'où ils viennent (« barème du poste » ou « non régi par un barème indemnitaire »). Dans la situation cible, les cases (en annuel) partent de ces montants (0 pour un nouveau collaborateur, dont le poste n'est pas connu) ; tant que le salarié garde son métier et son niveau, son code poste est cherché dans le barème et la cible écrit à côté de la case « barème : 24 000 » (le mensuel × 12) ou « non régi par un barème indemnitaire ». Si le métier ou le niveau change, le poste n'est plus connu : rien n'est écrit. Rien ne se recalcule quand on change une case (règle du 01/12/2026). Le plafond IV + FR et la modération au prorata ne sont pas appliqués : règle à préciser.

Aucun profil saisi n'est enregistré sur le serveur. Les fichiers d'entrée ne sont pas modifiés.

Les couleurs de marque sont regroupées en haut de `static/style.css` (`--brand`, `--brand-soft`, `--brand-dark`) pour être ajustées à la charte officielle.

### Le vrai calcul de paie et l'avant / après (depuis le 09/12/2026)

Le net n'est plus « brut × 0,64 » : il vient du **simulateur de paie Excel** (« Simulateur de Salaire V2 »), refait en Python dans `decision_support/paie.py`. Les montants de la situation actuelle et de la situation cible gagnent trois lignes : **cotisations salariales mensuelles**, **IR mensuel** et **salaire social annuel estimé** (le coût employeur : brut + FR + IV + charges patronales, nom de la ligne de l'Excel). Depuis le 16/12/2026, un clic sur « Cotisations salariales mensuelles » déplie leur détail, sous les noms de la fiche `Simulateur_Indiv` : Retenue CNSS, Retenue Mutuelle, Retenue Assurances, Cotisation C.I.M.R., Retraite complémentaire et Fonds de solidarité (cases C16 à C21 de l'Excel). Le détail s'ouvre dans les deux situations à la fois ; dans la cible, il suit le FR et l'IV tapés, et une retenue qui change passe en jaune.

- **Les taux restent dans l'Excel.** Déposer le simulateur dans `input/` sous le nom donné par `config/paie.yaml` (`Simulateur_de_Salaire_V2.xlsm`). L'application lit ses onglets `Param_Social`, `Param_IR` et `Param_FraisPro` au démarrage : quand la loi change, on modifie l'Excel, puis on redémarre. Le fichier n'est jamais envoyé sur GitHub (`.gitignore`). Sans lui, la page garde l'ancien calcul provisoire et les trois nouvelles lignes disent « Non disponible ».
- **Ce que le calcul suppose** (`config/paie.yaml`, `profil_defaut`) : titulaire, non étranger, non exonéré d'IR, année 2026. L'âge est celui du salarié (ou celui saisi dans le profil) : il compte pour la retraite complémentaire (1 % à partir de 40 ans en dessous de la classe 7).
- **Le grade** (depuis le 10/12/2026) : colonne `Grade` du fichier des salariés, à part du niveau, et case « Grade » du profil, modifiable. Depuis le 16/12/2026, le grade est une donnée lue telle quelle : il ne suit plus le niveau (changer le niveau ne le change pas). 4 chiffres, la classe puis l'échelon (`0602` = classe 6, échelon 02 ; `602` est relu `0602`). Le calcul en tire la classe, qui choisit la retraite complémentaire (plus forte à partir de la classe 7, avec un supplément dès la classe 8) ; l'échelon est lu mais ne change rien, comme dans l'Excel. Grade vide : la classe de `profil_defaut` (6). Grade illisible tapé dans la case : la page le dit sous la situation cible.
- **L'exonération d'IR** (depuis le 16/12/2026) : colonne `Exo_IR` du fichier des salariés (`O` ou `N`, comme la case C13 « Exo IR » de l'Excel) et case « Exonération IR » du profil, modifiable. `O` : l'IR mensuel vaut 0, le net monte d'autant ; les cotisations ne changent pas. Vide : non (réglage `exo_ir` de `config/paie.yaml`). Dans les fichiers d'exemple, `O` pour un premier emploi supposé (35 ans au plus et moins de 3 ans d'ancienneté), une hypothèse du jeu fictif.
- **Le FR et l'IV tapés s'ajoutent** (décision du 16/12/2026) : au départ, le brut de la cible = salaire proposé − FR et IV du salarié (le salaire proposé est une référence, qui les contient déjà). Ensuite, un FR ou un IV modifié s'ajoute : le brut ne bouge pas et la référence suit, comme dans le simulateur Excel quand on change la case C4 ou C5. Pourquoi : une indemnité se verse en plus du salaire de base, on ne baisse pas le salaire de base pour la payer. Exemple : référence 151 961 sans FR ni IV → brut 151 961 ; IV passé à 1 000 par mois → brut 151 961, référence 163 961, net global + 1 000. Une référence au-dessus du Max de la grille est signalée sous le tableau. Une case vidée reprend le montant de départ.
- **Avant / après** (concept A, retenu le 09/12/2026 parmi trois maquettes) : un FR ou un IV changé et pas encore gardé montre, sur chaque ligne touchée, l'ancien montant barré, l'écart et le nouveau ; la case porte « modifié ». Une barre sous le tableau propose **Revenir à avant** (les cases reprennent la version gardée) ou **Garder ce changement** (la version tapée devient la référence).
- **Vérifier que Python et Excel donnent la même chose** : `python tests/test_paie.py` (exemple de la fiche Excel : brut 200 000, FR 2 000, IV 1 000, 39 ans → net 12 439,05, net global 15 439,05, coût employeur 294 544,11). Le test est sauté si l'Excel n'est pas dans `input/`.

## Références utilisées

- `input/bands.xlsx` : ligne exacte **métier + niveau**. Les grilles de métiers différents ne sont jamais mélangées.
- `input/market.xlsx` : médiane du même métier et niveau. Le fichier peut être absent.
- `input/employes.xlsx` : les collègues, choisis comme dans `src/anomaly_cohortes.py` : même niveau + même métier + même tranche d'ancienneté, sinon même niveau + même métier, sinon même niveau seul (tous métiers). Le premier groupe qui compte au moins `cohort_min_size` collègues est retenu.
- `config/rules.yaml` : l'effectif minimal d'un groupe de collègues (`cohort_min_size`) et les groupes à essayer (`cohort_widening_steps`). Depuis le 26/11/2026, les seuils des règles (`compa_ratio_low`, `market_low`, `min_salary_by_niveau`, `ml_signal_z`) servent de planchers au salaire proposé.
- Le modèle du salaire prédit, appris au démarrage. Depuis le 24/11/2026, il est écrit une seule fois, dans `src/anomaly_signal_regression.py` (`entrainer_m5`), et la détection lit le même. Depuis le 17/11/2026, sa façon de faire est celle du modèle M5 du notebook `notebooks/Prediction_Compa_Ratio.ipynb` (du 16/11 au 17/11, c'était M6, qui apprenait le Compa-Ratio) :
  - il apprend le **salaire**, en logarithme : un écart se lit alors en pourcentage, et les très hauts salaires pèsent moins. Salaire prédit = exponentielle du log prédit ;
  - avec un **gradient boosting** : des centaines de petits arbres qui se corrigent l'un l'autre, pour suivre des effets qui ne sont pas en ligne droite ;
  - il lit les colonnes du notebook (liste `COLONNES_M5`, dans `src/anomaly_signal_regression.py`) : le niveau, le niveau d'études (en rang), l'âge à l'embauche (âge − ancienneté), l'ancienneté, la compétence N-1, la performance N-1 (en rang), le Hot job et le ratio grille / marché. Il reçoit en plus le Mid de la grille, en logarithme : c'est par lui qu'il connaît la grille du poste. Il ne lit plus le métier, le 9Box ni la catégorie d'école, et toujours ni le sexe, ni le pôle ;
  - le niveau d'études « non déterminé », depuis le 25/11/2026 : quand le niveau d'études est « non déterminé », rien n'est mis à sa place (liste `VIDE_ACCEPTE`, dans `src/anomaly_signal_regression.py`). Avant, il prenait le niveau du milieu des salariés, ce qui revenait à inventer une information. Le modèle prédit alors le salaire sans le niveau d'études, et c'est signalé : une phrase dans le terminal de la détection, et une phrase sous le salaire prédit sur la page. La règle du 24/11 (« le salaire prédit ne baisse jamais quand le niveau d'études monte »), qui servait à corriger ce cas, est retirée. Dans les notebooks de régression non plus, rien n'est mis à sa place ; mais ces salariés y sortent du tableau, parce que la régression en ligne droite ne sait pas lire une case vide et que les six modèles sont jugés sur les mêmes salariés ;
  - la performance N-1 inconnue, depuis le 25/11/2026 aussi : même chose que pour le niveau d'études. Une case vide, ou un libellé qui n'est pas un des cinq prévus, ne prend plus le rang du milieu : rien n'est mis à sa place (même liste `VIDE_ACCEPTE`). Le modèle prédit le salaire sans la performance, et c'est signalé aux deux mêmes endroits. Dans les notebooks de régression, ces salariés sortent du tableau, comme ceux dont le niveau d'études est non déterminé ;
  - la fourchette « 9 salariés sur 10 » : chaque salarié est prédit par un modèle qui ne l'a pas vu, et on garde les erreurs entre les 5 % les plus basses et les 5 % les plus hautes.

  Depuis le 24/11/2026, la détection calcule son salaire attendu avec ce même modèle. Il reste un petit écart entre les deux chiffres, et c'est voulu : pour la détection, chaque salarié est prédit par un modèle qui ne l'a pas vu (sinon un salaire anormal tirerait le modèle vers lui et se cacherait) ; cette page interroge le modèle appris sur tous les salariés. Et un salarié peut être sous la fourchette de cette page tout en restant « Info » : l'écart au salaire attendu ne compte que pour 30 % du score de la détection (`ml_weight`), les règles pour 70 %.

Les montants sont en **MAD par an**, comme dans les fichiers d'entrée.

Les sources sont chargées au démarrage. **Redémarrer après une modification.**

Le sexe n'est jamais utilisé. Comme dans `src/anomaly_pretraitement.py`, un matricule en double, ou un métier + niveau en double dans la grille ou le marché, garde sa première ligne. Sans grille exploitable pour le métier et le niveau choisis (ou sans marché), il n'y a pas de salaire prédit : la page le dit.

## Portée de cette version

Le modèle apprend une fois, au démarrage, en quelques secondes. La page ne relance ni les règles, ni l'Isolation Forest, et ne calcule pas de score général.

Le salaire prédit est ce que le modèle attend pour un tel profil, d'après les salaires d'aujourd'hui : c'est un **repère de discussion à valider**, pas un salaire optimal démontré. Si les salaires d'aujourd'hui portent des écarts injustifiés, le modèle les a appris avec le reste. Les données du projet doivent être confirmées comme références métier avant un usage opérationnel.

L'application écoute uniquement sur l'ordinateur local. Elle n'est pas un service multi-utilisateur déployé.

### Taper un salaire net global (depuis le 09/12/2026)

La ligne « Salaire net mensuel global » (net + FR + IV mensuels) de la situation cible est une case. On y tape un net global, et le brut annuel se recalcule pour le donner (la référence = ce brut + FR et IV annuels), avec le FR et l'IV de la cible (`paie.net_vers_brut`, la même recherche que la macro « Brut depuis net » du simulateur). La ligne « Salaire net mensuel » n'est plus affichée : le net global suffit. Le changement passe par le même avant / après : « Revenir à avant » ou « Garder ce changement ». Depuis le 17/12/2026, l'écart du net mensuel global avec la situation actuelle s'écrit en MAD (l'augmentation du net, par exemple « +5 005 MAD »), et non plus en pourcentage. Un net global gardé reste imposé (« imposé, la référence suit ») tant que la case n'est pas vidée : changer le FR ou l'IV fait alors bouger le brut, pour garder ce net.

Depuis le 16/12/2026, la ligne « Salaire annuel de base (brut) » de la situation cible est aussi une case. On y tape un brut annuel, et toute la simulation repart de lui avec le FR et l'IV en place : la référence devient brut + FR + IV annuels, puis les cotisations (et leur détail), l'IR, le net global et le salaire social se recalculent, comme dans le simulateur Excel quand on change la case C3. Même avant / après que pour le FR, l'IV et le net. Un brut gardé reste imposé (« imposé, la référence suit ») tant que la case n'est pas vidée : changer le FR ou l'IV garde alors ce brut et fait bouger la référence. Taper un brut libère le net imposé, et l'inverse. Exemple : brut 250 000, FR 24 000, IV 36 000 → référence 310 000 ; puis FR 36 000 → référence 322 000, brut toujours 250 000.
