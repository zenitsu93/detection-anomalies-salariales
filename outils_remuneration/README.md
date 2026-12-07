# Les outils de la rémunération, dans un dossier qui marche tout seul

Ce dossier est une capsule : il contient tout ce qu'il faut pour faire les trois parties du projet, plus la régression. On peut le copier seul sur un autre PC, il n'a besoin de rien d'autre.

1. **Explorer les données** : la page d'exploration (`visualisation/`).
2. **Détecter les anomalies** : la détection et son tableau de bord (`detection/`).
3. **Décider d'un salaire** : l'aide à la décision (`decision_support/`).

Et la **régression des salaires** : trois notebooks, qui rassemblent ce qui était dans trois notebooks séparés du projet (`Prediction_Compa_Ratio`, `Regression_Sans_Anomalies`, `Prediction_Par_Cohorte`). Ils travaillent sur **le même tableau** : les mêmes salariés, les mêmes colonnes, les mêmes modèles. Leurs réglages sont écrits une seule fois, dans `reglages.py`.

Tout lit les mêmes données (`input/`) et les mêmes réglages de la détection (`config/rules.yaml`).

Le dossier s'appelait `regression_salaires` jusqu'au 20/11/2026 : il ne contenait alors que la régression.

## Ce qu'il y a dans le dossier

```
outils_remuneration/
├── lancer_interface.bat             double-clic : refait la détection, ouvre l'écran d'accueil et ses trois outils
├── lancer_notebooks.bat             double-clic : ouvre le dossier dans le navigateur, pour lancer les notebooks
├── requirements.txt                 les bibliothèques Python à installer (les deux .bat s'en occupent)
│
├── input/                           LES DONNÉES : employes.xlsx, bands.xlsx, market.xlsx,
│                                    taux_bonus.xlsx, bareme_iv_fr.xlsx (voir « Les fichiers à préparer »)
├── config/rules.yaml                les réglages de la détection (seuils, poids, priorités)
│
├── detection/                       la détection d'anomalies, le tableau de bord et l'écran d'accueil
│                                    (12 fichiers recopiés de src/, sans y toucher)
├── visualisation/                   la page d'exploration des données
├── decision_support/                l'aide à la décision, et le programme qui sert toute l'interface
├── accueil/                         les trois images de l'écran d'accueil
│
├── reglages.py                      TOUS les réglages de la régression, à un seul endroit
├── preparation.py                   fabrique le tableau des salariés (commun aux trois notebooks)
├── modeles.py                       les six modèles (communs aux notebooks 2 et 3)
├── 1_Visualisations.ipynb           avant de prédire : anomalies, valeurs aberrantes, corrélations
├── 2_Prediction.ipynb               les six modèles, les métriques, les graphes, la validation croisée
├── 3_Prediction_Par_Cohorte.ipynb   les mêmes modèles, appris cohorte par cohorte
│
├── accueil.html                     l'écran d'accueil, refait à chaque détection
├── output/                          les résultats de la détection et les tableaux de bord
├── models/                          le modèle de la régression de la détection
└── resultats/                       les fichiers Excel écrits par les notebooks
```

Les quatre derniers n'existent pas dans un dossier tout neuf : ils sont créés au premier lancement.

## Les fichiers à préparer

Cette partie dit quels fichiers déposer dans le dossier `input/`, et ce que doit contenir chaque colonne, pour que la détection des anomalies et l'aide à la décision tournent sur de vraies données.

**Les cinq fichiers**

| Fichier | Une ligne par… | À quoi il sert | Obligatoire ? |
| --- | --- | --- | --- |
| `employes.xlsx` | salarié | tout : la détection, l'exploration, l'aide à la décision | oui |
| `bands.xlsx` | métier + niveau | la grille interne (Min, Mid, Max) de chaque poste | oui |
| `market.xlsx` | métier + niveau | la médiane du marché de chaque poste | oui |
| `taux_bonus.xlsx` | niveau | le bonus cible, dans l'aide à la décision | non : sans lui, le bonus s'affiche « Non disponible » |
| `bareme_iv_fr.xlsx` | code poste | l'IV et le FR prévus par le barème, dans l'aide à la décision | non : sans lui, l'IV et le FR valent 0 quand le fichier des salariés ne les donne pas |

**Les règles communes**

- Les fichiers sont des classeurs Excel (`.xlsx`) aux noms exacts ci-dessus. Seule la première feuille est lue.
- La première ligne donne les noms des colonnes, écrits exactement comme dans les tableaux ci-dessous, majuscules et tirets bas compris. L'ordre des colonnes n'a pas d'importance, et une colonne en plus est simplement ignorée.
- Les montants, âges, anciennetés et notes sont saisis comme des nombres, pas comme du texte (attention aux nombres collés depuis un autre logiciel, qu'Excel cale à gauche).
- **Unités** : le salaire, la grille et le marché sont en **milliers de dirhams par an** (kMAD : `128.73` = 128 730 MAD par an). L'IV et le FR sont en **dirhams par mois** (MAD : `2000` = 2 000 MAD par mois).
- **Les clés qui relient les fichiers** doivent s'écrire de la même façon partout, sinon le lien ne se fait pas :
  - `Job_Family` + `Niveau` relient chaque salarié à sa grille (`bands.xlsx`) et à son marché (`market.xlsx`). Un salarié dont le métier + niveau manque dans la grille reste dans l'analyse, mais sans fourchette ni proposition salariale. Les espaces autour du métier sont retirés, pas les autres différences (`Retail Banking` ≠ `RETAIL BANKING`) ;
  - `Code_Poste` relie chaque salarié au barème de l'IV et du FR ;
  - `Niveau` relie chaque salarié à son taux de bonus.
- En cas de doublon, la première ligne est gardée : même matricule deux fois dans `employes.xlsx`, même métier + niveau deux fois dans la grille ou le marché, même code poste deux fois dans le barème.
- Une information qu'on n'a pas se laisse **vide** : n'écrire ni 0 ni une valeur au hasard. Le projet la signale au lieu d'inventer une valeur.

**Attention** : les fichiers de `input/` qui sont sur GitHub sont fictifs. Le dossier n'est pas protégé : un fichier de vraies données déposé à leur place partirait sur GitHub au prochain commit qui l'inclut. Avec de vraies données, ne jamais commiter `input/`. Pour voir à quoi ressemble un fichier bien rempli, ouvrir les fichiers fictifs fournis avec le projet (ceux qui sont déjà dans `input/`).

### `employes.xlsx` : les salariés

Les colonnes **indispensables** sont en gras : sans elles, la détection s'arrête. Les autres améliorent les résultats ; une colonne absente est laissée de côté (le salaire prédit, par exemple, se calcule alors sans elle).

| Colonne | Ce qu'elle contient | Exemple | Ce qui s'en sert |
| --- | --- | --- | --- |
| **`Matricule`** | identifiant unique du salarié | `Mat00001` | partout : c'est par lui qu'on retrouve un salarié |
| `Nom` | nom de famille | `ALAOUI` | affichage (détection, recherche dans l'aide à la décision) |
| `Prenom` | prénom (sans accent dans le nom de colonne) | `Salma` | affichage, après le nom |
| `Entite_N1` | pôle | `Pole 3` | comparables et pairs de la proposition salariale |
| `Entite_N2` | entité dans le pôle | `P3-E05` | comparables et pairs de la proposition salariale |
| `Entite_N3` | service dans l'entité | `P3-E05-S1` | comparables de l'aide à la décision (l'entité la plus fine fournie est utilisée ; `Entite_N4` est aussi lue si elle existe) |
| **`Job_Family`** | métier, écrit comme dans `bands.xlsx` et `market.xlsx` | `RETAIL BANKING` | lien avec la grille et le marché, groupes de collègues |
| `Job_Title` | intitulé du poste | `Chargé de clientèle` | comparables, quand `Code_Poste` manque |
| `Code_Poste` | code du poste, écrit comme dans `bareme_iv_fr.xlsx` | `AWB0001389` | comparables (même poste), barème de l'IV et du FR |
| **`Niveau`** | niveau du poste, en nombre, écrit comme dans les autres fichiers | `5` | lien avec la grille, le marché et le taux de bonus ; groupes de collègues ; salaire prédit |
| **`Fixe_Annuel_MAD`** | salaire fixe annuel brut, **en kMAD** | `238.34` (= 238 340 MAD) | tout : c'est le salaire analysé |
| `FR_Mensuel` | frais de représentation payés chaque mois, en MAD | `2000` | aide à la décision ; vide = repris du barème du code poste, sinon 0 |
| `IV_Mensuel` | indemnité variable payée chaque mois, en MAD | `3000` | aide à la décision ; vide = repris du barème du code poste, sinon 0 |
| `Age` | âge, en années | `28` | salaire prédit (avec l'ancienneté, il donne l'âge à l'embauche) |
| **`Anciennete`** | ancienneté dans la banque, en années | `8` | groupes de collègues d'ancienneté proche, salaire prédit |
| `Sexe` | `F` ou `M`, exactement | `F` | écarts femmes / hommes |
| `Competence_N1` | note de compétences de l'année précédente, **nombre de 1 à 5** (une virgule est acceptée) | `4` | salaire prédit, coefficient α de la proposition salariale |
| `Performance_N1` | performance de l'année précédente, un de ces cinq libellés exactement : `Très en dessous`, `Proche de l'objectif`, `A l'objectif`, `Supérieur à l'objectif`, `Très au-delà` | `A l'objectif` | salaire prédit, coefficient α ; un autre texte compte comme « inconnue » et il est signalé |
| `Positionnement_9BOX` | positionnement 9-Box, un de ces six libellés : `Hauts Potentiels`, `Talents`, `Performers`, `A repositionner`, `A développer`, `Décisions requises` | `Talents` | affichage ; lu tel quel, jamais recalculé |
| `Hot_job` | tension du métier sur le marché : `0` (faible), `1` ou `2` (forte) ; la même valeur pour tous les salariés d'un même poste | `2` | salaire prédit |
| `Niveau_Etude_Max` | niveau d'études le plus élevé : `BAC MAX` (le bac ou moins), `BAC+1` à `BAC+7` (BAC+6 compte comme BAC+5 ; doctorat et expertise comptable = BAC+7). Un niveau qu'on ne connaît pas s'écrit `NON DETERMINE` ou reste vide | `BAC+5` | salaire prédit, affichage ; vient du notebook de fiabilisation des diplômes |
| `Cat_Ecole_Max` | type de ce diplôme | `DIPLOME D'INGENIEUR` | affichage seulement |

Quelques précisions :

- **Le diplôme** : les noms de colonnes du notebook de fiabilisation des diplômes (`niveau_max`, `categorie_diplome_max`) sont aussi acceptés, quelles que soient les majuscules. Les anciens noms de niveaux sont encore lus : `SECONDAIRE` et `BAC` valent `BAC MAX`, `EXPERTISE COMPTABLE` vaut `BAC+7`. Au lancement, le terminal dit pour combien de salariés le niveau d'études est connu, et liste les textes qu'il n'a pas reconnus.
- **La compétence et la performance dans l'aide à la décision** : une note vide, à 0 ou illisible y compte comme 3 (« Conforme aux attentes » pour la compétence, « A l'objectif » pour la performance) ; la détection, elle, la laisse vide. L'aide à la décision accepte aussi les libellés de compétence (`Très insuffisant`, `Proche des attentes`, `Conforme aux attentes`, `Supérieur aux attentes`, `Exceptionnel`), mais la détection ne lit que des nombres : mieux vaut donner la note.
- Les colonnes `Pays`, `FTE`, `Devise` et `Date_Effet_Paie` peuvent être présentes : elles ne servent à aucun calcul et sont simplement recopiées dans les résultats. Tous les montants doivent être dans la même devise (MAD).

### `bands.xlsx` : la grille interne

| Colonne | Ce qu'elle contient | Exemple |
| --- | --- | --- |
| `Job_Family` | métier, écrit comme dans `employes.xlsx` | `RETAIL BANKING` |
| `Niveau` | niveau, écrit comme dans `employes.xlsx` | `5` |
| `Min` | bas de la grille, en kMAD par an | `313.45` |
| `Mid` | milieu de la grille, en kMAD par an | `467.83` |
| `Max` | haut de la grille, en kMAD par an | `622.21` |

Toutes les colonnes sont indispensables. Il faut `Min` ≤ `Mid` ≤ `Max`. `Pays` et `Devise` peuvent rester : elles ne sont pas lues.

### `market.xlsx` : le marché

| Colonne | Ce qu'elle contient | Exemple |
| --- | --- | --- |
| `Job_Family` | métier, écrit comme dans `employes.xlsx` | `RETAIL BANKING` |
| `Niveau` | niveau, écrit comme dans `employes.xlsx` | `5` |
| `Median` | salaire médian du marché pour ce poste, en kMAD par an | `480.85` |

Toutes les colonnes sont indispensables. `P25`, `P75`, `Pays` et `Devise` peuvent rester : elles ne sont pas lues.

### `taux_bonus.xlsx` : le bonus cible par niveau (facultatif)

| Colonne | Ce qu'elle contient | Exemple |
| --- | --- | --- |
| `Niveau` | niveau, écrit comme dans `employes.xlsx` | `5` |
| `Taux` | taux de bonus cible, **en fraction** : `0.15` pour 15 % (écrire `15` arrête l'interface avec un message, pour éviter un bonus 100 fois trop grand) | `0.15` |

Le bonus cible se calcule sur le salaire annuel de référence (fixe + FR et IV annuels). Un niveau absent de la table n'a pas de bonus (« Non disponible »), ce qui n'est pas pareil que 0 %.

### `bareme_iv_fr.xlsx` : l'IV et le FR par code poste (facultatif)

| Colonne | Ce qu'elle contient | Exemple |
| --- | --- | --- |
| `Code_Poste` | code du poste, écrit comme dans `employes.xlsx` | `AWB0001799` |
| `IV_Bareme` | indemnité variable prévue pour ce poste, en MAD par mois | `3000` |
| `FR_Bareme` | frais de représentation prévus pour ce poste, en MAD par mois | `2000` |

On n'y met que les postes qui ont un barème. Un poste absent n'a ni IV ni FR (0, « non régi par un barème indemnitaire »). Le barème ne sert que si `FR_Mensuel` ou `IV_Mensuel` est vide dans `employes.xlsx` : un montant du fichier des salariés passe toujours avant.

## L'interface : les trois outils

Double-cliquer sur `lancer_interface.bat`. Il installe ce qui manque, refait la détection sur les fichiers de `input/`, puis ouvre l'écran d'accueil dans le navigateur, avec une carte par outil. La première fois, il crée un Python propre au dossier (sous-dossier `.venv`) et installe les bibliothèques : compter quelques minutes.

- **Passer d'un outil à l'autre** : cliquer sur « Repères », en haut à gauche de chaque page. On revient à l'écran d'accueil.
- **Après avoir remplacé les fichiers de `input/`** : cliquer sur « Refaire la détection », en haut du tableau de bord. Le nouveau tableau de bord s'affiche, et l'écran d'accueil et l'aide à la décision passent aussi aux nouveaux fichiers.
- **La fenêtre noire doit rester ouverte** : la fermer arrête l'interface.

Les fichiers Excel de la détection arrivent dans `output/detection/` (`anomalies.xlsx`, `gender_gap.xlsx`), et une copie datée de chacun dans `output/detection/historique/` à chaque détection, pour garder la trace des détections d'avant. Les seuils, les poids et les priorités se règlent dans `config/rules.yaml`.

Les fichiers de `detection/`, `visualisation/`, `decision_support/` et `accueil/` sont des copies de ceux du projet. Dans `detection/`, les commentaires parlent encore de `src/` : c'est le nom de ce dossier dans le projet. Deux fichiers seulement diffèrent du projet, d'une ligne chacun, pour chercher la détection dans `detection/` au lieu de `src/` : `decision_support/app.py` et `decision_support/engine.py`.

## La régression : les trois notebooks

### Dans quel ordre

1. **Les données** : mettre les trois fichiers Excel dans `input/`, à la place de ceux qui y sont (mêmes noms : `employes.xlsx`, `bands.xlsx`, `market.xlsx`). Leurs colonnes sont décrites dans « Les fichiers à préparer », plus haut.
2. **Régler** : ouvrir `reglages.py` et vérifier les anomalies à retirer et les colonnes.
3. **Regarder** : lancer `1_Visualisations`. Il montre qui est retiré, où sont les valeurs aberrantes, et quelles colonnes sont liées au salaire. Si une colonne ne sert à rien, on la met de côté dans `reglages.py` et on relance.
4. **Prédire** : lancer `2_Prediction`. Il lit les mêmes réglages : pas besoin de les recopier.
5. **Par cohorte** (si besoin) : lancer `3_Prediction_Par_Cohorte`. Il est long, parce qu'il refait les six modèles pour chaque façon de former les cohortes.

Les notebooks 2 et 3 n'ont pas besoin que le notebook 1 ait tourné avant : chacun refabrique le tableau lui-même.

### Lancer

Double-cliquer sur `lancer_notebooks.bat`. Il se sert du même Python (`.venv`) que `lancer_interface.bat` : si l'un des deux a déjà tourné, l'autre ouvre tout de suite.

Le dossier s'ouvre dans le navigateur : on clique sur le notebook voulu, puis sur « Run », « Run All Cells ».

Il faut un Python 3.10 à 3.13 sur le PC. Dans VS Code, on ouvre directement le notebook.

## Les réglages (`reglages.py`)

| Réglage | Ce qu'il fait | Au départ |
|---|---|---|
| `DOSSIER` | le dossier des trois fichiers Excel | `'input'` |
| `A_RETIRER` | les priorités de la détection qu'on retire : `Critical`, `Major`, `Minor`, `Info`, ou `Outlier positif` (un salarié sans alerte payé au-dessus du Max de sa grille). `[]` : personne n'est retiré, tous les salariés servent | `['Critical', 'Outlier positif']` |
| `ENLEVER` | `True` : une ligne qui a une valeur aberrante est écartée. `False` : elles restent | `False` |
| `COLONNES_RETRAIT` | les colonnes où l'on cherche les valeurs aberrantes | Compa-Ratio, âge à l'embauche, compétence |
| `COLONNES` | les colonnes que les modèles reçoivent. Un `#` devant une ligne la met de côté | 8 colonnes |
| `BUCKETS_ANCIENNETE`, `BORNES_ANCIENNETE` | l'ancienneté en tranches, en plus | `False` |
| `PROFONDEUR` | la profondeur de l'arbre de décision | `5` |
| `LOG_SALAIRE`, `LOG_COMPA_RATIO` | le salaire et le Compa-Ratio appris en logarithme | `True`, `True` |
| `EN_PLUS_POUR_LE_SALAIRE` | les colonnes données en plus aux modèles du salaire | `['Mid']` |
| `PAQUETS` | le nombre de paquets de la validation croisée | `5` |

`A_RETIRER` et `ENLEVER` ne retirent pas les mêmes salariés :

* une **anomalie** vient de la détection (un salaire trop bas pour le poste, par exemple) ;
* une **valeur aberrante** (outlier) vient seulement de la boîte à moustaches : une valeur très loin des autres dans une colonne.

Les cohortes (`COHORTES`, `TAILLE_MIN`) ne servent qu'au notebook 3 : elles se règlent dedans, à son étape 2.

**Après un changement dans `reglages.py`** : enregistrer le fichier, puis relancer le notebook depuis sa première cellule. Pas besoin de fermer le notebook : sa première cellule relit le fichier.

Pour modifier `reglages.py` sans VS Code : dans la page ouverte par `lancer_notebooks.bat`, cliquer sur `reglages.py`. Il s'ouvre dans le navigateur, on le modifie, puis Ctrl+S.

## Les fichiers écrits

Tous dans `resultats/` :

| Fichier | Écrit par | Contenu |
|---|---|---|
| `anomalies.xlsx` | `1_Visualisations` | le résultat complet de la détection, pour tous les salariés |
| `salaries_retires.xlsx` | `1_Visualisations` | les anomalies retirées, avec ce que la détection dit d'elles |
| `resultats_prediction.xlsx` | `2_Prediction` | les salariés du test, avec le vrai salaire, le salaire prédit et l'erreur de chaque modèle |

## Ce qui est recopié du projet

Les 12 fichiers de `detection/` et `config/rules.yaml` sont des copies exactes de ceux du projet (`src/` et `config/rules.yaml`) : 8 faites le 19/11/2026, puis 4 le 20/11/2026 pour l'interface (le programme principal, les écarts femmes / hommes, le tableau de bord, l'écran d'accueil). `visualisation/`, `decision_support/` et `accueil/` ont été recopiés le 20/11/2026. C'est ce qui permet au dossier de marcher seul.

À savoir : si le projet change, ce dossier ne suit pas tout seul. Il faut recopier les fichiers ici, en gardant les deux lignes de `decision_support/` qui cherchent la détection dans `detection/`.

## Retrouver les chiffres des anciens notebooks du projet

| Pour retrouver | Réglages |
|---|---|
| `Prediction_Compa_Ratio` | `A_RETIRER = []`, et le même `ENLEVER` que dans ce notebook |
| `Regression_Sans_Anomalies` | `A_RETIRER = ['Critical', 'Outlier positif']`, `ENLEVER = False` |
| `Prediction_Par_Cohorte` | les mêmes que ci-dessus, dans `3_Prediction_Par_Cohorte` |

Dans le notebook 3, la ligne « Sans cohorte » des tableaux redonne les chiffres du notebook 2.
