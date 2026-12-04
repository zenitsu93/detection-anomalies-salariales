"""Valide les exports et exécute la chaîne de calcul sans changer output/."""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

ROOT=Path(__file__).resolve().parents[3]
P=ROOT/'input'/'ia'
sys.path.insert(0,str(ROOT/'src'))
from anomaly_pretraitement import preparer_employes, ORDRE_PERFORMANCE, ORDRE_9BOX
from anomaly_cohortes import former_cohortes
from anomaly_regles import apply_rulebook
from anomaly_signal_iforest import ml_anomaly
from anomaly_signal_fort import apply_ml_strong_signal
from anomaly_score_general import aggregate_risk
from anomaly_recommandations import recommendations
from anomaly_ecarts_hommes_femmes import gender_gap_analysis

emp=pd.read_excel(P/'employes.xlsx')
b=pd.read_excel(P/'bands.xlsx')
m=pd.read_excel(P/'market.xlsx')
cases=pd.read_excel(P/'cas_remuneration.xlsx',sheet_name='Cas')
hist=pd.read_excel(P/'cas_remuneration.xlsx',sheet_name='Historique')
assert len(emp)==8517 and emp.Matricule.is_unique and emp.notna().all().all()
assert len(b)==len(m)==91
keys=['Job_Family','Niveau']
assert not b.duplicated(keys).any() and not m.duplicated(keys).any()
assert (b.Min<b.Mid).all() and (b.Mid<b.Max).all()
assert (m.P25<m.Median).all() and (m.Median<m.P75).all()
assert set(emp.Performance_N1)<=set(ORDRE_PERFORMANCE)
assert set(emp.Positionnement_9BOX)<=set(ORDRE_9BOX)
assert (emp.Age-emp.Anciennete>=20).all()
assert emp.Fixe_Annuel_MAD.min()>40 and emp.Fixe_Annuel_MAD.max()<2500
assert len(cases)==200 and len(hist)==1000 and cases.Matricule.is_unique
assert cases.groupby('Scenario').size().eq(20).all()
assert hist.groupby('Matricule').Annee.nunique().eq(5).all()
assert not hist.duplicated(['Matricule','Annee']).any()
assert hist.Anciennete.ge(0).all()
assert np.allclose(cases.CompaRatio,cases.Fixe_2026_kMAD/cases.Mid)
assert np.allclose(cases.Ecart_Pairs_Pct,cases.Fixe_2026_kMAD/cases.Reference_Pairs_kMAD-1)
assert np.allclose(cases.Cout_Annuel_kMAD,cases.Cible_Proposee_kMAD-cases.Fixe_2026_kMAD)
assert cases.Cout_Annuel_kMAD.ge(-.00001).all()
assert cases.Nombre_Pairs.ge(15).all()
linked=cases.merge(emp,on='Matricule',validate='one_to_one')
assert len(linked)==200 and np.allclose(linked.Fixe_2026_kMAD,linked.Fixe_Annuel_MAD)
last=hist[hist.Annee==2026].merge(cases,on='Matricule',validate='one_to_one')
assert np.allclose(last.Fixe_kMAD,last.Fixe_2026_kMAD)
assert np.allclose(last.Min_kMAD,last.Min) and np.allclose(last.Mid_kMAD,last.Mid)
assert np.allclose(last.Max_kMAD,last.Max)
for _,g in hist.groupby('Matricule'):
    g=g.sort_values('Annee')
    assert np.allclose(g.Hausse_Pct.iloc[1:],g.Fixe_kMAD.pct_change().iloc[1:])
    assert g.Age.diff().iloc[1:].eq(1).all() and g.Anciennete.diff().iloc[1:].eq(1).all()
    scenario=g.Scenario.iloc[0]
    assert g.Niveau.nunique()==(2 if scenario in ['PROMOTION','HORS_MAX'] else 1)

df=preparer_employes(P/'employes.xlsx',P/'bands.xlsx',P/'market.xlsx')
required=['Min','Mid','Max','Median','CompaRatio','MarketRatio','Rang_Etude_Max','Rang_Performance']
assert len(df)==8517 and np.isfinite(df[required]).all().all()
params=yaml.safe_load((ROOT/'config'/'rules.yaml').read_text(encoding='utf-8'))['rules']
for fn in [former_cohortes,apply_rulebook,ml_anomaly,apply_ml_strong_signal,aggregate_risk,recommendations]:
    print('Vérification :',fn.__name__,flush=True)
    df=fn(df,params)
    assert len(df)==8517 and df.Matricule.is_unique
gg=gender_gap_analysis(df)
assert np.isfinite(df[['ML_AnomalyScore','RiskScore','Salaire_Attendu']]).all().all()
assert df.ML_AnomalyScore.between(0,100).all() and df.RiskScore.between(0,100).all()
result=cases[['Matricule','Scenario']].merge(df[['Matricule','Severity','Rule_Score','ML_AnomalyScore','CompaRatio']],on='Matricule')
stats=[]
for scenario,g in result.groupby('Scenario',sort=False):
    stats.append({'scenario':scenario,'nombre':len(g),'priorites':g.Severity.value_counts().to_dict(),
                  'score_regles_moyen':round(float(g.Rule_Score.mean()),2),
                  'score_ia_moyen':round(float(g.ML_AnomalyScore.mean()),2)})
report={'statut':'OK','employes':len(df),'bands':len(b),'market':len(m),'cas':len(cases),'historique':len(hist),
        'jointures_manquantes':int(df[required].isna().any(axis=1).sum()),
        'cout_annuel_propose_kMAD':round(float(cases.Cout_Annuel_kMAD.sum()),2),
        'priorites_totales':df.Severity.value_counts().to_dict(),'resultats_cas':stats,
        'limite':'Contrôle de cohérence sur données simulées, pas validation sur les salaires réels AWB.'}
(P/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
