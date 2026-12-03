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

Ensuite, **modifier une case** (l'ancienneté, la performance, le niveau…) construit la **« Situation cible »**, affichée à côté de la situation actuelle (depuis le 27/11/2026). La case passe en jaune et la valeur actuelle reste écrite dessous. Le bloc de la situation cible donne le salaire prédit pour le nouveau profil, la liste de ce qui change (« Ancienneté : 1 → 8 »), l'écart avec le salaire prédit de la situation actuelle, et le salaire réel par rapport au nouveau salaire prédit. La situation actuelle, elle, ne bouge pas. En bas de la page, la **conclusion** rappelle les deux situations et donne le salaire proposé (voir plus bas). « Revenir à la situation actuelle » remet tout ; « Nouvelle recrue (profil vide) » quitte le salarié.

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
- à droite, la synthèse de chaque ligne : le **compa-ratio** (salaire ÷ Mid) et le **rang parmi les comparables** (P5 à P95, de 5 en 5, calculé avec leurs centiles ; « < P5 » ou « > P95 » au-delà), de l'actuel vers la cible ;
- l'échelle prend tous les montants : un salaire hors de la grille ou des comparables reste visible.

Sans cible (rien de modifié), la figure montre la grille et les comparables du salarié avec son seul salaire actuel. Sous la figure, les comparables retenus, la fourchette de négociation et la place du salaire restent écrits en clair.

### Nouveau collaborateur : la mise en page (depuis le 03/12/2026)

Concept B, retenu le 03/12/2026 parmi trois aperçus : à gauche le salaire prédit puis le détail du package en tableau, une ligne par montant (le FR et l'IV, à saisir, sont surlignés ; le total cash cible annuel conclut sous un trait plein) ; à droite la figure, plus grande. Le package se lit comme le tableau d'un salarié, et tout tient sur un écran.

### Repères internes et package (depuis le 02/12/2026)

Repris des règles de proposition de l'outil de calibrage salarial de la N+2, sans changer le reste de la page :

- **Comparables internes**, sur la deuxième ligne de la figure (voir plus haut) : même entité et même poste en priorité, sinon même entité et même niveau. L'entité est la plus fine du fichier (`Entite_N4`, sinon N3, N2, N1 ; dans le jeu fictif, `Entite_N3`) et se choisit dans le profil (nouvelle case « Entité ») ; le poste est `Code_Poste` (10 caractères, par exemple `AWB0002824`, lu en texte) s'il existe, sinon `Job_Title`, et ne compte que tant que le métier et le niveau ne changent pas. Le salarié n'est jamais son propre comparable. La figure donne leur nombre, le P25, la médiane et le P75 de leurs salaires bruts annuels.
- **Seuil de confidentialité** (`seuil_confidentialite` dans `config/rules.yaml`, 5 en attendant la valeur du métier) : en dessous, les salaires des comparables sont masqués.
- **Fourchette de négociation** (situation cible et nouveau collaborateur) : la partie commune entre la grille cible (Min à Max) et le P25-P75 des comparables. Sans comparables, ou si les deux ne se recoupent pas, elle reste « à arbitrer ».
- **Place du salaire** : pour la situation actuelle, où se trouve le salaire actuel parmi les comparables (sous le P25, entre le P25 et la médiane...) ; pour la cible, si le salaire retenu est dans la fourchette, en dessous ou au-dessus (avec l'écart en %), et s'il sort de la grille cible. Ce sont des repères : ils ne changent pas le salaire.
- **Package** : deux lignes de plus dans les tableaux (deux cartes de plus pour un nouveau collaborateur). Bonus cible annuel = taux du niveau × salaire annuel de référence (brut + FR + IV annuels) ; total cash cible annuel = référence + bonus. Les taux sont dans `input/taux_bonus.xlsx` (colonnes `Niveau`, `Taux`, 0,15 = 15 %). Un niveau sans taux donne « Non disponible », pas 0.

Les deux tables de `input/` (`taux_bonus.xlsx`, taux fictifs de 1 % à 3 %, et `bareme_iv_fr.xlsx`) ont des **valeurs fictives** : à remplacer par les vraies, avec les mêmes colonnes.

- **IV et FR par barème** : un seul barème, par code poste (`bareme_iv_fr.xlsx` : `Code_Poste`, `Intitule`, `IV_Bareme`, `FR_Bareme`, en MAD par mois). Il ne liste que les postes qui ont un barème ; il n'y a pas de barème par niveau. Le FR et l'IV actuels d'un salarié : ceux du fichier s'il a les colonnes `FR_Mensuel` / `IV_Mensuel` remplies, sinon le barème de son code poste, sinon **0** (poste sans barème) ; la situation actuelle écrit d'où ils viennent (« barème du poste », « poste sans barème »). Dans la situation cible, les cases partent de ces montants (0 pour un nouveau collaborateur, dont le poste n'est pas connu) ; quand le poste de la cible est connu et a un barème, ses montants s'écrivent à côté de la case (« barème : 2 000 »). Rien ne se recalcule quand on change une case (règle du 01/12/2026). Le plafond IV + FR et la modération au prorata ne sont pas appliqués : règle à préciser.

Aucun profil saisi n'est enregistré sur le serveur. Les fichiers d'entrée ne sont pas modifiés.

Les couleurs de marque sont regroupées en haut de `static/style.css` (`--brand`, `--brand-soft`, `--brand-dark`) pour être ajustées à la charte officielle.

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

Les montants sont en **kMAD par an**, comme dans les fichiers d'entrée.

Les sources sont chargées au démarrage. **Redémarrer après une modification.**

Le sexe n'est jamais utilisé. Comme dans `src/anomaly_pretraitement.py`, un matricule en double, ou un métier + niveau en double dans la grille ou le marché, garde sa première ligne. Sans grille exploitable pour le métier et le niveau choisis (ou sans marché), il n'y a pas de salaire prédit : la page le dit.

## Portée de cette version

Le modèle apprend une fois, au démarrage, en quelques secondes. La page ne relance ni les règles, ni l'Isolation Forest, et ne calcule pas de score général.

Le salaire prédit est ce que le modèle attend pour un tel profil, d'après les salaires d'aujourd'hui : c'est un **repère de discussion à valider**, pas un salaire optimal démontré. Si les salaires d'aujourd'hui portent des écarts injustifiés, le modèle les a appris avec le reste. Les données du projet doivent être confirmées comme références métier avant un usage opérationnel.

L'application écoute uniquement sur l'ordinateur local. Elle n'est pas un service multi-utilisateur déployé.
