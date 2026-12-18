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
    "poids": {"poste": [0.20, 0.40, 0.40], "niveau": [0.20, 0.30, 0.50], "sans_pairs": [0.20, 0.00, 0.80]},
    "grille_haut": "Mid",
    "sml_sans_promotion": "garder",
    "augmentation": {
        "active": True, "seuils": [-30, -20, -10, 10, 20, 30], "seuils_pairs": [10, 25, 75, 90],
        "taux_central": 3.0, "taux_central_pairs": 0.6, "differenciation": 1.3, "deceleration": 1.4, "deceleration_pairs": 1.4,
        "note_centrale": 3, "note_defaut": 3, "plafond": 10.0, "plafond_promotion": 30.0,
        "composantes": ["ml", "pairs", "grille"],
    },
}
# Les noms des colonnes de la matrice d'augmentation, de la plus basse à la plus haute dans la grille.
COLONNES = ["très décalé −−", "très décalé −", "décalé −", "équité", "décalé +", "très décalé +", "très décalé ++"]
# Les colonnes de la matrice des pairs : la position du salaire parmi les pairs de la situation cible, de la plus basse à
# la plus haute (sous le P10, du P10 au P25, du P25 au P75, du P75 au P90, au-dessus du P90). Écrites en mots courants
# depuis le 18/12/2026 : « sous P10 » laissait croire qu'on parlait des salariés les moins payés, pas de sa position.
COLONNES_PAIRS = ["tout en bas", "en bas", "au milieu", "en haut", "tout en haut"]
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
    seuils = [float(v) for v in aug["seuils"]]
    if len(seuils) != 6 or seuils != sorted(seuils) or seuils[2] > 0 or seuils[3] < 0:
        raise ValueError("proposition.yaml : augmentation.seuils a 6 seuils croissants en %, l'équité entre le 3e et le 4e.")
    seuils = [float(v) for v in aug["seuils_pairs"]]
    if len(seuils) != 4 or seuils != sorted(seuils) or seuils[0] < 0 or seuils[-1] > 100:
        raise ValueError("proposition.yaml : augmentation.seuils_pairs a 4 percentiles croissants de 0 à 100.")
    if min(float(aug[c]) for c in ("taux_central", "taux_central_pairs", "differenciation", "deceleration", "deceleration_pairs",
                                    "plafond", "plafond_promotion")) < 0:
        raise ValueError("proposition.yaml : les taux de augmentation sont positifs.")
    if aug["note_defaut"] not in (1, 2, 3, 4, 5) or aug["note_centrale"] not in (1, 2, 3, 4, 5):
        raise ValueError("proposition.yaml : augmentation.note_centrale et note_defaut vont de 1 à 5.")
    if not aug["composantes"] or any(c not in ("ml", "pairs", "grille") for c in aug["composantes"]):
        raise ValueError("proposition.yaml : augmentation.composantes contient ml, pairs et / ou grille.")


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


def _note(config, note):
    aug = config["augmentation"]
    return (aug["note_defaut"], True) if note not in (1, 2, 3, 4, 5) else (note, False)


def _taux(config, note, k, deceleration, central="taux_central"):
    """central : le nom du taux de base, taux_central (matrice grille) ou taux_central_pairs (matrice pairs, à part
    depuis le 18/12/2026)."""
    aug = config["augmentation"]
    return float(aug[central]) * float(aug["differenciation"]) ** (note - aug["note_centrale"]) \
        * float(deceleration) ** (-k)


def taux_matrice(config, note, positionnement):
    """La matrice grille (demande du 17/12/2026, matrice du N+1) : le taux de l'année, en %, à partir de la note de
    compétence N-1 (1 à 5) et du positionnement dans la grille (en %, salaire / Mid − 1).
    taux = taux central × différenciation^(note − note centrale) × décélération^(−k), où k est l'écart de colonne à
    l'équité (−3 tout en bas, +3 tout en haut). Avec 3 %, 1,3 et 1,4, on retrouve la matrice du N+1 :
    conforme 8 / 6 / 4 / 3 / 2 / 2 / 1 %, sup 4 % et exception 5 % en équité."""
    aug = config["augmentation"]
    note, defaut = _note(config, note)
    k = sum(positionnement >= float(s) for s in aug["seuils"][3:]) - sum(positionnement < float(s) for s in aug["seuils"][:3])
    return {"note": note, "note_defaut": defaut, "positionnement": round(positionnement, 1), "k": k,
            "colonne": COLONNES[k + 3], "taux": round(_taux(config, note, k, aug["deceleration"]), 2)}


def taux_pairs(config, note, rang):
    """La matrice pairs (demande du 18/12/2026) : la même formule, avec pour colonne le rang du salarié parmi ses
    pairs (le percentile, la part des pairs payés moins que lui) : sous P10, P10 à P25, P25 à P75 (équité), P75 à P90,
    au-dessus de P90 (k de −2 à +2)."""
    aug = config["augmentation"]
    note, defaut = _note(config, note)
    s10, s25, s75, s90 = (float(v) for v in aug["seuils_pairs"])
    k = (rang > s75) + (rang > s90) - (rang < s25) - (rang < s10)
    return {"note": note, "note_defaut": defaut, "rang": round(rang), "k": k, "colonne": COLONNES_PAIRS[k + 2],
            "taux": round(_taux(config, note, k, aug["deceleration_pairs"], "taux_central_pairs"), 2)}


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
    # La proposition par taux (demande du 18/12/2026) : trois taux, ML, Grille et Pairs, pondérés par les poids des
    # ancres ; le salaire proposé est le fixe × (1 + taux global), jamais au-dessus du Max de la grille. Seulement pour
    # un salarié (il faut un fixe) ; un nouveau collaborateur garde le calcul en montants ci-dessus.
    taux = None
    aug = config["augmentation"]
    if actuel and aug["active"]:
        note = alpha.get("competence")
        t_ml = max(0.0, effet or 0.0) / actuel * 100
        grille = taux_matrice(config, note, (actuel / band["Mid"] - 1) * 100)
        grille["mid"] = band["Mid"]
        p = None
        if niveau != "sans_pairs" and pairs.get("salaires"):
            rang = sum(v < actuel for v in pairs["salaires"]) / len(pairs["salaires"]) * 100
            p = taux_pairs(config, note, rang)
            p.update({"p10": pairs.get("p10"), "p25": pairs.get("p25"), "p75": pairs.get("p75"), "p90": pairs.get("p90")})
        # Seules les composantes retenues comptent ; sans pairs retenus,
        # leur poids passe aux autres. Les poids restants sont ramenés à 100 %.
        comp = aug["composantes"]
        w = [w_ml if "ml" in comp else 0.0, w_pairs if "pairs" in comp and p is not None else 0.0,
             w_grille if "grille" in comp else 0.0]
        total = sum(w)
        if not total:   # aucune composante utilisable (ML seul à 0 % de poids) : la grille, puis le ML
            w = [0.0, 0.0, 1.0] if "grille" in comp else [1.0, 0.0, 0.0]
            total = 1.0
        poids = [x / total for x in w]
        brut = poids[0] * t_ml + poids[1] * (p["taux"] if p else 0.0) + poids[2] * grille["taux"]
        plafond = float(aug["plafond_promotion"] if promotion else aug["plafond"])
        g = min(brut, plafond)
        final, bornage = actuel * (1 + g / 100), (f"taux plafonné à {plafond:g} %" if g < brut else None)
        if hors_grille:
            final, bornage = actuel, "salaire actuel au-dessus du Max : hors grille, pas d'augmentation"
        elif final > band["Max"]:
            final, bornage = band["Max"], "plafonnée au Max de la grille"
        taux = {"ml": round(t_ml, 2), "grille": grille, "pairs": p, "poids": poids, "global_brut": round(brut, 2),
                "global": round(g, 2), "plafond": plafond, "taux_central": float(aug["taux_central"]),
                "taux_central_pairs": float(aug["taux_central_pairs"]),
                "differenciation": float(aug["differenciation"]), "deceleration": float(aug["deceleration"]),
                "deceleration_pairs": float(aug["deceleration_pairs"]), "note_centrale": aug["note_centrale"],
                "effet": round(max(0.0, effet or 0.0)), "composantes": list(comp)}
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
        "taux": taux, "bornage": bornage, "hors_grille": hors_grille,
        "actuel": None if actuel is None else round(actuel),
        "augmentation": None if actuel is None else round(final - actuel),
        "augmentation_pct": None if not actuel else round((final - actuel) / actuel * 100, 1),
    }
