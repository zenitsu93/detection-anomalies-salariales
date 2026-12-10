"""Le calcul de paie Python (decision_support/paie.py) donne-t-il les mêmes chiffres que le simulateur Excel ?

Le fichier Excel n'est pas sur GitHub : sans lui dans input/, le test est sauté. Lancer depuis la racine :
    python -m pytest tests/test_paie.py   (ou : python tests/test_paie.py)"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from decision_support import paie

PARAMETRES, _ = paie.lire_config(ROOT)


def _proche(a, b, ecart=0.01):
    assert abs(a - b) <= ecart, f"{a} au lieu de {b}"


def test_exemple_de_la_fiche_excel():
    """Les valeurs de la fiche Simulateur_Indiv telle qu'elle est livrée (brut 200 000, FR 2 000, IV 1 000,
    grade 0602, 39 ans, titulaire, 2026)."""
    if PARAMETRES is None:
        print("Simulateur Excel absent de input/ : test sauté.")
        return
    profil = paie.Profil(classe=6, age=39, titulaire=True, annee=2026)
    r = paie.brut_vers_net(PARAMETRES, 200_000, 2_000, 1_000, profil)
    _proche(r["cotisations_salariales"]["cnss"], 268.80)
    _proche(r["cotisations_salariales"]["mutuelle"], 910.00)
    _proche(r["cotisations_salariales"]["assurances"], 220.77)
    _proche(r["cotisations_salariales"]["cimr"], 964.00)
    _proche(r["total_salarial_mensuel"], 2393.57)
    _proche(r["frais_pro_mensuels"], 2916.67)
    _proche(r["net_imposable_mensuel"], 10786.43)
    _proche(r["ir_mensuel"], 1834.05)
    _proche(r["net_mensuel"], 12439.05)
    _proche(r["net_bulletin"], 14439.05)
    _proche(r["net_global"], 15439.05)
    _proche(r["cotisations_patronales"]["cnss"], 2121.37)
    _proche(r["cotisations_patronales"]["assurances"], 564.11)
    _proche(r["cotisations_patronales"]["cimr"], 1253.20)
    _proche(r["total_patronal_mensuel"], 4878.68)
    _proche(r["cout_employeur_annuel"], 294544.11)


def test_net_vers_brut_retrouve_le_brut():
    if PARAMETRES is None:
        return
    profil = paie.Profil(classe=6, age=39, titulaire=True, annee=2026)
    _proche(paie.net_vers_brut(PARAMETRES, 15439.046, 2_000, 1_000, profil), 200_000, ecart=1)


def test_classe_7_et_plus_cotise_a_la_retraite_complementaire():
    if PARAMETRES is None:
        return
    r = paie.brut_vers_net(PARAMETRES, 300_000, profil=paie.Profil(classe=8, age=45, titulaire=True))
    _proche(r["taux_retraite_complementaire"], 0.0375)


def test_lire_grade():
    """Le grade de paie (10/12/2026) : la classe puis l'échelon. 602 (le 0 enlevé par Excel) redevient 0602."""
    assert paie.lire_grade("0602") == ("0602", 6, "02")
    assert paie.lire_grade(602) == ("0602", 6, "02")
    assert paie.lire_grade(" 1301 ") == ("1301", 13, "01")
    assert paie.lire_grade("") is None and paie.lire_grade(None) is None and paie.lire_grade(float("nan")) is None
    for mauvais in ("06A2", "06001", "0002", 6.5):
        try:
            paie.lire_grade(mauvais)
        except ValueError:
            continue
        raise AssertionError(f"{mauvais} aurait dû être refusé")


if __name__ == "__main__":
    test_exemple_de_la_fiche_excel()
    test_net_vers_brut_retrouve_le_brut()
    test_classe_7_et_plus_cotise_a_la_retraite_complementaire()
    test_lire_grade()
    print("OK")
