"""Le calcul de paie du « Simulateur de Salaire V2 » (Excel), refait en Python (demande du 09/12/2026).

Pourquoi : jusqu'ici, le net mensuel de l'aide à la décision était un simple pourcentage du brut
(NET_SUR_BRUT dans engine.py, « calcul provisoire »). Ce fichier refait le vrai calcul, celui de la feuille
Simulateur_Indiv du simulateur : brut, cotisations salariales, frais professionnels, net imposable, IR, net,
charges patronales et coût employeur.

L'Excel reste la référence des taux : les paramètres (CNSS, CMIM, CIMR, assurances, barème IR, frais
professionnels) sont lus dans ses onglets Param_Social, Param_IR et Param_FraisPro. Quand la loi change, on
modifie l'Excel, pas ce fichier. Les formules, elles, sont recopiées ici une par une, avec le nom de la cellule
Excel en commentaire, pour pouvoir les comparer.

Le fichier Excel n'est pas envoyé sur GitHub (il porte les taux propres à l'entreprise) : il se dépose dans
input/ sous le nom donné par config/paie.yaml. Sans lui, l'aide à la décision garde le calcul provisoire.

Exemple (celui de la fiche Excel) : brut annuel 200 000, FR 2 000 / mois, IV 1 000 / mois, classe 6, 39 ans,
titulaire, 2026 -> cotisations salariales 2 393,57, IR 1 834,05, net 12 439,05, net global 15 439,05,
charges patronales 4 878,68 par mois, coût employeur 294 544,11 par an."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path("config") / "paie.yaml"


@dataclass
class Profil:
    """Ce que le calcul lit en plus du brut, du FR et de l'IV. Les valeurs par défaut viennent de
    config/paie.yaml (profil_defaut). classe = les deux premiers chiffres du grade Excel (06 pour 0602) : celle
    du grade de la personne quand il est connu (lire_grade), sinon celle de config/paie.yaml."""
    classe: int = 6
    age: float = 35
    titulaire: bool = True
    etranger: bool = False
    exo_ir: bool = False
    # 0, 1 ou 2 ; None = choisie selon l'âge, comme la case vide de l'Excel.
    option_retraite: int | None = None
    annee: int = 2026
    # L'échelon (les deux derniers chiffres du grade, 02 pour 0602), depuis le 10/12/2026. Gardé pour être
    # affiché, mais le calcul ne s'en sert pas : l'Excel non plus (seule la classe y compte).
    echelon: str | None = None


def lire_grade(valeur):
    """Le grade de paie, écrit comme dans le simulateur Excel : 4 chiffres, la classe puis l'échelon (0602 =
    classe 6, échelon 02). Demande du 10/12/2026 : le grade est une colonne à part du fichier des salariés, à
    côté du niveau (ce ne sont pas la même chose).
    Renvoie (grade sur 4 chiffres, classe, échelon), ou None pour une case vide.
    Pourquoi accepter 602 : Excel enlève le 0 de tête d'un grade saisi comme un nombre ; on le remet.
    ValueError si ce n'est pas un grade (lettres, plus de 4 chiffres, classe 00)."""
    if valeur is None or (isinstance(valeur, float) and valeur != valeur):
        return None
    if isinstance(valeur, (int, float)):
        if float(valeur) != int(valeur):
            raise ValueError(f"Grade illisible : {valeur}. Attendu : 4 chiffres, par exemple 0602.")
        texte = str(int(valeur))
    else:
        texte = str(valeur).strip().replace(" ", "")
    if texte == "":
        return None
    if not texte.isdigit() or len(texte) > 4:
        raise ValueError(f"Grade illisible : {valeur}. Attendu : 4 chiffres, par exemple 0602.")
    texte = texte.zfill(4)
    classe = int(texte[:2])
    if classe == 0:
        raise ValueError(f"Grade illisible : {valeur}. La classe (les deux premiers chiffres) ne peut pas être 00.")
    return texte, classe, texte[2:]


@dataclass
class Parametres:
    """Les paramètres lus dans l'Excel : social (nom -> valeur, sans le préfixe Soc_), le barème IR par année
    (liste de tranches mensuelles) et les frais professionnels par année."""
    social: dict
    bareme_ir: dict
    frais_pro: dict
    source: str = ""
    annees: list = field(default_factory=list)


def lire_parametres(chemin):
    """Lit les trois onglets de paramètres du simulateur Excel (.xlsm ou .xlsx). Lecture seule : les macros
    ne sont ni lues ni lancées."""
    from openpyxl import load_workbook

    classeur = load_workbook(chemin, read_only=True, data_only=True)

    def lignes(onglet):
        feuille = classeur[onglet]
        rangs = list(feuille.iter_rows(values_only=True))
        entetes = [str(e).strip() if e is not None else "" for e in rangs[0]]
        return [dict(zip(entetes, r)) for r in rangs[1:] if any(v is not None for v in r)]

    social = {str(r["Parametre"]).strip(): float(r["Valeur"]) for r in lignes("Param_Social")
              if r.get("Parametre") and r.get("Valeur") is not None}
    bareme = {}
    for r in lignes("Param_IR"):
        bareme.setdefault(int(r["Annee"]), []).append(
            (float(r["PlafondBas_Mensuel"]), float(r["Plafond_Mensuel"]), float(r["Taux"]), float(r["Deduction_Mensuelle"])))
    frais = {int(r["Annee"]): {"mode": str(r["Mode"]).strip(), "taux_bas": float(r["Taux_Bas"]),
                               "seuil_annuel": float(r["Seuil_Annuel"]), "taux_haut": float(r["Taux_Haut"]),
                               "taux_unique": float(r["Taux_Unique"]), "plafond_annuel": float(r["Plafond_Annuel"])}
             for r in lignes("Param_FraisPro")}
    classeur.close()
    return Parametres(social, bareme, frais, source=Path(chemin).name, annees=sorted(bareme))


def lire_config(root=ROOT):
    """config/paie.yaml : le nom du fichier Excel et le profil par défaut. Renvoie (paramètres ou None,
    profil par défaut). None si le fichier Excel n'est pas dans input/ : le calcul provisoire reste."""
    root = Path(root)
    chemin_config = root / CONFIG
    config = yaml.safe_load(chemin_config.read_text(encoding="utf-8")) if chemin_config.exists() else {}
    defaut = Profil(**(config.get("profil_defaut") or {}))
    fichier = root / "input" / config.get("fichier", "Simulateur_de_Salaire_V2.xlsm")
    if not fichier.exists():
        return None, defaut
    return lire_parametres(fichier), defaut


def _borne(valeur, plancher, plafond):
    return min(max(valeur, plancher), plafond)


def brut_vers_net(p, brut_annuel, fr_mensuel=0, iv_mensuel=0, profil=None):
    """Le calcul de la feuille Simulateur_Indiv, en mensuel (colonne G de l'Excel). Montants en MAD, non
    arrondis. Renvoie un dictionnaire : les étapes (brut imposable, assiettes, frais pro, net imposable), les
    cotisations salariales et patronales ligne par ligne, l'IR et les trois nets."""
    profil = profil or Profil()
    s = p.social
    if profil.annee not in p.bareme_ir or profil.annee not in p.frais_pro:
        raise ValueError(f"Pas de barème IR ou de frais professionnels pour {profil.annee} dans le simulateur.")
    fr, iv = fr_mensuel or 0, iv_mensuel or 0

    # Retraite complémentaire (G6 à G8).
    retraite_on = profil.classe >= 7 or (profil.titulaire and profil.age >= s["Retraite_Compl_Age_Seuil_Lt7"])
    option = profil.option_retraite
    if option is None:
        option = 0 if profil.age < 50 else 1 if profil.age <= 55 else 2
    if profil.classe >= 7:
        if not profil.titulaire:
            taux_retraite = 0.0
        else:
            taux_retraite = (s["Retraite_Compl_Taux_Defaut"], s["Retraite_Compl_Taux_Option1"], s["Retraite_Compl_Taux_Option2"])[option]
            if profil.classe >= 8:
                taux_retraite += (s["Retraite_Compl_Suppl_Defaut"], s["Retraite_Compl_Suppl_Defaut"], s["Retraite_Compl_Suppl_Option2"])[option]
    else:
        taux_retraite = s["Retraite_Compl_Taux_Classe_Lt7"] if retraite_on else 0.0

    # Brut et assiettes (G12 à G30).
    brut = brut_annuel / 12
    transport = s["Prime_Transport_Mensuelle"]
    imposable = brut - transport                                                     # G16 / G18
    base_cnss = _borne(brut - s["CNSS_Abattement_Mensuel"], 0, s["CNSS_Plafond_Mensuel"])  # G20
    base_cmim = _borne(imposable, s["CMIM_Plancher_Mensuel"], s["CMIM_Plafond_Mensuel"])   # G22
    base_cmim_compl = _borne(imposable, s["CMIM_Compl_Plancher_Mensuel"], s["CMIM_Compl_Plafond_Mensuel"])  # G24
    base_cimr = imposable                                                            # G26
    # Les deux assiettes de la CNSS patronale sont annuelles dans l'Excel (G19 et G29), divisées par 12 à la fin.
    base_cnss_an = _borne(brut_annuel - s["CNSS_Abattement_Annuel"], 0, s["CNSS_Plafond_Annuel"])  # G19
    base_cnss_patr_an = brut_annuel - transport * 12                                 # G29

    # Cotisations salariales (G36 à G42).
    cnss = base_cnss * s["CNSS_Taux_Salarial"]
    mutuelle = base_cmim * s["CMIM_Taux_Salarial"]
    assurances = (base_cimr * s["Assurance_Taux_CNSS_Hors_Plafond"] + base_cmim_compl * s["Assurance_Taux_CMIM_Compl"]
                  + s["Assurance_Forfait_1"] + s["Assurance_Forfait_2"])
    cimr = 0.0 if profil.etranger else base_cimr * s["CIMR_Taux_Salarial"]
    retraite = imposable * taux_retraite if retraite_on else 0.0                    # G35 / 12
    solidarite = s["Fonds_Solidarite_Mensuel"]
    salariales = {"cnss": cnss, "mutuelle": mutuelle, "assurances": assurances, "cimr": cimr,
                  "retraite_complementaire": retraite, "fonds_solidarite": solidarite}

    # Cotisations patronales (G43 à G49).
    cnss_patr = (base_cnss_patr_an * s["CNSS_Patr_Taux_1"] + base_cnss_an * s["CNSS_Patr_Taux_2"]
                 + base_cnss_patr_an * s["CNSS_Patr_Taux_3"] + base_cnss_an * s["CNSS_Patr_Taux_4"]) / 12
    assurances_patr = (base_cimr * s["Patr_Assurance_Taux_1"] * (1 + s["Patr_Assurance_Majoration_1"])
                       + base_cimr * s["Patr_Assurance_Taux_2"] * (1 + s["Patr_Assurance_Majoration_2"])
                       + base_cimr * s["Patr_Assurance_Taux_3"] * (1 + s["Patr_Assurance_Majoration_3"])
                       + base_cmim_compl * s["Assurance_Taux_CMIM_Compl"] * (1 + s["Patr_Assurance_CMIM_Compl_Majoration"])
                       + s["Assurance_Forfait_1"] * s["Patr_Assurance_Forfait_1_Taux"] + s["Patr_Assurance_Forfait_TFP"])
    patronales = {"cnss": cnss_patr, "mutuelle": mutuelle, "assurances": assurances_patr,
                  "cimr": 0.0 if profil.etranger else cimr * s["CIMR_Ratio_Patronal"],
                  "retraite_complementaire": retraite, "fonds_solidarite": solidarite}

    # Frais professionnels (G50 à G57) : le seuil s'applique au mensuel (seuil annuel / 12), comme dans l'Excel.
    f = p.frais_pro[profil.annee]
    if f["mode"] == "unique":
        frais = min(imposable * f["taux_unique"], f["plafond_annuel"] / 12)
    else:
        taux = f["taux_bas"] if imposable <= f["seuil_annuel"] / 12 else f["taux_haut"]
        frais = min(imposable * taux, f["plafond_annuel"] / 12)

    # Net imposable (G59) : le fonds de solidarité n'est pas déduit, comme dans l'Excel.
    net_imposable = imposable - frais - (cnss + mutuelle + assurances + cimr + retraite)

    # IR (G60, G62) : taux de la tranche × base − somme à déduire, arrondi au centime.
    ir_theorique = 0.0
    for bas, haut, taux, deduction in p.bareme_ir[profil.annee]:
        if bas < net_imposable <= haut:
            ir_theorique = round(net_imposable * taux - deduction, 2)
            break
    ir = 0.0 if profil.exo_ir else ir_theorique

    total_sal, total_patr = sum(salariales.values()), sum(patronales.values())
    net = brut - total_sal - ir                                                      # G64
    return {"brut_mensuel": brut, "brut_imposable_mensuel": imposable, "frais_pro_mensuels": frais,
            "net_imposable_mensuel": net_imposable, "ir_mensuel": ir, "ir_theorique_mensuel": ir_theorique,
            "taux_retraite_complementaire": taux_retraite if retraite_on else 0.0,
            "cotisations_salariales": salariales, "cotisations_patronales": patronales,
            "total_salarial_mensuel": total_sal, "total_patronal_mensuel": total_patr,
            "net_mensuel": net,                                                      # G64
            "net_bulletin": net + fr,                                                # G66
            "net_global": net + fr + iv,                                             # G65
            "cout_employeur_annuel": brut_annuel + (fr + iv) * 12 + total_patr * 12}  # G70


def net_vers_brut(p, net_global_vise, fr_mensuel=0, iv_mensuel=0, profil=None, tolerance=0.0001, iterations=80):
    """Le brut annuel qui donne un net mensuel global visé : la même recherche par moitiés que la macro
    « Brut depuis net » (entre 0 et 10 millions, 80 essais au plus, à 0,0001 MAD près). Le net monte toujours
    avec le brut, d'où la recherche par moitiés. ValueError si aucun brut ne convient (net visé plus bas que le
    FR + l'IV, par exemple)."""
    bas, haut, milieu, net = 0.0, 10_000_000.0, 0.0, None
    for _ in range(iterations):
        milieu = (bas + haut) / 2
        net = brut_vers_net(p, milieu, fr_mensuel, iv_mensuel, profil)["net_global"]
        if abs(net - net_global_vise) <= tolerance:
            break
        if net < net_global_vise:
            bas = milieu
        else:
            haut = milieu
    if net is None or abs(net - net_global_vise) > 0.01:
        raise ValueError("Net visé hors de portée : aucun brut ne convient.")
    return milieu
