# Simulation de rémunération inspirée d'Attijariwafa bank

Recherche effectuée le **16 novembre 2026**. Tous les profils, salaires individuels, grilles et décisions sont fictifs. Aucun fichier RH, aucune donnée personnelle réelle et aucune donnée issue d'une fuite ne sont utilisés.

## Fichiers à utiliser

| Fichier | Contenu |
|---|---|
| `employes.xlsx` | 8 517 personnes fictives : une base de 8 317 profils et 200 cas pédagogiques supplémentaires. |
| `bands.xlsx` | 91 bandes : les 13 familles du projet × 7 niveaux, avec Min, Mid, Max. |
| `market.xlsx` | 91 références de marché **estimées**, avec P25, Median, P75. |
| `cas_remuneration.xlsx` | 200 décisions proposées, leurs comparaisons aux pairs, leur coût et 1 000 observations historiques simulées de 2022 à 2026. |

La première feuille des trois entrées conserve les noms de colonnes attendus par `src/anomaly_pretraitement.py`, avec les en-têtes dès la première ligne. Les cas sont aussi présents dans `employes.xlsx`. Leur explication est uniquement dans le quatrième fichier pour éviter de donner les scénarios au modèle.

**Unité à respecter : tous les montants des trois entrées sont en milliers de MAD annuels bruts fixes (kMAD/an).** Par convention historique du projet, `Fixe_Annuel_MAD` porte un nom trompeur. Une valeur de 120 signifie 120 000 MAD/an, soit 10 000 MAD/mois sur une base de 12 mois. `Devise=MAD` désigne la monnaie, pas l'échelle. Ni variable, ni avantages, ni charges patronales ne sont inclus. Le nombre de mensualités effectivement payé par AWB n'est pas supposé connu.

## Sources et limites de ce qu'elles établissent

### S1 — Attijariwafa bank, Rapport ESG 2024, page imprimée 73

[Rapport officiel](https://www.attijariwafabank.com/sites/default/files/2025-12/Rapport%20ESG%202025_0.pdf). Attention : le nom du fichier contient « 2025 », mais la couverture et les tableaux indiquent bien l'exercice **2024**.

Le tableau « Périmètre Banque au Maroc » indique 8 317 collaborateurs et 44,6 % de femmes. Les parts d'âge publiées sont 44,8 %, 50,3 % et 4,9 %. Les parts d'ancienneté sont 26,9 % sous 5 ans, 25,3 % entre 5 et 12 ans, et 47,8 % au-delà. Les parts de cadres, non-cadres et dirigeants sont respectivement 62,3 %, 37,3 % et 0,4 %.

Ces marges calibrent uniquement les **8 317 profils de base**. Elles ne constituent ni un fichier individuel, ni une estimation des effectifs réels en novembre 2026. Les 200 cas ajoutés modifient volontairement les proportions finales. Le tableau source laisse ambiguë la catégorie d'âge 35 ans (« moins de 35 », puis « entre 36 et 55 »). La simulation classe 35 ans dans le groupe central pour couvrir tous les âges. Les marges arrondies ne déterminent pas les distributions conjointes.

### S2 — Xpertize Africa, 2 juillet 2026

[Salaires des cadres dans la banque au Maroc](https://xpertize.africa/fr/articles/2026-07-02-salaire-cadre-secteur-bancaire-maroc).

Repères indicatifs d'un cabinet de recrutement, pour des établissements de premier rang à Casablanca, annoncés en **brut mensuel fixe hors variable**. Quelques ancrages retenus : direction d'agence 20–35 kMAD/mois ; direction régionale 45–70 ; contrôle de gestion senior 25–40 ; analyste risque senior 22–38 ; responsable conformité 35–60 ; chef de projet IT senior 25–42. Le milieu arithmétique d'une fourchette sert d'ancrage de simulation, **pas de médiane statistique observée**.

La publication ne fournit ni microdonnées, ni taille d'échantillon, ni percentiles par grade AWB. Les autres niveaux, les familles non couvertes et les quartiles sont donc des hypothèses. La portée Casablanca/cadres ne valide pas directement les fonctions débutantes ou les autres villes.

### S3 — Michael Page Africa, étude de rémunérations Maroc 2019

[Étude originale](https://www.michaelpageafrica.com/sites/michaelpageafrica.com/files/michaelpage_2019_morocco_salary_survey.pdf).

Source historique utile pour recouper la distinction banque de réseau, fonctions support et activités de marché. Les tableaux indiquent du **net mensuel**, contrairement à S2. Aucune conversion arbitraire net/brut et aucune reprise de ces montants comme salaires bruts 2026 n'ont été effectuées. Cette source est un contrôle de contexte, pas un calibrage numérique.

### S4 — Sources institutionnelles sur les activités

[Activités et marques](https://www.attijariwafabank.com/fr/notre-groupe-bancaire/activite-et-marques-du-groupe), [carrières](https://www.attijariwafabank.com/fr/emploi-carrieres), [conformité](https://www.attijariwafabank.com/fr/conformite).

Elles étayent l'existence des métiers de banque de détail, de financement, des fonctions de contrôle et des besoins de compétences. Elles ne donnent pas les effectifs ou salaires par métier. Les 13 familles réutilisent la nomenclature du projet. L'organigramme et les intitulés générés sont simplifiés et ne prétendent pas reproduire l'organisation officielle. La BFI, la banque privée et les filiales ne sont pas modélisées comme populations autonomes.

## Construction des données

### Population et profils

Graine aléatoire fixe : `20261116`. La base utilise les marges démographiques S1, sans reprendre la population du groupe international. Les effectifs par métier sont hypothétiques : 68 % réseau commercial, 7,5 % IT, 5 % finance, 4,5 % risques, 2,5 % conformité, le reste réparti entre fonctions spécialisées et supports. Les valeurs exactes produites sont dans `bilan_generation.json`.

Les niveaux vont de **1, responsabilité la plus élevée, à 7, niveau d'entrée**. Les proportions retenues sont 0,4 %, 2,1 %, 5,5 %, 15 %, 39,7 %, 20 %, 17,3 %. L'association niveaux 2–5/cadres et 6–7/non-cadres est une convention de simulation et non une classification AWB. Le niveau est tiré selon un score combinant âge, ancienneté, métier et variation individuelle, avec des âges minimaux pour les fonctions supérieures.

Âges simulés entre 23 et 60 ans. Ancienneté cohérente avec une entrée dans l'entreprise à au moins 20 ans, mais sans prétendre reconstruire les dates de diplôme. Un diplôme peut avoir été obtenu en formation continue. Les diplômes sont BAC+2, BAC+3 ou BAC+5, distribués selon le niveau du poste et le métier. Les catégories de diplôme sont des types de formation, sans classement réel d'écoles. Tous les FTE valent 1. Les entités géographiques, la compétence et la performance sont des hypothèses.

La compétence suit une distribution centrée à 3,35/5. La performance est liée partiellement à la compétence, avec 4 %, 13 %, 55 %, 23 % et 5 % dans les cinq catégories du projet. Le 9-Box applique la fonction existante `positionnement_9box` sans lui attribuer une origine publique AWB. `Hot_job` varie de 0 à 2, reste identique par poste et reflète une hypothèse de tension par famille. Ces variables ne sont pas calibrées sur des évaluations réelles.

### Marché et bandes

Les 91 ancrages sont explicitement regroupés dans `generation/generer_donnees.py`, variable `PARAMS`. Ils sont exprimés en kMAD bruts mensuels puis multipliés par 12. Les six repères S2 ci-dessus servent à guider certains niveaux. Les niveaux voisins sont interpolés et les extrêmes extrapolés de manière discrétionnaire. Les incertitudes sont plus élevées pour les dirigeants, débutants, DATA et les fonctions support peu documentées.

Les quartiles synthétiques sont construits autour de la médiane supposée : ±24 % aux niveaux 1–3 et ±19 % aux niveaux 4–7. **Une borne de fourchette publiée n'est pas assimilée à P25 ou P75.** Les quartiles du fichier sont des paramètres d'un marché fictif, pas les résultats d'une enquête.

Le Mid interne est la médiane de marché supposée multipliée par un positionnement propre à la famille et un écart de cellule entre −1,5 % et +1,5 %. Les positionnements vont de 0,94 pour DATA à 1,02 pour le réseau et les fonctions transverses. Les bandes vont de Mid ±25 % aux niveaux 1–3 et Mid ±22 % aux niveaux 4–7. Ces choix ne sont pas les grilles d'Attijariwafa bank.

### Salaire de base simulé

Le fixe est le Mid multiplié par un facteur log-normal. Le logarithme de ce facteur combine : −0,035 ; un effet d'ancienneté borné `0,10 × tanh((ancienneté−9)/10)` ; 0,035 par catégorie de performance au-dessus/au-dessous de la catégorie centrale ; 0,035 par point de compétence au-dessus/au-dessous de 3,35 ; 0,022 pour BAC+5 ; 0,018 par unité de Hot_job ; et un bruit d'écart-type 0,075.

Ces coefficients sont des hypothèses de simulation. Ils ne mesurent ni le rendement réel des diplômes, ni une politique de rémunération AWB. Le salaire n'est pas forcé dans la bande : quelques écarts naturels subsistent. Le sexe n'entre pas dans la formule salariale. Des écarts agrégés peuvent néanmoins résulter de la composition et des tirages. Aucun objectif de masse salariale comptable n'est utilisé : charges de personnel et fixe individuel ne sont pas des mesures interchangeables.

## Les 200 cas d'analyse rémunération

20 cas par scénario, avec identifiants `SYN-CAS-0001` à `SYN-CAS-0200`.

| Scénario | Positionnement actuel indicatif | Proposition illustrée |
|---|---|---|
| SOUS_MIN | 68 % du Mid | Revenir au minimum de la grille. |
| MARCHE | 86 % du Mid, métier en tension | Rapprocher du marché sans dépasser le Max. |
| PROMOTION | 75 % du nouveau Mid | Compléter une promotion de 2024 insuffisamment accompagnée. |
| PAIRS_BAS | 84 % du Mid, profil expérimenté | Rapprocher de la référence des pairs, plafonnée au Max. |
| RETENTION | 120 % du Mid | Maintenir un positionnement haut motivé par l'expertise. |
| HORS_MAX | 134 % du Mid | Maintenir le fixe, revoir la classification et les progressions futures. |
| ENTREE | 80 % du Mid après mobilité | Progression de 7 % au maximum, plafonnée à 90 % du Mid. |
| PERFORMANCE | 109 % du Mid | Viser 116 % du Mid dans la limite du Max. |
| HAUT_PERF_FAIBLE | 120 % du Mid | Maintien du fixe, accompagnement, hausse individuelle différée. |
| MOBILITE | 96 % du Mid | Maintien pendant l'intégration dans le nouveau poste. |

Un aléa de ±2 % du positionnement est appliqué. Les cas s'inspirent d'archétypes de la base, avec nouveaux identifiants et nouveaux salaires. Ce ne sont pas des exemples indépendants d'une enquête et leur taux de 200/8 517 n'est pas un taux d'anomalies réel.

Les références de pairs excluent les 200 cas. Le groupe utilise métier + niveau + tranche d'ancienneté, avec au moins 15 personnes. Sinon : métier + niveau, puis niveau seul en comparant les CompaRatios et en remettant leur médiane à l'échelle du Mid du cas. Le nombre de pairs, le critère et l'écart sont visibles. Cette comparaison descriptive ne contrôle pas intégralement la compétence, la performance ou le poste précis. Elle ne suffit donc pas à établir une injustice.

Les propositions de 2026 ne sont **pas appliquées** au salaire d'entrée. Leur coût est la différence de fixe annuel, sans charges ni effet de calendrier. Tous les scénarios maintiennent ou augmentent le fixe. Un positionnement « plus bas » est relatif à la grille ou aux pairs ; il ne signifie pas une baisse automatique du salaire. Les décisions proposées demanderaient des faits et des arbitrages supplémentaires dans une situation réelle.

### Parcours 2022–2026

L'historique comprend cinq points par cas. Les grilles et marchés antérieurs sont reconstitués avec une évolution nominale supposée de 2,5 % par an. Ce taux n'est ni une hausse AWB observée ni une mesure de l'inflation. La trajectoire du fixe est calculée à rebours du salaire actuel, avec des progressions annuelles fictives et un événement en 2024 : promotion, rétention, mobilité ou maintien. Le niveau change réellement dans l'historique pour PROMOTION et HORS_MAX. Les âges et anciennetés reculent d'un an à chaque exercice.

Les pairs ne sont disponibles qu'en 2026. Aucune médiane de pairs historiques n'est inventée. Les évaluations N-1 figurent dans la situation actuelle, sans prétendre décrire cinq années d'évaluations.

## Utilisation et vérification

Le programme principal du projet pointe actuellement sur `input/`, pas sur `input/ia/`. Ces nouveaux fichiers ne remplacent pas tes entrées existantes. Pour les lire :

```python
import sys
from pathlib import Path
sys.path.insert(0, 'src')
from anomaly_pretraitement import preparer_employes
p = Path('input/ia')
df = preparer_employes(p/'employes.xlsx', p/'bands.xlsx', p/'market.xlsx')
```

Pour vérifier le jeu et exécuter les étapes de calcul sur celui-ci, sans modifier les sorties habituelles :

```powershell
.venv\Scripts\python.exe input/ia/generation/verifier.py
```

Les contrôles couvrent les identifiants, jointures, bornes et unités, diplômes, valeurs numériques, historique et cohérence des coûts. Le détail est enregistré dans `validation.json`. Les fichiers de génération se trouvent dans `generation/`, avec un intermédiaire JSON et le constructeur Excel. Les feuilles sont filtrables et leur première ligne est figée. Des notes d'en-tête rappellent la nature fictive et les unités.

Un bon résultat du modèle sur ce jeu démontre sa capacité à retrouver les mécanismes simulés. Il ne valide pas sa précision sur les vraies données d'Attijariwafa bank.

### Résultat du contrôle effectué

La chaîne prétraitement, cohortes, règles, score IA, signal fort, priorité, recommandations et écarts femmes/hommes s'exécute sur les 8 517 profils. Aucune jointure vers la grille ou le marché ne manque. Les 200 cas correspondent bien aux personnes du fichier employés, et leurs 1 000 observations historiques aboutissent aux salaires de 2026. Les formules des coûts, ratios et hausses ont été relues dans les Excel exportés.

Avec la configuration actuelle, les 20 SOUS_MIN sont Critical ; les 20 PROMOTION sont répartis entre 16 Critical et 4 Major. RETENTION et HORS_MAX sont tous Info, conformément au traitement des salaires hauts dans le projet. Les 20 ENTREE sont répartis entre 18 Major et 2 Minor : le modèle ne dispose pas de l'historique de mobilité ou de l'ancienneté dans le poste. Il voit surtout une rémunération basse. Ce contraste entre l'alerte et le contexte fictif sert précisément à exercer le jugement de l'analyste.

Le coût annuel total des propositions est **4 487,79 kMAD**, hors charges et prorata. Il s'agit d'un scénario pédagogique, pas d'un budget réel de la banque.
