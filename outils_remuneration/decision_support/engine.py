"""Le salaire prédit pour un profil, placé dans la grille de son poste, sans modifier les sources.

Depuis le 23/11/2026, le profil peut aussi être celui d'un salarié du fichier : on tape son matricule
(salarie, plus bas), la page se remplit, et chaque case modifiée refait le salaire prédit.

Depuis le 17/11/2026, l'application ne donne plus qu'un résultat : le salaire que le modèle prédit
pour le profil saisi, et la fourchette où tombent 9 salariés sur 10 qui ont ce profil. La grille, le marché
et les collègues ne sont plus que des repères à côté. Pourquoi : la fourchette et la cible tirées des
règles faisaient un deuxième résultat, à côté du salaire prédit ; la page montrait trop de chiffres."""

import dataclasses
import math
from pathlib import Path
import re
import sys
import threading
import unicodedata

import numpy as np
import pandas as pd
import yaml


ROOT = Path(__file__).resolve().parent.parent
# Pourquoi : les fichiers de detection/ s'importent entre eux par leur seul nom (« from anomaly_pretraitement
# import ... ») ; Python doit donc aussi chercher dans ce dossier.
sys.path.insert(0, str(ROOT / "detection"))

from anomaly_pretraitement import ORDRE_PERFORMANCE, ajouter_diplomes, bucket_anciennete, rang_etude
# Le modèle du salaire prédit (M5) est écrit dans ce fichier-là : la détection et cette page lisent le même.
from anomaly_signal_regression import LOG_MID, VIDE_ACCEPTE, entrainer_m5, tableau_m5

# La proposition salariale (depuis le 04/12/2026) : le module α et les trois ancres, dans proposition.py ; leurs
# règles dans config/proposition.yaml.
try:
    from . import proposition as prop
except ImportError:  # engine.py lancé seul, hors du paquet decision_support
    import proposition as prop
# Le vrai calcul de paie (depuis le 09/12/2026) : celui du simulateur Excel, dans paie.py.
try:
    from . import paie
except ImportError:
    import paie


def sans_accent(texte):
    """« Très au-delà » devient « tres au-dela », « l’objectif » devient « l'objectif » : pour reconnaître un
    libellé quelles que soient les majuscules, les accents et l'apostrophe du fichier."""
    texte = str(texte).replace("’", "'").strip()
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()


# Les fichiers d'entrée sont en MAD (128730 = 128 730 MAD), depuis le 15/12/2026 (avant : en milliers
# de MAD). La page montre des MAD entiers, sans virgule : les montants sont arrondis juste avant d'être
# envoyés à la page (voir mad()). Les calculs gardent toute leur précision.
UNIT = "MAD / an"

# La préparation du fichier des salariés (voir preparer_fichier_employes). Une note de performance ou de
# compétence « non définie » (case vide, 0, « Non calculée », « Non précisé », libellé inconnu) vaut 3, la
# note du milieu : demande du 01/12/2026. Avant, la performance inconnue restait vide (voir
# VIDE_ACCEPTE dans anomaly_signal_regression.py) ; elle ne l'est plus, puisqu'elle devient 3.
NOTE_PAR_DEFAUT = 3
# Les cinq libellés de la compétence N-1, de la note 1 à la note 5 : la page les propose dans une liste, comme
# pour la performance, et le modèle reçoit la note.
LIBELLES_COMPETENCE = ["Très insuffisant", "Proche des attentes", "Conforme aux attentes", "Supérieur aux attentes", "Exceptionnel"]
COMPETENCES = {"tres insuffisant": 1, "proche des attentes": 2, "conforme aux attentes": 3,
               "superieur aux attentes": 4, "exceptionnel": 5, "non precise": 0}
# Les mêmes libellés que ORDRE_PERFORMANCE, avec leur note : « Très en dessous » = 1 ... « Très au-delà » = 5.
PERFORMANCES = {sans_accent(libelle): note for note, libelle in enumerate(ORDRE_PERFORMANCE, 1)} | {"non calculee": 0}
# Les deux colonnes qui s'ajoutent au fichier : la part variable payée chaque mois (en MAD par mois).
# FR = frais de représentation, IV = indemnité variable. Elles serviront plus tard au calcul de la cible.
COLONNES_MENSUELLES = ("FR_Mensuel", "IV_Mensuel")
# Le net mensuel provisoire : un simple pourcentage du brut mensuel (20 560 net pour 384 314 brut par an, soit
# 0,64197). Depuis le 09/12/2026, il ne sert plus que si le simulateur Excel n'est pas dans input/ (voir
# paie.py et config/paie.yaml) : sinon, le net vient du vrai calcul (cotisations, frais professionnels, IR).
NET_SUR_BRUT = 0.64197
# Les repères internes (demande du 02/12/2026, d'après les règles de proposition de la N+2) :
# - les comparables : même entité et même poste en priorité, puis même entité et même niveau. L'entité est la
#   plus fine que donne le fichier des salariés (N4, sinon N3, sinon N2, sinon N1) ; le poste est le code poste
#   (Code_Poste) s'il existe, sinon l'intitulé (Job_Title). Le salarié lui-même n'est jamais son propre comparable ;
# - pas de seuil de confidentialité : il a été retiré le 03/12/2026, à sa demande (pas besoin pour l'instant).
#   Les statistiques s'affichent quel que soit le nombre de comparables, ce nombre étant toujours écrit ;
# - la fourchette de négociation : la partie commune entre la grille cible (Min à Max) et l'intervalle P25-P75 des
#   comparables. Pas de comparables ou pas de recoupement : la fourchette reste « à arbitrer ».
ENTITES = ("Entite_N4", "Entite_N3", "Entite_N2", "Entite_N1")
POSTES = ("Code_Poste", "Job_Title")
# Le taux de bonus cible de chaque niveau (input/taux_bonus.xlsx : Niveau, Taux ; 0,15 = 15 %). Le bonus cible
# se calcule sur le salaire annuel de référence (brut + FR + IV annuels). Un niveau absent de la table n'a pas
# de bonus « Non disponible » : ce n'est pas 0 %.
FICHIER_TAUX = "taux_bonus.xlsx"
# L'IV et le FR (demande du 02/12/2026) : un seul barème, par code poste (input/bareme_iv_fr.xlsx : Code_Poste,
# IV_Bareme, FR_Bareme), en MAD par mois. Il ne liste que les postes qui ont un barème. Un poste absent n'en a
# pas : son IV et son FR valent 0 (« non régi par un barème indemnitaire »). Il n'y a pas de barème par niveau.
FICHIER_BAREME = "bareme_iv_fr.xlsx"
# Le périmètre d'un groupe de collègues, écrit en clair colonne par colonne.
SCOPE = {"Niveau": "même niveau", "Job_Family": "même métier", "Anciennete_Bucket": "ancienneté {} ans"}
# Les colonnes que le modèle calcule, et ce que la page demande à la place : on saisit « BAC+5 », pas
# son rang ; l'âge, pas l'âge à l'embauche.
SAISIE = {"Rang_Etude_Max": "Niveau_Etude_Max", "Age_Embauche": "Age", "Rang_Performance": "Performance_N1"}
# Les colonnes du modèle que la page ne demande pas dans « Profil de la personne » : le niveau et
# l'ancienneté sont déjà en haut du formulaire ; le ratio grille / marché et le Mid viennent de la
# grille et du marché du métier + niveau.
DEJA_CONNUES = {"Niveau", "Anciennete", "Ratio_Grille_Marche", LOG_MID}
# Le nom affiché de chaque champ du profil.
LABELS = {"Age": "Âge", "Competence_N1": "Compétence N-1", "Performance_N1": "Performance N-1",
          "Hot_job": "Hot job", "Niveau_Etude_Max": "Niveau d'études"}

# La vue par salarié (depuis le 23/11/2026) : on tape un matricule, la page se remplit avec son profil et
# montre ce que la détection dit de lui. Ces trois tables servent à écrire en clair ce que la détection
# a noté dans output/detection/anomalies.xlsx.
# Le nom affiché de chaque priorité : les mêmes mots que dans le tableau de bord.
PRIORITES = {"Critical": "Critique", "Major": "Majeure", "Minor": "Mineure", "Info": "Info (sans action)",
             "Outlier positif": "Outlier positif (au-dessus du Max)"}
# Les colonnes du fichier des salariés où se lit le nom de la personne (voir salarie()).
NOMS_COMPLETS = {"nomprenom", "nometprenom", "nomcomplet"}
NOMS = {"nom", "prenom"} | NOMS_COMPLETS
# Les seules colonnes lues dans le fichier de la détection.
DETECTION = {"Matricule", "Severity", "RiskScore", "Reco", "Cout_Ajustement", "Reason_Principale", "Cohort_Size", "Cohort_Median"}
RECOS = {"Ajuster vers MID": "Ajuster vers le milieu de la grille", "Ajuster au MIN": "Ajuster au Min de la grille"}
# Les raisons courtes de la détection, et la phrase affichée à la place.
RAISONS = {"Sous la mediane marche": "Salaire sous la médiane du marché",
           "Salaire sous MIN interne": "Salaire sous le Min de sa grille"}


def raison_en_clair(texte):
    """Une raison écrite par la détection, récrite pour être lue sans connaître ses codes.
    Exemple : « CompaRatio=0.80 (<0.85) » devient « Position dans la grille de 0,80, sous le seuil de
    0,85 ». Une raison que cette fonction ne connaît pas est rendue telle quelle."""
    texte = str(texte).strip()
    if texte in RAISONS:
        return RAISONS[texte]
    ratio = re.fullmatch(r"CompaRatio=([\d.]+) \(<([\d.]+)\)", texte)
    if ratio:
        position, seuil = (v.replace(".", ",") for v in ratio.groups())
        return f"Position dans la grille de {position}, sous le seuil de {seuil}"
    if texte.startswith("Sous ses collegues"):
        return "Salaire très en dessous de ses collègues comparables"
    if texte.startswith("IA : "):
        # Pourquoi retirer la parenthèse des montants : le « salaire attendu » de la détection vient du
        # même modèle que cette page, mais d'un modèle qui n'a pas vu le salarié (pour qu'un salaire
        # anormal ne se cache pas). Il diffère donc un peu du salaire prédit affiché ici. Les deux côte à
        # côte feraient deux chiffres pour la même chose. On garde l'écart en %, en disant d'où il vient.
        texte = re.sub(r" \([^()]*MAD[^()]*\)", "", texte[len("IA : "):])
        texte = texte.replace("salaire attendu pour son profil", "salaire attendu par la détection pour son profil")
        return texte[:1].upper() + texte[1:]
    return texte


def mad(valeur):
    """Un montant devient des MAD entiers : 128730.4 -> 128730. None si illisible."""
    valeur = pd.to_numeric(valeur, errors="coerce")
    return None if pd.isna(valeur) or not math.isfinite(valeur) else int(round(float(valeur)))


def _note(valeur, libelles):
    """La note de 1 à 5 d'une case de performance ou de compétence. La case peut contenir un libellé
    (« Supérieur à l'objectif »), un nombre (4, ou 3,07) ou rien. Tout ce qui n'est pas une note de 1 à 5 :
    case vide, 0, « Non calculée », « Non précisé », libellé inconnu, vaut NOTE_PAR_DEFAUT."""
    if pd.isna(valeur):
        return NOTE_PAR_DEFAUT
    if isinstance(valeur, str):
        valeur = libelles.get(sans_accent(valeur), valeur.replace(",", ".").strip())
    try:
        valeur = float(valeur)
    except (TypeError, ValueError):
        return NOTE_PAR_DEFAUT
    return valeur if 1 <= valeur <= 5 else NOTE_PAR_DEFAUT


def preparer_fichier_employes(table):
    """Le fichier des salariés, prêt pour la page (demande du 01/12/2026) :
    - le nom et le prénom : deux colonnes « Nom » et « Prenom », ajoutées vides si le fichier ne les a pas ;
    - la compétence N-1 : un nombre entier de 1 à 5 (Exceptionnel = 5 ... Très insuffisant = 1), arrondi si le fichier a une note à virgule ;
    - la performance N-1 : un des cinq libellés de ORDRE_PERFORMANCE (« Très au-delà » = 5 ... « Très en
      dessous » = 1) ; une note non définie vaut 3 : « A l'objectif » pour la performance ;
    - FR_Mensuel et IV_Mensuel : les deux montants payés chaque mois, en MAD. Une case vide reste vide
      (« non renseigné ») : on ne met pas 0 à la place d'une information qu'on n'a pas.
    Le tableau reçu n'est pas modifié."""
    table = table.copy()
    colonnes = {str(c).lower().replace("é", "e").replace("_", "").replace(" ", "") for c in table.columns}
    if not colonnes & (NOMS_COMPLETS | {"nom"}):
        table["Nom"] = np.nan
    if not colonnes & (NOMS_COMPLETS | {"prenom"}):
        table["Prenom"] = np.nan
    for colonne in COLONNES_MENSUELLES:
        table[colonne] = pd.to_numeric(table[colonne], errors="coerce") if colonne in table else np.nan
    if "Competence_N1" in table:
        # Arrondie à l'entier (3,07 devient 3, 3,5 devient 4) : la note de compétence est une des cinq du tableau,
        # pas un nombre à virgule.
        table["Competence_N1"] = table.Competence_N1.map(lambda v: math.floor(_note(v, COMPETENCES) + 0.5)).astype(float)
    if "Performance_N1" in table:
        table["Performance_N1"] = table.Performance_N1.map(
            lambda v: ORDRE_PERFORMANCE[round(_note(v, PERFORMANCES)) - 1])
    return table


def calcul_simple(reference, fr_mensuel, iv_mensuel, taux=None, parametres=None, profil=None):
    """Les montants d'une situation (actuelle ou cible), en MAD entiers, à partir du salaire annuel de référence
    et des deux montants mensuels.
    Depuis le 16/12/2026 : le salaire du fichier (Fixe_Annuel_MAD) est le salaire annuel de référence (SAR),
    pas le brut. Le salaire prédit et le salaire proposé le sont donc aussi. Le brut (salaire annuel de base,
    SAB), celui que le simulateur de paie attend, s'en déduit : SAR − FR annuel − IV annuel.
    - FR et IV annuels : le mensuel × 12 ;
    - salaire annuel de base (brut) : référence − FR annuel − IV annuel ; ValueError s'il n'est pas positif
      (FR et IV plus grands que la référence) ;
    - salaire net mensuel : depuis le 09/12/2026, le vrai calcul du simulateur Excel (paie.brut_vers_net), quand
      ses paramètres sont chargés ; sinon, comme avant, le brut mensuel × NET_SUR_BRUT (« calcul » = « provisoire ») ;
    - IR mensuel, cotisations salariales mensuelles et coût employeur annuel (brut + FR + IV + charges
      patronales) : seulement avec le vrai calcul, None sinon ;
    - salaire net mensuel global : le net mensuel + FR mensuel + IV mensuel ;
    - bonus cible annuel (depuis le 02/12/2026) : le taux du niveau × le salaire annuel de référence ;
    - total cash cible annuel : le salaire annuel de référence + le bonus cible.
    Sans taux pour le niveau, le bonus et le total cash sont None (« Non disponible »), pas 0.
    Exemple avec le vrai calcul (classe 6, 39 ans) : référence 236 000, FR 2 000 / mois, IV 1 000 / mois -> brut
    200 000, net 12 439, IR 1 834, cotisations 2 394, net global 15 439, coût employeur 294 544."""
    fr, iv = fr_mensuel or 0, iv_mensuel or 0
    brut = reference - (fr + iv) * 12
    if brut <= 0:
        raise ValueError("Le FR et l'IV annuels dépassent le salaire annuel de référence : "
                         "le salaire annuel de base serait nul ou négatif.")
    bonus = None if taux is None else taux * reference
    if parametres is not None:
        paie_ = paie.brut_vers_net(parametres, brut, fr, iv, profil)
        net, calcul = paie_["net_mensuel"], "simulateur"
        ir, cotisations, cout = paie_["ir_mensuel"], paie_["total_salarial_mensuel"], paie_["cout_employeur_annuel"]
        # Le détail des cotisations salariales mensuelles (demande du 16/12/2026), une valeur par retenue de l'Excel
        # (C16 à C21 : CNSS, mutuelle, assurances, CIMR, retraite complémentaire, fonds de solidarité).
        detail = {k: round(v) for k, v in paie_["cotisations_salariales"].items()}
    else:
        net, calcul, ir, cotisations, cout, detail = brut / 12 * NET_SUR_BRUT, "provisoire", None, None, None, None
    arrondi = lambda v: None if v is None else round(v)
    return {"brut": round(brut), "fr_mensuel": round(fr), "iv_mensuel": round(iv),
            "fr_annuel": round(fr * 12), "iv_annuel": round(iv * 12),
            "reference": round(reference), "ir_mensuel": arrondi(ir), "cotisations_mensuelles": arrondi(cotisations),
            "cotisations_detail": detail,
            "net_mensuel": round(net), "net_global": round(net + fr + iv), "cout_employeur": arrondi(cout),
            "calcul": calcul, "taux": taux,
            "bonus": None if bonus is None else round(bonus),
            "cash": None if bonus is None else round(reference + bonus)}


def lire_taux(table):
    """Le taux de bonus cible de chaque niveau, lu dans la table Niveau / Taux. Un taux écrit 15 (en %) au
    lieu de 0,15 est refusé : la table doit écrire les taux en fraction (0,15 = 15 %), sinon le bonus serait
    100 fois trop grand. Une ligne sans taux est ignorée (niveau « non renseigné »)."""
    if table is None:
        return {}
    manque = {"Niveau", "Taux"} - set(table.columns)
    if manque:
        raise ValueError(f"Taux de bonus : colonnes absentes : {', '.join(sorted(manque))}.")
    taux = {}
    for niveau, valeur in zip(table.Niveau, pd.to_numeric(table.Taux, errors="coerce")):
        if pd.isna(valeur) or key(niveau) == "":
            continue
        if not 0 <= valeur <= 1:
            raise ValueError(f"Taux de bonus du niveau {key(niveau)} : {valeur:g} n'est pas une fraction (0,15 = 15 %).")
        taux[key(niveau)] = float(valeur)
    return taux


def lire_iv_fr(table, cle, iv, fr, nom):
    """Une table d'IV et de FR mensuels, rangée par sa clé (le code poste ou le niveau) : {clé: (IV, FR)}.
    Un montant vide reste None ; un montant négatif est refusé. Une clé en double garde sa première ligne."""
    if table is None:
        return {}
    manque = {cle, iv, fr} - set(table.columns)
    if manque:
        raise ValueError(f"{nom} : colonnes absentes : {', '.join(sorted(manque))}.")
    resultat = {}
    for k, v_iv, v_fr in zip(table[cle], pd.to_numeric(table[iv], errors="coerce"), pd.to_numeric(table[fr], errors="coerce")):
        if key(k) == "" or key(k) in resultat:
            continue
        if (pd.notna(v_iv) and v_iv < 0) or (pd.notna(v_fr) and v_fr < 0):
            raise ValueError(f"{nom} : montant négatif pour {key(k)}.")
        resultat[key(k)] = (None if pd.isna(v_iv) else float(v_iv), None if pd.isna(v_fr) else float(v_fr))
    return resultat


def number(value, name, *, optional=False):
    if optional and (value is None or value == ""):
        return None
    try:
        if isinstance(value, bool):
            raise ValueError
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} : saisir un nombre valide.") from None
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{name} : valeur hors limites.")
    return result


def key(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    return text[:-2] if text.endswith(".0") else text


def lire_exo_ir(value):
    """L'exonération d'IR (colonne Exo_IR du fichier des salariés, case du profil ; demande du 16/12/2026), écrite
    O ou N comme la case C13 du simulateur Excel. Rend True (O), False (N) ou None (vide : le réglage exo_ir de
    config/paie.yaml, non par défaut). Les majuscules, « Oui » et « Non » sont acceptés ; autre chose : ValueError."""
    texte = sans_accent(key(value)).upper()
    if not texte:
        return None
    if texte in ("O", "OUI", "Y", "YES", "1", "TRUE", "VRAI"):
        return True
    if texte in ("N", "NON", "NO", "0", "FALSE", "FAUX"):
        return False
    raise ValueError(f"Exonération IR : écrire O ou N (lu : {key(value)}).")


def cle_matricule(value):
    """Un matricule tel qu'on le compare : sans espaces autour, en majuscules (« mat00045 » trouve
    « Mat00045 »), et, s'il n'est fait que de chiffres, sans les zéros du début. Pourquoi (15/12/2026) :
    dans Excel, un matricule 00012345 est souvent un nombre affiché avec des zéros ; il se lit alors
    12345. Sans cela, taper 00012345 ne le trouvait pas. Avec, 00012345 et 12345 désignent le même salarié,
    que le fichier l'écrive en texte ou en nombre."""
    texte = key(value).upper()
    return (texte.lstrip("0") or "0") if texte.isdigit() else texte



def ordre_niveau(niveau):
    """La clé de tri d'un niveau : son nombre s'il en est un (« 4 » avant « 10 »), sinon après les nombres, par
    ordre alphabétique."""
    texte = str(niveau).strip()
    try:
        return (0, float(texte.replace(",", ".")), texte)
    except ValueError:
        return (1, 0.0, texte)

class DecisionEngine:
    def __init__(self, employees, bands, market, rules, detection=None, taux=None, bareme=None, proposition=None):
        self.rules = dict(rules)
        # Le référentiel de la proposition salariale (α, poids, bornage) : config/proposition.yaml.
        self.prop = proposition if proposition is not None else {**prop.DEFAUT}
        prop.controler(self.prop)
        # Le barème de l'IV et du FR, par code poste (voir FICHIER_BAREME).
        self.bareme = lire_iv_fr(bareme, "Code_Poste", "IV_Bareme", "FR_Bareme", "Barème IV / FR")
        # Le taux de bonus de chaque niveau.
        self.taux = lire_taux(taux)
        # Le calcul de paie (depuis le 09/12/2026) : les paramètres du simulateur Excel et le profil par défaut.
        # Sans le simulateur dans input/, paie_parametres reste None et le net reste provisoire (from_project
        # les remplit).
        self.paie_parametres, self.paie_profil = None, paie.Profil()
        # Ce que la détection dit de chaque salarié, rangé par matricule (voir lire_detection). Vide si la
        # détection n'a pas encore été lancée. detection_prete passe à False le temps de la lecture du
        # fichier en arrière-plan (voir from_project).
        self.detection, self.detection_prete = {}, True
        self.lire_detection(detection)
        # Mêmes valeurs par défaut que src/anomaly_cohortes.py.
        self.minimum_peers = int(self.rules.get("cohort_min_size", 15))
        if self.minimum_peers < 2:
            raise ValueError("cohort_min_size doit être au moins égal à 2.")
        self.steps = self.rules.get("cohort_widening_steps",
                                    ["Niveau|Job_Family|Anciennete_Bucket", "Niveau|Job_Family", "Niveau"])
        keys = ["Job_Family", "Niveau"]
        self.employees = preparer_fichier_employes(self._prepare(employees, keys + ["Fixe_Annuel_MAD"], "Employés"))
        # Pourquoi drop_duplicates : un métier + niveau en double garde sa première ligne, comme dans
        # src/anomaly_pretraitement.py.
        self.bands = self._prepare(bands, keys + ["Min", "Mid", "Max"], "Grille").drop_duplicates(keys)
        self.market = (self._prepare(market, keys + ["Median"], "Marché").drop_duplicates(keys)
                       if market is not None else None)
        if "Matricule" in self.employees:
            # Pourquoi : un matricule en double garde lui aussi sa première ligne.
            self.employees = self.employees.drop_duplicates(subset="Matricule")
        pay = pd.to_numeric(self.employees.Fixe_Annuel_MAD, errors="coerce")
        # Un salaire illisible, nul ou négatif n'est pas comparé.
        valid = np.isfinite(pay) & pay.gt(0)
        self.employees = self.employees.loc[valid].copy()
        self.employees["Fixe_Annuel_MAD"] = pay.loc[valid]
        # Pourquoi ce nom de colonne : c'est celui des groupes de collègues (cohort_widening_steps).
        self.employees["Anciennete_Bucket"] = (self.employees.Anciennete.map(bucket_anciennete)
                                               if "Anciennete" in self.employees else "NA")
        # L'entité et le poste des comparables : les colonnes les plus fines que donne le fichier, écrites en texte.
        self.col_entite = next((c for c in ENTITES if c in self.employees and self.employees[c].notna().any()), None)
        self.col_poste = next((c for c in POSTES if c in self.employees and self.employees[c].notna().any()), None)
        for colonne in (self.col_entite, self.col_poste):
            if colonne:
                self.employees[colonne] = self.employees[colonne].map(key)
        # Le modèle du salaire prédit, appris au démarrage sur les mêmes salariés : la façon de faire du
        # modèle M5 de notebooks/Prediction_Compa_Ratio.ipynb (voir _train_regression).
        self.regression, self.regression_base = self._train_regression()
        self.fields = self._model_fields()
        self.recherche = self._table_recherche()

    def lire_detection(self, detection):
        """Range le tableau de la détection par matricule, en majuscules, pour que « mat00045 » trouve
        « Mat00045 »."""
        if detection is not None and "Matricule" in detection:
            self.detection = {cle_matricule(ligne["Matricule"]): ligne for ligne in detection.to_dict("records")}

    def _model_fields(self):
        """Les champs du profil à saisir : les colonnes que lit le modèle, sauf celles que
        la page connaît déjà (niveau, ancienneté) ou qu'elle calcule (le ratio grille / marché et le
        Mid, tirés de la grille et du marché du métier + niveau). Une colonne calculée se saisit par ce dont elle
        vient (SAISIE) : le niveau d'études (BAC+5...) pour son rang, la performance pour son rang,
        l'âge pour l'âge à l'embauche.
        Pour chaque champ : une liste de choix (les valeurs du fichier des salariés) pour un libellé, ou
        un nombre, borné par le plus petit et le plus grand du fichier. Pourquoi ces bornes : hors de
        ce que le modèle a vu, sa prédiction ne vaut plus grand-chose."""
        if self.regression is None:
            return []
        base, fields = self.regression_base, []
        for column in self.regression["colonnes"]:
            if column in DEJA_CONNUES:
                continue
            column = SAISIE.get(column, column)
            values = base[column].dropna()
            field = {"name": column, "label": LABELS.get(column, column)}
            if column == "Competence_N1":
                # Une liste de libellés (« Conforme aux attentes »...) et non un nombre : le modèle reçoit la note.
                field.update(kind="choice", options={libelle: float(note) for note, libelle in enumerate(LIBELLES_COMPETENCE, 1)})
            elif column == "Niveau_Etude_Max" or not pd.api.types.is_numeric_dtype(values):
                uniques = list(dict.fromkeys(values.tolist()))
                if column == "Niveau_Etude_Max":
                    rangs = dict(zip(uniques, rang_etude(pd.Series(uniques, dtype=object))))
                    uniques.sort(key=lambda v: (pd.isna(rangs[v]), 0 if pd.isna(rangs[v]) else rangs[v], str(v)))
                elif column == "Performance_N1" and set(map(str, uniques)) <= set(ORDRE_PERFORMANCE):
                    uniques.sort(key=lambda v: ORDRE_PERFORMANCE.index(str(v)))
                else:
                    uniques.sort(key=lambda v: (not isinstance(v, (int, float)), v if isinstance(v, (int, float)) else str(v)))
                # key : « 2 » et 2.0 désignent la même case, comme pour le métier et le niveau.
                options = {key(v): v for v in uniques}
                # Une case vide dans le fichier (un niveau d'études inconnu...) : la page peut aussi la
                # choisir. Elle reste alors vide pour le modèle, comme à l'apprentissage.
                if base[column].isna().any():
                    options["Inconnu"] = None
                field.update(kind="choice", options=options)
            else:
                entiers = bool((values % 1 == 0).all())
                field.update(kind="number", min=float(values.min()), max=float(values.max()), step=1 if entiers else 0.01)
            fields.append(field)
        return fields

    def _train_regression(self):
        """Le modèle du salaire prédit et le tableau sur lequel il a appris. Si le modèle ne peut pas
        apprendre (pas de grille...), pas de salaire prédit (None).

        Le modèle est M5, celui de notebooks/Prediction_Compa_Ratio.ipynb, retenu le 17/11/2026. Il est
        écrit une seule fois, dans detection/anomaly_signal_regression.py (entrainer_m5) : depuis le
        24/11/2026, la détection lit le même pour son salaire attendu. Ici, on lui prépare seulement le
        tableau des salariés, avec le Mid de leur grille et leur ratio grille / marché."""
        keys = ["Job_Family", "Niveau"]
        grille = self.bands[keys + ["Mid"]].assign(Mid=lambda t: pd.to_numeric(t.Mid, errors="coerce"))
        base = self.employees.merge(grille, on=keys, how="left")
        if self.market is not None:
            marche = self.market[keys + ["Median"]].assign(Median=lambda t: pd.to_numeric(t.Median, errors="coerce"))
            base = base.merge(marche, on=keys, how="left")
            base["Ratio_Grille_Marche"] = base.Mid / base.pop("Median").replace(0, np.nan)
        base = ajouter_diplomes(base)
        return entrainer_m5(base), base

    @staticmethod
    def _prepare(table, columns, label):
        missing = set(columns) - set(table.columns)
        if missing:
            raise ValueError(f"{label} : colonnes absentes : {', '.join(sorted(missing))}.")
        result = table.copy(deep=True)
        result["Job_Family"] = result.Job_Family.map(key)
        result["Niveau"] = result.Niveau.map(key)
        return result

    @classmethod
    def from_project(cls, root=ROOT):
        root = Path(root)
        rules = yaml.safe_load((root / "config" / "rules.yaml").read_text(encoding="utf-8"))["rules"]

        # Même lecture que src/anomaly_pretraitement.py : les fichiers d'entrée sont des fichiers Excel.
        # Le code poste se lit en texte (format AWB0002824) : un code tout en chiffres deviendrait sinon un nombre, sans ses zéros.
        # Le grade de paie aussi (depuis le 10/12/2026) : 0602 lu comme un nombre deviendrait 602.
        # Le matricule aussi (15/12/2026) : écrit en texte (00012345), il garde ses zéros.
        def read(name):
            return pd.read_excel(root / "input" / name, dtype={"Code_Poste": str, "Grade": str, "Matricule": str, "Exo_IR": str})

        market = read("market.xlsx") if (root / "input" / "market.xlsx").exists() else None
        # La table des taux de bonus est facultative : sans elle, le bonus cible est « Non disponible ».
        taux = read(FICHIER_TAUX) if (root / "input" / FICHIER_TAUX).exists() else None
        # Le barème de l'IV et du FR est facultatif aussi : sans lui, l'IV et le FR valent 0.
        bareme = read(FICHIER_BAREME) if (root / "input" / FICHIER_BAREME).exists() else None
        engine = cls(read("employes.xlsx"), read("bands.xlsx"), market, rules, taux=taux, bareme=bareme,
                     proposition=prop.lire_config(root))
        engine.paie_parametres, engine.paie_profil = paie.lire_config(root)

        # Le résultat de la détection, pour la vue par salarié.
        # Pourquoi en arrière-plan : ce gros fichier Excel met une vingtaine de secondes à se lire. Lu
        # ici, il retarderait d'autant l'ouverture de l'interface. La page marche tout de suite ; pendant
        # ces secondes, elle dit seulement que la priorité se charge.
        # Pourquoi un try : ce fichier n'existe pas avant la première détection, et il peut être ouvert
        # dans Excel. La page dira alors que la priorité n'est pas disponible.
        def lire():
            try:
                engine.lire_detection(pd.read_excel(root / "output" / "detection" / "anomalies.xlsx", usecols=lambda c: c in DETECTION, dtype={"Matricule": str}))
            except (OSError, ValueError):
                pass
            engine.detection_prete = True

        engine.detection_prete = False
        threading.Thread(target=lire, daemon=True).start()
        return engine

    def metadata(self):
        pairs = self.bands.loc[self.bands.Job_Family.ne("") & self.bands.Niveau.ne(""), ["Job_Family", "Niveau"]]
        # Les niveaux sont du texte : triés tels quels, « 10 » passerait avant « 4 ». On les range par leur nombre
        # (4, 5, … 10, 11), et un niveau écrit autrement qu'en chiffres vient après, par ordre alphabétique.
        jobs = {job: sorted(group.Niveau.unique().tolist(), key=ordre_niveau) for job, group in pairs.groupby("Job_Family")}
        fields = [{**f, "options": list(f["options"])} if f["kind"] == "choice" else f for f in self.fields]
        # Les entités proposées dans le profil (pour les comparables), triées.
        entites = sorted(e for e in self.employees[self.col_entite].unique() if e) if self.col_entite else []
        return {"jobs": jobs, "unit": UNIT, "minimum_peers": self.minimum_peers,
                "employees": len(self.employees), "fields": fields, "entites": entites}

    def _taux(self, niveau):
        """Le taux de bonus cible du niveau, ou None s'il n'est pas dans la table."""
        return self.taux.get(key(niveau))

    def _iv_fr(self, poste=None):
        """L'IV et le FR mensuels du barème d'un poste, cherché par son code poste. None si le poste n'est pas
        connu. Un poste connu mais absent du barème (demande du 03/12/2026) : regi = False, montants à 0, pour
        écrire « non régi par un barème indemnitaire ». Une case vide du barème vaut 0. source dit d'où ils
        viennent."""
        if poste is None or self.col_poste != "Code_Poste":
            return None
        if key(poste) not in self.bareme:
            return {"iv": 0, "fr": 0, "regi": False, "source": None}
        iv, fr = self.bareme[key(poste)]
        return {"iv": round(iv or 0), "fr": round(fr or 0), "regi": True, "source": f"barème du poste {key(poste)}"}

    def _comparables(self, entite, niveau, poste=None, exclure=None):
        """Les comparables internes d'un profil (voir ENTITES plus haut) : même entité et même poste si le poste
        est connu et compte au moins une autre personne, sinon même entité et même niveau. Rien n'est caché
        (demande du 03/12/2026) : le nombre de personnes est toujours écrit. exclure : le matricule du
        salarié, retiré de ses propres comparables.
        Rend le nombre de personnes, le périmètre écrit en clair, le P25, la médiane et le P75 de leurs salaires
        bruts annuels (en MAD). Sans seuil de confidentialité depuis le 03/12/2026 : avec une seule personne,
        les trois valeurs sont son salaire. Personne : available = False, avec la raison."""
        if not self.col_entite:
            return {"available": False, "reason": "Le fichier des salariés n'a pas d'entité."}
        if not key(entite):
            return {"available": False, "reason": "Choisir l'entité dans le profil pour voir les comparables."}
        base = self.employees.loc[self.employees[self.col_entite] == key(entite)]
        if exclure is not None and "Matricule" in base:
            base = base.loc[base.Matricule.map(cle_matricule) != cle_matricule(exclure)]
        groupes = []
        if poste and self.col_poste:
            groupes.append(("même entité et même poste", base.loc[base[self.col_poste] == key(poste)]))
        groupes.append(("même entité et même niveau", base.loc[base.Niveau == key(niveau)]))
        for perimetre, groupe in groupes:
            if len(groupe):
                break
        if not len(groupe):
            return {"available": False, "reason": "Aucun collègue de même poste ni de même niveau dans cette entité."}
        quartiles = groupe.Fixe_Annuel_MAD.quantile([.25, .5, .75]).tolist()
        # Les centiles de 5 en 5 (P5 à P95), pour placer un salaire parmi les comparables (« P65 ») sur la
        # figure (depuis le 03/12/2026).
        centiles = groupe.Fixe_Annuel_MAD.quantile([i / 100 for i in range(5, 100, 5)]).tolist()
        return {"available": True, "scope": perimetre, "count": len(groupe),
                "p25": mad(quartiles[0]), "median": mad(quartiles[1]), "p75": mad(quartiles[2]),
                "centiles": [mad(v) for v in centiles]}

    @staticmethod
    def _negociation(band, comparables):
        """La fourchette de négociation (en MAD) : la partie commune entre la grille cible (band, déjà en MAD)
        et l'intervalle P25-P75 des comparables. Sinon, la raison pour laquelle elle reste à arbitrer."""
        if band is None:
            return {"low": None, "high": None, "reason": "pas de grille pour ce métier et ce niveau"}
        if not comparables.get("available"):
            return {"low": None, "high": None, "reason": "pas de comparables"}
        bas, haut = max(band["Min"], comparables["p25"]), min(band["Max"], comparables["p75"])
        if bas > haut:
            return {"low": None, "high": None, "reason": "la grille et les comparables ne se recoupent pas"}
        return {"low": bas, "high": haut, "reason": None}

    def _ligne_salarie(self, matricule):
        """La ligne du fichier pour un matricule, ou None."""
        if matricule is None or "Matricule" not in self.employees:
            return None
        lignes = self.employees.loc[self.employees.Matricule.map(cle_matricule) == cle_matricule(matricule)]
        return None if lignes.empty else lignes.iloc[0]

    def _reference(self, table, profile, columns):
        # Rend les montants de la grille ou du marché pour ce métier + niveau, ou None s'ils manquent ou
        # sont inutilisables (absents, nuls, négatifs, ou Min / Mid / Max dans le désordre).
        if table is None:
            return None
        rows = table.loc[(table.Job_Family == profile["job_family"]) & (table.Niveau == profile["niveau"]), columns]
        # Pourquoi une seule ligne : les doublons de métier + niveau sont déjà retirés.
        if rows.empty:
            return None
        result = {c: float(v) for c, v in pd.to_numeric(rows.iloc[0], errors="coerce").items()}
        if not all(math.isfinite(v) and v > 0 for v in result.values()):
            return None
        if columns == ["Min", "Mid", "Max"] and not result["Min"] <= result["Mid"] <= result["Max"]:
            return None
        return result

    def _peers(self, profile):
        values = {"Job_Family": profile["job_family"], "Niveau": profile["niveau"],
                  "Anciennete_Bucket": None if profile["seniority"] is None else bucket_anciennete(profile["seniority"])}
        others = self.employees
        # Même choix que src/anomaly_cohortes.py : le groupe le plus précis qui compte au moins
        # cohort_min_size collègues. Un groupe qui dépend d'une information non saisie (l'ancienneté) est sauté.
        peers, scope = others.iloc[:0], "aucun groupe"
        for step in self.steps:
            columns = step.split("|")
            if any(values.get(c) is None for c in columns):
                continue
            peers = others
            for column in columns:
                peers = peers.loc[peers[column] == values[column]]
            scope = ", ".join(SCOPE[c].format(values[c]) for c in columns)
            if len(peers) >= self.minimum_peers:
                break
        if len(peers) < self.minimum_peers:
            return {"count": len(peers), "available": False, "scope": scope}
        return {"count": len(peers), "available": True, "scope": scope,
                "median": mad(peers.Fixe_Annuel_MAD.median())}

    def _predire(self, payload):
        """Le profil lu dans payload, sa grille, son marché et le salaire que M5 prédit pour lui (en MAD)."""
        job, niveau = key(payload.get("job_family", "")), key(payload.get("niveau", ""))
        if not job or not niveau:
            raise ValueError("Le métier et le niveau sont obligatoires.")
        seniority = number(payload.get("seniority"), "Ancienneté", optional=True)
        profile = {"job_family": job, "niveau": niveau, "seniority": seniority}
        inputs = self._read_inputs(payload)
        band = self._reference(self.bands, profile, ["Min", "Mid", "Max"])
        market = self._reference(self.market, profile, ["Median"])
        return profile, band, market, self._regression(profile, band, market, inputs)

    def analyze(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Le profil doit être un objet.")
        profile, band, market, regression = self._predire(payload)
        job, niveau = profile["job_family"], profile["niveau"]
        ligne = self._ligne_salarie(payload.get("matricule"))
        # Pour un salarié (demande du 03/12/2026) : le salaire cible part de son salaire actuel, et n'ajoute que
        # l'effet de la modification, c'est-à-dire ce que le modèle prédit pour le profil modifié MOINS ce qu'il
        # prédit pour son profil d'aujourd'hui (celui du fichier). Pourquoi : le salaire prédit seul mélangeait
        # l'effet de la case modifiée et l'écart qui existait déjà entre son vrai salaire et ce que le modèle
        # prédit pour quelqu'un comme lui. Exemple : actuel 262 080, prédit 285 000 pour le profil modifié et
        # 255 300 pour le profil actuel -> effet +29 700, cible 291 780. Une case qui n'entre pas dans le modèle
        # (l'entité) donne un effet nul : la cible reste le salaire actuel.
        # base, effet, cible : None si le profil actuel ou le profil modifié n'a pas de salaire prédit.
        if ligne is not None:
            actuel = self.salarie(ligne.Matricule)
            base = self._predire(actuel["profile"])[3]["predicted"]
            effet = None if base is None or regression["predicted"] is None else regression["predicted"] - base
            regression.update({"base": mad(base), "effet": mad(effet),
                               "cible": None if effet is None else actuel["salary"] + mad(effet)})
        # La page reçoit des MAD entiers.
        for cle in ("predicted", "low", "high"):
            regression[cle] = mad(regression[cle])
        # Les repères internes du profil. Pour un salarié (matricule envoyé par la page) : il est retiré de ses
        # comparables, et son poste compte tant que son métier et son niveau ne changent pas (sinon, ce n'est
        # plus le même poste : on prend même entité et même niveau).
        entite = key(payload.get("entite", ""))
        poste = None
        if ligne is not None and self.col_poste and ligne.Job_Family == job and ligne.Niveau == niveau:
            poste = ligne[self.col_poste]
        comparables = self._comparables(entite, niveau, poste, None if ligne is None else ligne.Matricule)
        band_mad = self._en_mad(band)
        proposition = self._proposition(payload, profile, band_mad, ligne, poste, regression)
        return {"profile": {**profile, "entite": entite}, "unit": UNIT, "band": band_mad, "market": self._en_mad(market),
                "proposition": proposition,
                "peers": self._peers(profile), "regression": regression,
                "comparables": comparables, "negociation": self._negociation(band_mad, comparables),
                # L'IV et le FR du barème du poste de la cible (le poste du salarié tant que son métier et son
                # niveau ne changent pas). None : poste inconnu ; regi = False : poste sans barème.
                "iv_fr": self._iv_fr(poste)}

    def _pairs_proposition(self, ligne, entite, niveau, poste):
        """Les pairs de la proposition (demande du 04/12/2026), réglés dans config/proposition.yaml : mêmes valeurs des
        colonnes pairs_entites (Entite_N1 + Entite_N2 par défaut), puis chaque critère de pairs_ordre tour à tour (même
        poste, puis même niveau par défaut) ; le premier groupe d'au moins pairs_minimum personnes est retenu, sinon
        aucun. Le salarié n'est jamais son propre pair. Différent des comparables de la figure (entité la plus fine,
        sans seuil) : c'est la règle de la proposition. Montants en MAD.
        L'entité est celle choisie dans le profil, pour un salarié comme pour un nouveau collaborateur (correction du
        04/12/2026) : un salarié qui change d'entité (mobilité) est comparé aux pairs de l'entité d'accueil, comme le
        prévoit le cadrage de la N+2. Sans entité choisie, un salarié garde la sienne, lue dans le fichier."""
        minimum = int(self.prop["pairs_minimum"])
        entites = list(self.prop["pairs_entites"])
        vide = {"niveau": "sans_pairs", "count": 0}
        manquantes = [c for c in entites if c not in self.employees.columns]
        if manquantes:
            return {**vide, "scope": f"le fichier n'a pas {', '.join(manquantes)} : pas d'ancre pairs"}
        # L'entité choisie dans le profil donne les autres niveaux d'entité (N1, N2...) : on les lit sur une personne
        # de cette entité. Un salarié sans entité choisie garde la sienne.
        trouve = self.employees.loc[self.employees[self.col_entite] == key(entite)] if self.col_entite and key(entite) else None
        if trouve is not None and not trouve.empty:
            valeurs = [key(trouve.iloc[0][c]) for c in entites]
        elif ligne is not None:
            valeurs = [key(ligne.get(c)) for c in entites]
        elif entites:
            return {**vide, "scope": "choisir l'entité pour avoir des pairs"}
        else:
            valeurs = []
        base = self.employees
        for colonne, valeur in zip(entites, valeurs):
            base = base.loc[base[colonne].map(key) == valeur]
        if ligne is not None and "Matricule" in base:
            base = base.loc[base.Matricule.map(cle_matricule) != cle_matricule(ligne.Matricule)]
        groupes = []
        for critere in self.prop["pairs_ordre"]:
            if critere == "poste" and poste and self.col_poste:
                groupes.append(("poste", base.loc[base[self.col_poste] == key(poste)]))
            elif critere == "niveau":
                groupes.append(("niveau", base.loc[base.Niveau == key(niveau)]))
        debut = f"même {' + '.join(entites)} et " if entites else ""
        for niveau_pairs, groupe in groupes:
            if len(groupe) >= minimum:
                q10, q25, q75, q90 = groupe.Fixe_Annuel_MAD.quantile([.1, .25, .75, .9]).tolist()
                # Les salaires des pairs servent au rang du salarié parmi eux (matrice pairs, 18/12/2026) ; ils ne
                # sortent pas du moteur.
                return {"niveau": niveau_pairs, "count": len(groupe), "p25": mad(q25), "p75": mad(q75),
                        "p10": mad(q10), "p90": mad(q90), "salaires": [mad(v) for v in groupe.Fixe_Annuel_MAD],
                        "scope": f"{debut}même {niveau_pairs}" + (f" ({' · '.join(valeurs)})" if valeurs else "")}
        return {**vide, "count": max((len(g) for _, g in groupes), default=0),
                "scope": prop.PERIMETRES["sans_pairs"].format(minimum)}

    @staticmethod
    def _notes(payload):
        """Les notes de compétence et de performance (1 à 5) d'un profil de la page, None si inconnues."""
        def note(valeur, libelles):
            if valeur is None or str(valeur).strip() == "":
                return None
            valeur = libelles.get(sans_accent(valeur), str(valeur).replace(",", "."))
            try:
                valeur = math.floor(float(valeur) + 0.5)
            except ValueError:
                return None
            return valeur if 1 <= valeur <= 5 else None
        return note(payload.get("Competence_N1"), COMPETENCES), note(payload.get("Performance_N1"), PERFORMANCES)

    def _proposition(self, payload, profile, band_mad, ligne, poste, regression):
        """La proposition salariale d'un profil (voir proposition.py). Pour un salarié : son salaire actuel, l'effet du
        changement de profil (Ŷ cible − Ŷ actuel) et ses propres N1 / N2. Pour un nouveau collaborateur : le salaire
        prédit sert d'ancre modèle et il n'y a pas de plancher."""
        alpha = prop.calculer_alpha(self.prop, *self._notes(payload))
        pairs = self._pairs_proposition(ligne, payload.get("entite"), profile["niveau"], poste)
        if ligne is not None:
            promotion = not (ligne.Job_Family == profile["job_family"] and ligne.Niveau == profile["niveau"])
            effet = regression.get("effet")
            return prop.calculer(self.prop, alpha, band_mad, pairs, actuel=mad(float(ligne.Fixe_Annuel_MAD)),
                                 effet=effet, promotion=promotion, y_cible=regression.get("predicted"),
                                 y_actuel=regression.get("base"))
        return prop.calculer(self.prop, alpha, band_mad, pairs, predit=regression.get("predicted"))

    @staticmethod
    def _en_mad(montants):
        return None if montants is None else {c: mad(v) for c, v in montants.items()}

    def _profil_paie(self, age=None, grade=None, exo_ir=None):
        """Le profil du calcul de paie : celui de config/paie.yaml, avec l'âge de la personne quand il est connu,
        et depuis le 10/12/2026 la classe et l'échelon tirés de son grade (paie.lire_grade, 0602 = classe 6,
        échelon 02). Sans grade, la classe de config/paie.yaml. Un grade illisible : ValueError.
        Depuis le 16/12/2026, l'exonération d'IR (O / N, voir lire_exo_ir) : O, l'IR vaut 0 comme dans l'Excel
        (l'IR théorique reste calculé) ; vide, le réglage de config/paie.yaml."""
        profil = self.paie_profil
        exo = lire_exo_ir(exo_ir)
        if exo is not None:
            profil = dataclasses.replace(profil, exo_ir=exo)
        if age is not None and not pd.isna(age):
            profil = dataclasses.replace(profil, age=float(age))
        lu = paie.lire_grade(grade)
        if lu is not None:
            profil = dataclasses.replace(profil, classe=lu[1], echelon=lu[2])
        return profil

    def simuler(self, payload):
        """La situation cible : les montants recalculés quand on change le salaire annuel de référence, le FR ou
        l'IV mensuel (voir calcul_simple). Les montants arrivent et repartent en MAD.
        Le niveau de la cible donne le taux du bonus cible ; l'âge et le grade (facultatifs), la retraite
        complémentaire du calcul de paie.
        Le brut de la cible (décision du 16/12/2026, au soir) : la référence reçue (le salaire proposé, qui contient
        déjà le FR et l'IV du salarié) moins le FR et l'IV DE DÉPART (fr_depart, iv_depart : ceux du salarié, 0 pour
        un nouveau collaborateur). Ensuite, un FR ou un IV modifié S'AJOUTE : le brut ne bouge pas et la référence
        suit, comme dans le simulateur Excel quand on change la case C4 ou C5. Pourquoi : une indemnité se verse en
        plus du salaire de base, on ne baisse pas le salaire de base pour la payer. Exemple : référence 151 961 sans FR
        ni IV -> brut 151 961 ; IV passé à 1 000 par mois -> brut 151 961, référence 163 961, net global +1 000."""
        if not isinstance(payload, dict):
            raise ValueError("La simulation doit être un objet.")
        fr = number(payload.get("fr_mensuel"), "FR mensuel", optional=True)
        iv = number(payload.get("iv_mensuel"), "IV mensuel", optional=True)
        profil = self._profil_paie(number(payload.get("age"), "Âge", optional=True), payload.get("grade"),
                                   payload.get("exo_ir"))
        reference = number(payload.get("reference"), "Salaire annuel de référence")
        fr_depart = number(payload.get("fr_depart"), "FR mensuel de départ", optional=True)
        iv_depart = number(payload.get("iv_depart"), "IV mensuel de départ", optional=True)
        brut = reference - ((fr_depart or 0) + (iv_depart or 0)) * 12
        if brut <= 0:
            raise ValueError("Le FR et l'IV de départ dépassent le salaire annuel de référence : "
                             "le salaire annuel de base serait nul ou négatif.")
        # Le brut ne bouge pas avec le FR et l'IV : la référence de la cible = ce brut + le FR et l'IV de la cible.
        reference = brut + ((fr or 0) + (iv or 0)) * 12
        # Un salaire net mensuel global tapé (net + FR + IV, depuis le 09/12/2026) : on cherche le brut annuel qui le
        # donne, avec le FR et l'IV de la cible (paie.net_vers_brut, la recherche de la macro « Brut depuis net »).
        # La référence de la cible devient ce brut + FR et IV annuels. Sans le simulateur, à l'envers :
        # (global − FR − IV) × 12 / NET_SUR_BRUT.
        net = number(payload.get("net_global"), "Salaire net mensuel global", optional=True)
        # Un brut annuel tapé (demande du 16/12/2026) : la référence de la cible devient ce brut + le FR et l'IV en
        # place, et tout le reste (cotisations, IR, net, salaire social) se calcule à partir de lui.
        brut_tape = number(payload.get("brut"), "Salaire annuel de base (brut)", optional=True)
        if brut_tape is not None and net is None:
            reference = brut_tape + ((fr or 0) + (iv or 0)) * 12
        if net is not None:
            if net <= (fr or 0) + (iv or 0):
                raise ValueError("Le net global doit dépasser le FR et l'IV mensuels.")
            if self.paie_parametres is None:
                brut = (net - (fr or 0) - (iv or 0)) * 12 / NET_SUR_BRUT
            else:
                brut = paie.net_vers_brut(self.paie_parametres, net, fr, iv, profil)
            reference = brut + ((fr or 0) + (iv or 0)) * 12
        resultat = calcul_simple(reference, fr, iv, self._taux(payload.get("niveau")), self.paie_parametres, profil)
        return {**resultat, "net_impose": net is not None, "brut_impose": brut_tape is not None and net is None}

    def _noms(self, table):
        """Le nom de chaque salarié, écrit « Nom Prénom ». Pourquoi chercher plusieurs colonnes : selon le
        fichier, ils sont dans une seule colonne (« Nom ») ou dans deux (« Nom », « Prénom »). Les
        majuscules, les accents, les espaces et les « _ » ne comptent pas pour les reconnaître. Une case
        vide ne donne rien."""
        colonnes = [c for c in table.columns if str(c).lower().replace("é", "e").replace("_", "").replace(" ", "") in NOMS]
        return table[colonnes].apply(lambda ligne: " ".join(key(v) for v in ligne if not pd.isna(v)).strip(), axis=1)             if colonnes else pd.Series("", index=table.index)

    def _table_recherche(self):
        """De quoi chercher un salarié pendant la frappe : son matricule, son nom, son métier et son niveau,
        et un texte sans accent ni majuscule où chercher. Fait une fois au démarrage."""
        base = self.regression_base
        if "Matricule" not in base:
            return None
        table = pd.DataFrame({"matricule": base.Matricule.map(key), "nom": self._noms(base),
                              "detail": base.Job_Family.astype(str) + " · Niveau " + base.Niveau.astype(str)})
        table["cle"] = (table.matricule + " " + table.nom).map(sans_accent)
        return table

    def matricules(self, texte, limite=50):
        """Les salariés à proposer pendant la frappe : ceux dont le matricule, le nom ou le prénom contient
        le texte tapé, sans tenir compte des majuscules ni des accents. Ceux dont le matricule commence par
        ce texte passent en premier, puis l'ordre alphabétique. Pourquoi « contient » : taper « 45 » suffit
        pour se voir proposer Mat00045. Pourquoi limite : la liste de la page défile, mais inutile
        d'en envoyer des milliers. Chaque proposition : matricule, nom (vide si le fichier ne le donne
        pas) et « métier · niveau », pour reconnaître la bonne personne."""
        cle = sans_accent(key(texte))
        if not cle or self.recherche is None:
            return {"matricules": []}
        # Un texte tout en chiffres se cherche sans ses zéros du début (voir cle_matricule) : 00012345 trouve
        # le matricule 12345 qu'Excel a lu comme un nombre, et toujours 00012345 s'il est écrit en texte.
        if cle.isdigit() and cle.lstrip("0"):
            cle = cle.lstrip("0")
        trouves = self.recherche[self.recherche.cle.str.contains(cle, regex=False)]
        debut = trouves.matricule.map(lambda m: sans_accent(m).lstrip("0")).str.startswith(cle.lstrip("0") or cle)
        trouves = trouves.assign(debut=~debut).sort_values(["debut", "matricule"])
        return {"matricules": trouves.head(limite)[["matricule", "nom", "detail"]].to_dict("records")}

    def salarie(self, matricule):
        """La vue par salarié : pour un matricule, son profil (de quoi remplir le formulaire de la page),
        son salaire réel (en MAD), sa position dans la grille et ce que la détection dit de lui.
        Le salaire prédit n'est pas calculé ici : pour un salarié qu'on connaît, la situation actuelle est
        celle du fichier. La page le demande seulement quand une case du profil est modifiée (situation
        cible), exactement comme pour un profil saisi à la main."""
        cle = cle_matricule(matricule)
        if not cle:
            raise ValueError("Saisir un matricule.")
        base = self.regression_base
        if "Matricule" not in base:
            raise ValueError("Le fichier des salariés n'a pas de colonne Matricule.")
        lignes = base.loc[base.Matricule.map(cle_matricule) == cle]
        if lignes.empty:
            # Un salarié dont le salaire est illisible n'est pas gardé au démarrage : il n'est pas trouvé non plus.
            raise ValueError(f"Matricule introuvable : {key(matricule)}.")
        ligne = lignes.iloc[0]

        def nombre(valeur):
            valeur = pd.to_numeric(valeur, errors="coerce")
            return None if pd.isna(valeur) or not math.isfinite(valeur) else round(float(valeur), 2)

        # L'entité (la plus fine du fichier) fait partie du profil : elle choisit les comparables.
        entite_cle = key(ligne.get(self.col_entite)) if self.col_entite else ""
        profil = {"job_family": ligne.Job_Family, "niveau": ligne.Niveau, "seniority": nombre(ligne.get("Anciennete")),
                  "entite": entite_cle}
        # Le grade de paie (depuis le 10/12/2026, colonne Grade, facultative) : il donne la classe du calcul de
        # paie. Un grade illisible dans le fichier ne bloque pas la fiche : la case reste vide, et le calcul prend
        # la classe de config/paie.yaml, comme sans grade.
        try:
            grade = paie.lire_grade(ligne.get("Grade"))
        except ValueError:
            grade = None
        profil["grade"] = grade[0] if grade else ""
        # L'exonération d'IR (depuis le 16/12/2026, colonne Exo_IR, facultative), écrite O ou N dans la case du
        # profil. Illisible ou vide dans le fichier : la case reste vide (réglage de config/paie.yaml, non).
        try:
            exo = lire_exo_ir(ligne.get("Exo_IR"))
        except ValueError:
            exo = None
        profil["exo_ir"] = "" if exo is None else "O" if exo else "N"
        for field in self.fields:
            valeur = ligne.get(field["name"])
            if field["kind"] == "choice":
                # Une case vide du fichier se choisit par « Inconnu », comme dans le formulaire.
                if field["name"] == "Competence_N1":
                    # La note du fichier (1 à 5, déjà préparée) s'écrit avec son libellé.
                    profil[field["name"]] = LIBELLES_COMPETENCE[int(valeur) - 1]
                else:
                    profil[field["name"]] = "Inconnu" if pd.isna(valeur) else key(valeur)
            else:
                valeur = nombre(valeur)
                # Pourquoi borner : l'arrondi à 2 chiffres peut faire dépasser d'un cheveu le plus grand
                # nombre du fichier, et le formulaire refuserait alors la valeur du salarié lui-même.
                profil[field["name"]] = None if valeur is None else min(max(valeur, field["min"]), field["max"])
        salaire = float(ligne.Fixe_Annuel_MAD)
        mid = nombre(ligne.get("Mid"))
        entite = ligne.get("Entite_N1")
        # Le nom et le prénom, pour les écrire au-dessus du profil. Rien si le fichier ne les donne pas.
        nom = self._noms(lignes.iloc[:1]).iloc[0]
        # La situation actuelle : le salaire du fichier et les deux montants mensuels, avec ce qui s'en
        # déduit (calcul_simple). Pas de salaire prédit ici : pour un salarié qu'on connaît, le salaire
        # actuel est celui du fichier. Le salaire prédit sert à la situation cible (profil modifié) et au
        # nouveau collaborateur.
        poste = ligne.get(self.col_poste) if self.col_poste else None
        # Son FR et son IV mensuels (règle du 02/12/2026) : ceux du fichier s'il les donne ; sinon le barème de son
        # code poste ; sinon 0 (poste sans barème). Pourquoi 0 et non « non renseigné » : un poste qui n'est pas
        # dans le barème n'a pas de FR ni d'IV (sa décision). source dit d'où vient chaque montant.
        bareme = self.bareme.get(key(poste)) if poste is not None and self.col_poste == "Code_Poste" else None
        montants, sources = {}, {}
        for nom_col, rang, cle_montant in (("FR_Mensuel", 1, "fr"), ("IV_Mensuel", 0, "iv")):
            valeur = nombre(ligne.get(nom_col))
            if valeur is not None:
                montants[cle_montant], sources[cle_montant] = valeur, "fichier"
            elif bareme is not None:
                montants[cle_montant], sources[cle_montant] = bareme[rang] or 0, "barème"
            else:
                montants[cle_montant], sources[cle_montant] = 0, "sans barème"
        fr, iv = montants["fr"], montants["iv"]
        # Le salaire du fichier est sa référence (SAR) : calcul_simple en retire le FR et l'IV pour trouver son brut.
        try:
            actuelle = calcul_simple(mad(salaire), fr, iv, self._taux(ligne.Niveau), self.paie_parametres,
                                     self._profil_paie(pd.to_numeric(ligne.get("Age"), errors="coerce"), profil["grade"],
                                                       profil["exo_ir"]))
        except ValueError as erreur:
            raise ValueError(f"Matricule {key(ligne.Matricule)} : {erreur}") from None
        # Ses comparables aujourd'hui : même entité et même poste, sinon même entité et même niveau, sans lui.
        comparables = self._comparables(entite_cle, ligne.Niveau, poste, ligne.Matricule)
        # La proposition sans changement de profil (revue annuelle) : pas de saut de poste, S_ML = salaire actuel.
        band_actuelle = self._en_mad(self._reference(self.bands, {"job_family": ligne.Job_Family, "niveau": ligne.Niveau}, ["Min", "Mid", "Max"]))
        # Ŷ actuel, pour écrire la formule de l'ancre modèle (Ŷ cible = Ŷ actuel : le profil ne change pas).
        try:
            y_actuel = mad(self._predire(profil)[3]["predicted"])
        except ValueError:
            y_actuel = None
        proposition = self._proposition(profil, {"job_family": ligne.Job_Family, "niveau": ligne.Niveau}, band_actuelle,
                                        ligne, poste, {"effet": 0, "predicted": y_actuel, "base": y_actuel})
        return {"proposition": proposition, "matricule": key(ligne.Matricule), "nom": nom or None,
                "entite": None if pd.isna(entite) else str(entite), "profile": profil,
                "salary": mad(salaire), "mid": mad(mid), "compa": round(salaire / mid, 2) if mid else None,
                # La grille de son poste, pour la figure (MAD).
                "band": self._en_mad(self._reference(self.bands, {"job_family": ligne.Job_Family, "niveau": ligne.Niveau}, ["Min", "Mid", "Max"])),
                # Le FR et l'IV ont toujours une valeur depuis le 02/12/2026 (barème, sinon 0) ; fr_source et
                # iv_source disent d'où elle vient : « fichier », « barème » ou « sans barème ».
                "fr_renseigne": True, "iv_renseigne": True, "fr_source": sources["fr"], "iv_source": sources["iv"],
                "actuelle": actuelle,
                "comparables": comparables,
                "detection": self._detection(cle), "detection_loading": not self.detection_prete}

    def _detection(self, cle):
        """Ce que la détection dit du salarié : sa priorité, son score, la recommandation et les raisons,
        écrites en clair. None si la détection n'a pas de ligne pour lui."""
        ligne = self.detection.get(cle)
        if ligne is None:
            return None

        def nombre(colonne):
            valeur = pd.to_numeric(ligne.get(colonne), errors="coerce")
            return None if pd.isna(valeur) or not math.isfinite(valeur) else round(float(valeur), 2)

        def texte(colonne):
            valeur = ligne.get(colonne)
            return None if valeur is None or pd.isna(valeur) else str(valeur).strip()

        priorite = texte("Severity")
        # Les raisons sont écrites à la suite, séparées par « & ».
        raisons = [raison_en_clair(r) for r in (texte("Reason_Principale") or "").split(" & ") if r.strip()]
        reco = texte("Reco")
        return {"severity": priorite, "label": PRIORITES.get(priorite, priorite), "score": nombre("RiskScore"),
                "reco": RECOS.get(reco, reco), "cost": mad(ligne.get("Cout_Ajustement")) or None, "reasons": raisons,
                "peers": nombre("Cohort_Size"), "peer_median": mad(ligne.get("Cohort_Median"))}

    def _read_inputs(self, payload):
        """Les champs du profil saisis dans la page, contrôlés : un choix doit être une valeur du
        fichier des salariés, un nombre doit rester entre ses bornes. Un champ vide est simplement
        absent : le résultat dit alors lesquels manquent pour le salaire prédit."""
        inputs = {}
        for field in self.fields:
            raw = payload.get(field["name"])
            if raw is None or str(raw).strip() == "":
                continue
            if field["kind"] == "choice":
                if key(raw) not in field["options"]:
                    raise ValueError(f"{field['label']} : valeur inconnue.")
                inputs[field["name"]] = field["options"][key(raw)]
            else:
                value = number(raw, field["label"])
                if not field["min"] <= value <= field["max"]:
                    raise ValueError(f"{field['label']} : saisir une valeur entre {field['min']:g} et {field['max']:g}.")
                inputs[field["name"]] = value
        return inputs

    def _regression(self, profile, band, market, inputs):
        # Le résultat de la page : le salaire que le modèle prédit pour le profil saisi, avec la grille et
        # le marché du métier + niveau choisis, et la fourchette où tombent 9 salariés sur 10 qui ont ce profil.
        # missing : les champs encore vides, que la page demande de remplir.
        # education_unknown : le niveau d'études du profil est non déterminé ; la page l'écrit sous le résultat.
        # performance_unknown : pareil pour la performance N-1, quand elle est inconnue.
        result = {"predicted": None, "low": None, "high": None, "missing": [], "education_unknown": False,
                  "performance_unknown": False, "available": self.regression is not None}
        if self.regression is None:
            return result
        missing = ([] if profile["seniority"] is not None else ["Ancienneté"]) + [
            f["label"] for f in self.fields if f["name"] not in inputs]
        if missing:
            return {**result, "missing": missing}
        ligne = pd.DataFrame([{"Niveau": profile["niveau"], "Mid": band["Mid"] if band else np.nan,
                               "Ratio_Grille_Marche": band["Mid"] / market["Median"] if band and market else np.nan,
                               "Anciennete": profile["seniority"], **inputs}])
        if "Niveau_Etude_Max" in ligne:
            ligne["Rang_Etude_Max"] = rang_etude(ligne["Niveau_Etude_Max"])
        # Les mêmes colonnes qu'à l'apprentissage, dans le même ordre. Un niveau d'études non déterminé ou
        # une performance inconnue restent vides (VIDE_ACCEPTE) : rien n'est mis à leur place, le modèle
        # prédit sans cette information, et la page le signale.
        X = tableau_m5(ligne)[self.regression["colonnes"]]
        vides = [c for c in VIDE_ACCEPTE if c in X and bool(X[c].isna().iloc[0])]
        result["education_unknown"] = "Rang_Etude_Max" in vides
        result["performance_unknown"] = "Rang_Performance" in vides
        # Pas de grille pour ce métier + niveau (ou pas de marché) : une case reste vide, pas de
        # prédiction. Pourquoi le vérifier ici : le gradient boosting accepte une case vide et
        # répondrait quand même.
        if not X.drop(columns=vides).notna().all(axis=1).iloc[0]:
            return result
        # Le modèle prédit le logarithme du salaire : on revient au salaire par l'exponentielle. La
        # fourchette se pose autour, en proportion.
        log_salaire = float(self.regression["modele"].predict(X)[0])
        bas, haut = self.regression["fourchette"]
        return {**result, "predicted": round(math.exp(log_salaire), 2),
                "low": round(math.exp(log_salaire + bas), 2), "high": round(math.exp(log_salaire + haut), 2)}
