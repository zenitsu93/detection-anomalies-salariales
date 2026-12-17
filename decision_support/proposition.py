"""La proposition salariale (demande du 04/12/2026) : trois ancres (modèle, pairs, grille), pondérées puis bornées.

Le calcul est en deux blocs séparés :
- le bloc 0, α (de 0 à 1) : la place du salarié entre le bas et le haut des pairs et de la grille. Il vient de
  sa compétence N-1 et de sa performance N-1, par une matrice exacte (option A) ou par un barème pondéré
  (option B). Ses règles sont dans config/proposition.yaml, pas ici : on peut les calibrer avec les RH sans
  toucher au moteur ;
- le moteur : les trois ancres, leurs poids et le bornage. Il ne change pas quand α change.

Tous les montants de ce fichier sont en MAD par an."""

from pathlib import Path

import yaml

# Les valeurs par défaut, si config/proposition.yaml manque ou n'a pas une clé. Les mêmes que le fichier livré.
DEFAUT = {
    "alpha_methode": "matrice",
    "alpha_defaut": 0.5,
    "matrice_alpha": {c: [round(0.5 * (c - 1) / 4 + 0.5 * p / 4, 3) for p in range(5)] for c in range(1, 6)},
    "bareme_competence": [0.0, 0.25, 0.5, 0.75, 1.0],
    "bareme_performance": [0.0, 0.25, 0.5, 0.75, 1.0],
    "poids_competence": 0.5,
    "poids_performance": 0.5,
    "pairs_minimum": 5,
    "pairs_entites": ["Entite_N1", "Entite_N2"],
    "pairs_ordre": ["poste", "niveau"],
    "poids": {"poste": [0.40, 0.40, 0.20], "niveau": [0.50, 0.20, 0.30], "sans_pairs": [0.60, 0.00, 0.40]},
    "grille_haut": "Mid",
    "sml_sans_promotion": "garder",
    "augmentation": {
        "active": True, "reference": "Mid", "seuils": [-30, -20, -10, 10, 20, 30],
        "taux_central": 3.0, "differenciation": 1.3, "deceleration": 1.4,
        "note_centrale": 3, "note_defaut": 3, "plafond": 10.0,
    },
}
# Les noms des colonnes de la matrice d'augmentation, de la plus basse à la plus haute dans la grille.
COLONNES = ["très décalé −−", "très décalé −", "décalé −", "équité", "décalé +", "très décalé +", "très décalé ++"]
# Comment écrire le niveau des pairs retenus.
PERIMETRES = {"poste": "même entité N1 + N2 et même poste", "niveau": "même entité N1 + N2 et même niveau",
              "sans_pairs": "moins de {} pairs : pas d'ancre pairs"}


def lire_config(root):
    """Le référentiel de config/proposition.yaml, complété par les valeurs par défaut, et contrôlé : une erreur
    de saisie dans le fichier doit arrêter l'interface au démarrage avec un message clair, pas donner un
    chiffre faux plus tard."""
    chemin = Path(root) / "config" / "proposition.yaml"
    lu = yaml.safe_load(chemin.read_text(encoding="utf-8")).get("proposition", {}) if chemin.exists() else {}
    config = {**DEFAUT, **(lu or {})}
    config["poids"] = {**DEFAUT["poids"], **(config.get("poids") or {})}
    config["augmentation"] = {**DEFAUT["augmentation"], **(config.get("augmentation") or {})}
    controler(config)
    return config


def controler(config):
    if config["alpha_methode"] not in ("matrice", "bareme"):
        raise ValueError("proposition.yaml : alpha_methode vaut matrice ou bareme.")
    if config["grille_haut"] not in ("Mid", "Max"):
        raise ValueError("proposition.yaml : grille_haut vaut Mid ou Max.")
    if config["sml_sans_promotion"] not in ("garder", "retirer"):
        raise ValueError("proposition.yaml : sml_sans_promotion vaut garder ou retirer.")
    valeurs = [config["alpha_defaut"], config["poids_competence"], config["poids_performance"]]
    matrice = {int(k): v for k, v in config["matrice_alpha"].items()}
    if sorted(matrice) != [1, 2, 3, 4, 5] or any(len(ligne) != 5 for ligne in matrice.values()):
        raise ValueError("proposition.yaml : matrice_alpha a 5 lignes (compétence 1 à 5) de 5 valeurs (performance).")
    config["matrice_alpha"] = matrice
    for nom in ("bareme_competence", "bareme_performance"):
        if len(config[nom]) != 5:
            raise ValueError(f"proposition.yaml : {nom} a 5 valeurs (notes 1 à 5).")
        valeurs += config[nom]
    valeurs += [v for ligne in matrice.values() for v in ligne]
    if not all(0 <= float(v) <= 1 for v in valeurs):
        raise ValueError("proposition.yaml : α, les scores et les poids de compétence / performance vont de 0 à 1.")
    for cle, poids in config["poids"].items():
        if len(poids) != 3 or abs(sum(poids) - 1) > 1e-6 or min(poids) < 0:
            raise ValueError(f"proposition.yaml : poids.{cle} a 3 poids positifs (ML, Pairs, Grille) qui font 1.")
    if not isinstance(config["pairs_entites"], list):
        raise ValueError("proposition.yaml : pairs_entites est une liste de colonnes (ex. [Entite_N1, Entite_N2]).")
    if not config["pairs_ordre"] or any(c not in ("poste", "niveau") for c in config["pairs_ordre"]):
        raise ValueError("proposition.yaml : pairs_ordre contient poste et / ou niveau.")
    if int(config["pairs_minimum"]) < 1:
        raise ValueError("proposition.yaml : pairs_minimum vaut au moins 1.")
    aug = config["augmentation"]
    if aug["reference"] not in ("Mid", "cible"):
        raise ValueError("proposition.yaml : augmentation.reference vaut Mid ou cible.")
    seuils = [float(v) for v in aug["seuils"]]
    if len(seuils) != 6 or seuils != sorted(seuils) or seuils[2] > 0 or seuils[3] < 0:
        raise ValueError("proposition.yaml : augmentation.seuils a 6 seuils croissants en %, l'équité entre le 3e et le 4e.")
    if min(float(aug[c]) for c in ("taux_central", "differenciation", "deceleration", "plafond")) < 0:
        raise ValueError("proposition.yaml : les taux de augmentation sont positifs.")
    if aug["note_defaut"] not in (1, 2, 3, 4, 5) or aug["note_centrale"] not in (1, 2, 3, 4, 5):
        raise ValueError("proposition.yaml : augmentation.note_centrale et note_defaut vont de 1 à 5.")


def calculer_alpha(config, competence, performance):
    """Bloc 0 : α à partir de la note de compétence et de la note de performance (1 à 5, None si inconnue).
    Une note manquante : α par défaut, et la raison est écrite."""
    manque = [nom for nom, note in (("compétence N-1", competence), ("performance N-1", performance))
              if note not in (1, 2, 3, 4, 5)]
    base = {"competence": competence, "performance": performance, "methode": config["alpha_methode"]}
    if manque:
        return {**base, "valeur": float(config["alpha_defaut"]), "defaut": True,
                "detail": f"α par défaut ({' et '.join(manque)} inconnue{'s' if len(manque) > 1 else ''})"}
    if config["alpha_methode"] == "matrice":
        valeur = float(config["matrice_alpha"][competence][performance - 1])
        detail = f"matrice : compétence {competence}, performance {performance}"
    else:
        sc, sp = config["bareme_competence"][competence - 1], config["bareme_performance"][performance - 1]
        wc, wp = config["poids_competence"], config["poids_performance"]
        valeur = (wc * sc + wp * sp) / (wc + wp) if wc + wp else float(config["alpha_defaut"])
        detail = f"barème : {wc:g} × {sc:g} + {wp:g} × {sp:g}"
    return {**base, "valeur": round(valeur, 3), "defaut": False, "detail": detail}


def taux_matrice(config, note, positionnement):
    """La matrice d'augmentation (demande du 17/12/2026) : le taux de l'année, en %, à partir de la note de
    compétence N-1 (1 à 5) et du positionnement dans la grille (en %, salaire / référence − 1).
    taux = taux central × différenciation^(note − note centrale) × décélération^(−k), où k est l'écart de colonne à
    l'équité (−3 tout en bas, +3 tout en haut). Avec 3 %, 1,3 et 1,4, on retrouve la matrice du N+1 :
    conforme 8 / 6 / 4 / 3 / 2 / 2 / 1 %, sup 4 % et exception 5 % en équité."""
    aug = config["augmentation"]
    defaut = note not in (1, 2, 3, 4, 5)
    note = aug["note_defaut"] if defaut else note
    colonne = sum(positionnement >= float(s) for s in aug["seuils"][3:]) - sum(positionnement < float(s) for s in aug["seuils"][:3])
    taux = float(aug["taux_central"]) * float(aug["differenciation"]) ** (note - aug["note_centrale"]) \
        * float(aug["deceleration"]) ** (-colonne)
    return {"note": note, "note_defaut": defaut, "positionnement": round(positionnement, 1), "k": colonne,
            "colonne": COLONNES[colonne + 3], "taux": round(taux, 2)}


def calculer(config, alpha, band, pairs, actuel=None, predit=None, effet=None, promotion=True, y_cible=None, y_actuel=None):
    """Le moteur : les trois ancres, leurs poids, la proposition et le salaire final.
    alpha : le résultat de calculer_alpha. band : la grille cible (Min, Mid, Max), None si absente.
    pairs : {"niveau": "poste" | "niveau" | "sans_pairs", "count", "p25", "p75", "scope"}.
    actuel : le salaire actuel (None pour un nouveau collaborateur). predit : le salaire prédit pour le profil
    cible (nouveau collaborateur). effet : Ŷ cible − Ŷ actuel (salarié), y_cible et y_actuel ses deux termes, pour
    les écrire. promotion : le métier ou le niveau change.
    Rend None, avec la raison, quand une ancre indispensable manque."""
    if band is None:
        return {"available": False, "reason": "Pas de grille pour ce métier et ce niveau : pas de proposition."}
    a = alpha["valeur"]
    # 1. Ancre modèle : le saut structurel du poste, sans α. Pour un nouveau collaborateur, le salaire prédit.
    if actuel is not None:
        saut = max(0.0, effet or 0.0)
        s_ml = actuel + saut
        ml_detail = f"actuel + max(0, Ŷ cible − Ŷ actuel) = actuel + {round(saut)}"
    elif predit is not None:
        s_ml, ml_detail = float(predit), "salaire prédit pour le profil"
    else:
        return {"available": False, "reason": "Pas de salaire prédit pour ce profil : remplir les cases du profil."}
    # 2. Ancre pairs.
    niveau = pairs["niveau"]
    s_pairs = pairs["p25"] + a * (pairs["p75"] - pairs["p25"]) if niveau != "sans_pairs" else None
    # 3. Ancre grille.
    haut = band[config["grille_haut"]]
    s_grille = band["Min"] + a * (haut - band["Min"])
    # 4. Les poids, puis l'agrégation.
    w_ml, w_pairs, w_grille = config["poids"][niveau]
    sml_retire = actuel is not None and not promotion and config["sml_sans_promotion"] == "retirer"
    if sml_retire and w_pairs + w_grille > 0:
        reste = w_pairs + w_grille
        w_ml, w_pairs, w_grille = 0.0, w_pairs / reste, w_grille / reste
    proposition = w_ml * s_ml + w_pairs * (s_pairs or 0) + w_grille * s_grille
    # Bornage (le plancher en dernier) : jamais plus que le Max de la grille, jamais moins que le salaire actuel.
    # Un salaire actuel déjà au-dessus du Max est gardé : « hors grille ».
    final, bornage = proposition, None
    if final > band["Max"]:
        final, bornage = band["Max"], "plafonnée au Max de la grille"
    if actuel is not None and final < actuel:
        final, bornage = actuel, "ramenée au salaire actuel"
    hors_grille = actuel is not None and actuel > band["Max"]
    if hors_grille:
        bornage = "salaire actuel au-dessus du Max : hors grille, salaire actuel gardé"
    # La matrice d'augmentation (demande du 17/12/2026) : sans promotion, le calcul ci-dessus devient la cible (où le
    # salarié devrait être), et l'augmentation de l'année est le taux de la matrice, plafonné, sans dépasser le Max.
    # Avec une promotion, le calcul actuel reste le salaire proposé (pour l'instant).
    cible, matrice = final, None
    aug = config["augmentation"]
    if actuel and aug["active"] and not promotion:
        reference = band["Mid"] if aug["reference"] == "Mid" else cible
        matrice = taux_matrice(config, alpha.get("competence"), (actuel / reference - 1) * 100)
        matrice.update({"reference": aug["reference"], "valeur_reference": round(reference),
                        "taux_central": float(aug["taux_central"]), "differenciation": float(aug["differenciation"]),
                        "deceleration": float(aug["deceleration"]), "note_centrale": aug["note_centrale"],
                        "plafond": float(aug["plafond"])})
        taux = min(matrice["taux"], float(aug["plafond"]))
        matrice["taux_retenu"] = round(taux, 2)
        final, bornage = actuel * (1 + taux / 100), None
        if taux < matrice["taux"]:
            bornage = f"taux plafonné à {float(aug['plafond']):g} %"
        if hors_grille:
            final, bornage = actuel, "salaire actuel au-dessus du Max : hors grille, pas d'augmentation"
        elif final > band["Max"]:
            final, bornage = band["Max"], "plafonnée au Max de la grille"
        matrice["sans_plafond"] = round(actuel * (1 + matrice["taux"] / 100))
    return {
        "available": True, "alpha": alpha,
        "ancres": [
            {"cle": "ml", "nom": "Modèle", "valeur": round(s_ml), "poids": w_ml, "detail": ml_detail,
             "y_cible": y_cible, "y_actuel": y_actuel},
            {"cle": "pairs", "nom": "Pairs", "valeur": None if s_pairs is None else round(s_pairs), "poids": w_pairs,
             "detail": (f"P25 + α × (P75 − P25), {pairs['count']} pairs" if s_pairs is not None
                        else PERIMETRES["sans_pairs"].format(config["pairs_minimum"])),
             "p25": pairs.get("p25"), "p75": pairs.get("p75")},
            {"cle": "grille", "nom": "Grille", "valeur": round(s_grille), "poids": w_grille,
             "detail": f"Min + α × ({config['grille_haut']} − Min)", "bas": band["Min"], "haut": haut},
        ],
        "pairs": {"niveau": niveau, "count": pairs.get("count", 0),
                  "scope": pairs.get("scope") or PERIMETRES[niveau].format(config["pairs_minimum"])},
        "grille_haut": config["grille_haut"], "sml_retire": sml_retire, "promotion": promotion,
        "max": band["Max"], "proposition": round(proposition), "final": round(final),
        "cible": round(cible), "matrice": matrice,
        "reste": None if matrice is None else round(max(0.0, cible - final)), "bornage": bornage, "hors_grille": hors_grille,
        "actuel": None if actuel is None else round(actuel),
        "augmentation": None if actuel is None else round(final - actuel),
        "augmentation_pct": None if not actuel else round((final - actuel) / actuel * 100, 1),
    }
