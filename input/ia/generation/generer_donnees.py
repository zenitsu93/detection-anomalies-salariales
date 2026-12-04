"""Données entièrement synthétiques. Exécuter depuis la racine du projet.

Écrit un intermédiaire JSON, jamais les fichiers d'entrée existants.
Les exports Excel sont réalisés par construire_excel.mjs.
"""
from pathlib import Path
import json
import sys
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'src'))
from generate_sources import positionnement_9box
from anomaly_pretraitement import ORDRE_PERFORMANCE, bucket_anciennete

OUT = Path(__file__).resolve().parent
SEED = 20261116
N = 8317
rng = np.random.default_rng(SEED)

# Hypothèses par famille : poids, médianes mensuelles brutes en milliers de MAD
# (niveaux 1 à 7), positionnement de la grille par rapport au marché, tension métier.
# Les niveaux sont ceux du projet, pas une classification officielle AWB.
PARAMS = {
    'RETAIL BANKING': (680, [85,58,40,27.5,17,12,8.5], 1.02, 0),
    'IT': (75, [90,65,48,33.5,24,17,12], .96, 2),
    'DATA': (20, [85,62,46,34,25,18,13], .94, 2),
    'FINANCE': (50, [105,75,47.5,32.5,23,15,10.5], 1.00, 1),
    'GESTION DES RISQUES': (45, [90,62,45,30,22,15,11], .98, 1),
    'CONFORMITE': (25, [80,58,47.5,30,22,15,11], .97, 2),
    'AUDIT': (20, [77.5,55,40,29,21,14.5,10.5], 1.00, 1),
    'RH': (20, [70,48,34,24,17,12,9], 1.01, 0),
    'JURIDIQUE': (15, [75,52,38,27,20,14,10], 1.00, 1),
    'COMMUNICATION': (10, [65,45,32,23,16,11.5,8.5], 1.00, 0),
    'STRATEGIE': (8, [90,65,45,32,23,16,12], 1.01, 1),
    'TRANSFORMATION': (12, [80,57,40,29,21,15,11], .98, 1),
    'TRANSVERSE': (20, [60,43,30,21,15,10.5,8], 1.02, 0),
}

def quotas(n, weights):
    values = np.asarray(weights, dtype=float)
    raw = n * values / values.sum()
    counts = np.floor(raw).astype(int)
    counts[np.argsort(-(raw-counts), kind='stable')[:n-counts.sum()]] += 1
    return counts

def labels(n, values, weights):
    return np.repeat(values, quotas(n, weights))

families = labels(N, list(PARAMS), [v[0] for v in PARAMS.values()])
rng.shuffle(families)
age_group = labels(N, [0,1,2], [.448,.503,.049])
rng.shuffle(age_group)
age = np.array([rng.integers(*[(23,35),(35,56),(56,61)][g]) for g in age_group])
# Ancienneté liée à l'âge, sans forcer une relation exacte entre les deux.
tenure_group = np.empty(N, dtype=int)
order = np.argsort(age + rng.normal(0, 2, N))
tenure_group[order] = labels(N, [0,1,2], [.269,.253,.478])
tenure = np.array([rng.integers(lo, min(hi, a-20)+1)
                  for a,g in zip(age,tenure_group)
                  for lo,hi in [[(0,4),(5,12),(13,38)][g]]])

# Quotas globaux de niveaux : la correspondance cadre/niveau est une hypothèse.
grade = np.zeros(N, dtype=int)
grade_counts = quotas(N, [.004,.021,.055,.15,.397,.20,.173])
score = .045*(age-35) + .02*tenure + rng.normal(0,1,N)
score += np.array([.65 if f not in ['RETAIL BANKING','TRANSVERSE'] else 0 for f in families])
for g, count in enumerate(grade_counts, 1):
    minimum_age = {1:42,2:36,3:30,4:27}.get(g,23)
    eligible = np.flatnonzero((grade == 0) & (age >= minimum_age))
    selected = eligible[np.argsort(-score[eligible])[:count]]
    assert len(selected) == count
    grade[selected] = g

sex = np.full(N, 'M')
female_counts = [round(np.sum(tenure_group==i)*p) for i,p in enumerate([.526,.462,.393])]
female_counts[0] += round(N*.446)-sum(female_counts)
for i,count in enumerate(female_counts):
    sex[rng.choice(np.flatnonzero(tenure_group==i),count,replace=False)] = 'F'

bands, market = [], []
for family, (_, monthly, positioning, hot) in PARAMS.items():
    for g, anchor in enumerate(monthly,1):
        # Petits écarts propres aux cellules : le marché n'est pas calculé à partir des salaires.
        median = round(anchor * 12, 2)
        mid = round(median * positioning * rng.uniform(.985,1.015),2)
        width = .25 if g<=3 else .22
        bands.append(dict(Pays='Maroc',Job_Family=family,Niveau=g,
                          Min=round(mid*(1-width),2),Mid=mid,Max=round(mid*(1+width),2),Devise='MAD'))
        spread = .24 if g<=3 else .19
        market.append(dict(Pays='Maroc',Job_Family=family,Niveau=g,
                           P25=round(median*(1-spread),2),Median=median,
                           P75=round(median*(1+spread),2),Devise='MAD'))
bmap = {(b['Job_Family'],b['Niveau']):b for b in bands}
mmap = {(b['Job_Family'],b['Niveau']):b for b in market}

specialties = {
    'IT':['systèmes bancaires','cybersécurité','développement applicatif'],
    'DATA':['ingénierie des données','analyse de données','gouvernance des données'],
    'FINANCE':['contrôle de gestion','trésorerie et ALM','comptabilité bancaire'],
    'GESTION DES RISQUES':['risque crédit','risques opérationnels','risques de marché'],
    'CONFORMITE':['sécurité financière','conformité réglementaire'],
    'AUDIT':['audit du réseau','audit des fonctions centrales'],
    'RH':['développement RH','rémunération et paie'],
    'JURIDIQUE':['droit bancaire','contentieux'],
    'COMMUNICATION':['communication institutionnelle','marketing bancaire'],
    'STRATEGIE':['stratégie bancaire','études économiques'],
    'TRANSFORMATION':['transformation des processus','organisation'],
    'TRANSVERSE':['opérations bancaires','moyens généraux'],
}
retail_titles = {1:'Direction banque de détail',2:'Direction régionale',3:'Responsable de groupe agences',
                 4:'Direction agence',5:'Chargé clientèle professionnels',6:'Conseiller clientèle particuliers',
                 7:'Gestionnaire accueil et opérations'}
prefixes = {1:'Direction',2:'Responsable de département',3:'Responsable de service',
            4:'Expert senior',5:'Analyste confirmé',6:'Analyste junior',7:'Assistant'}
towns = ['Casablanca','Rabat','Tanger','Marrakech','Fès','Agadir','Meknès','Oujda','Kénitra','El Jadida','Autres villes']
town_weights = [.27,.13,.09,.10,.08,.08,.05,.05,.05,.04,.06]
comp = np.clip(rng.normal(3.35,.62,N),1.1,4.9).round(2)
perf_score = .55*(comp-3.35)/.62 + np.sqrt(1-.55**2)*rng.normal(size=N)
perf = np.empty(N,dtype=object)
perf[np.argsort(perf_score)] = labels(N, ORDRE_PERFORMANCE, [.04,.13,.55,.23,.05])
perf_rank = {s:i+1 for i,s in enumerate(ORDRE_PERFORMANCE)}
rows=[]
for i in range(N):
    f,g,a,t = str(families[i]),int(grade[i]),int(age[i]),int(tenure[i])
    tech = f in ['IT','DATA']
    probs = ([.04,.13,.83] if g<=3 else [.12,.28,.60] if tech else [.20,.40,.40] if g<=5 else [.50,.35,.15])
    degree = str(rng.choice(['BAC+2','BAC+3','BAC+5'], p=probs))
    school = {'BAC+2':'DIPLOME DE TECHNICIEN SUPERIEUR','BAC+3':'LICENCE',
              'BAC+5':"DIPLOME D'INGENIEUR" if tech else 'MASTER'}[degree]
    if f == 'RETAIL BANKING':
        title=retail_titles[g]
        town=str(rng.choice(towns,p=town_weights))
        pole='Réseau commercial Maroc (simulation)'
        entity=f'Réseau {town}'
    else:
        title=prefixes[g]+' '+str(rng.choice(specialties[f]))
        pole=('Technologies et transformation' if f in ['IT','DATA','TRANSFORMATION'] else
              'Contrôle et maîtrise des risques' if f in ['AUDIT','CONFORMITE','GESTION DES RISQUES','JURIDIQUE'] else
              'Finances et fonctions support')+' (simulation)'
        entity=f+' - '+('Casablanca' if rng.random()<.86 else 'Rabat')
    hot=PARAMS[f][3]
    b=bmap[f,g]
    # Effets modérés, incertitude individuelle et historique non observable.
    # Aucun coefficient de rémunération lié au sexe.
    log_ratio=(-.035 + .10*np.tanh((t-9)/10) + .035*(perf_rank[perf[i]]-3)
               + .035*(comp[i]-3.35) + (.022 if degree=='BAC+5' else 0)
               + .018*hot + rng.normal(0,.075))
    salary=round(b['Mid']*np.exp(log_ratio),2)
    rows.append(dict(Matricule=f'SYN-AWB-{i+1:05d}',Nom=f'Profil fictif {i+1:05d}',
                     Entite_N1=pole,Entite_N2=entity,Pays='Maroc',Job_Family=f,Job_Title=title,Niveau=g,
                     Niveau_Etude_Max=degree,Cat_Ecole_Max=school,Fixe_Annuel_MAD=salary,
                     Age=a,Anciennete=t,Sexe=str(sex[i]),FTE=1,Devise='MAD',Date_Effet_Paie='2026-11-01',
                     Competence_N1=float(comp[i]),Performance_N1=str(perf[i]),
                     Positionnement_9BOX=positionnement_9box(perf[i],comp[i]),Hot_job=hot))

base=pd.DataFrame(rows)
scenarios=[
 ('SOUS_MIN','Sous le minimum de la grille',.68,'Rattrapage prioritaire au minimum',
  "Rattrapage différé dans cette simulation. Vérifier le niveau du poste et rétablir le minimum interne."),
 ('MARCHE','Décalage au marché sur métier en tension',.86,'Rapprocher progressivement du marché',
  "Compétences techniques recherchées et grille en retrait. Réviser le fixe et examiner la grille de la famille."),
 ('PROMOTION','Promotion sans rattrapage suffisant',.75,'Compléter la revalorisation de promotion',
  "La promotion de 2024 a accru les responsabilités plus vite que le fixe. Comparer au nouveau niveau et à ses pairs."),
 ('PAIRS_BAS','Profil expérimenté en retrait des pairs',.84,'Rattrapage ciblé vers les pairs',
  "Compétence et performance solides mais positionnement inférieur aux collègues comparables. Proposer un rattrapage étagé."),
 ('RETENTION','Prime de rétention pour expertise rare',1.20,'Maintenir le positionnement haut justifié',
  "Positionnement haut lié à une expertise rare dans le scénario. Maintenir le fixe et réexaminer la tension du poste annuellement."),
 ('HORS_MAX','Salaire historique au-dessus de la grille',1.34,'Maintenir le fixe et revoir la classification',
  "Mobilité de 2024 vers un poste moins large avec maintien du fixe. Pas de baisse proposée. Examiner classement et progressions futures."),
 ('ENTREE','Entrée en bas de grille après mobilité',.80,'Progression accompagnée dans la grille',
  "Mobilité vers un nouveau métier en 2024. Le bas de grille reflète une maîtrise encore partielle, avec points de suivi explicites."),
 ('PERFORMANCE','Progression vers le haut de grille',1.09,'Revaloriser dans la limite de la grille',
  "Performance durable et compétence supérieure. Une progression vers le haut de grille est proposée sans imposer une promotion."),
 ('HAUT_PERF_FAIBLE','Haut de grille et performance récente faible',1.20,'Maintenir le fixe avec accompagnement',
  "Le fixe reflète le parcours antérieur. Accompagner la performance et différer une hausse individuelle proposée, sans baisse de salaire."),
 ('MOBILITE','Mobilité latérale avec salaire conservé',.96,'Maintenir puis revoir après intégration',
  "Changement latéral de poste dans la même famille en 2024. Maintenir le fixe, suivre les acquis, puis réexaminer le positionnement."),
]
cases=[]
history=[]
used=set()
for code,label,ratio,decision,reason in scenarios:
    eligible=base[(base.Age>=28)&(base.Anciennete>=4)&base.Niveau.between(3,6)]
    if code in ['MARCHE','RETENTION']:
        eligible=eligible[eligible.Job_Family.isin(['IT','DATA','CONFORMITE'])]
    if code in ['PAIRS_BAS','PERFORMANCE']:
        eligible=eligible[eligible.Anciennete>=12]
    eligible=eligible[~eligible.index.isin(used)]
    donor_indices=rng.choice(eligible.index,20,replace=False)
    used.update(donor_indices)
    for donor in donor_indices:
        rec=base.loc[donor].to_dict()
        case_id=len(cases)+1
        rec['Matricule']=f'SYN-CAS-{case_id:04d}'
        rec['Nom']=f'Cas fictif {case_id:04d}'
        f,g=rec['Job_Family'],int(rec['Niveau'])
        b,m=bmap[f,g],mmap[f,g]
        if code in ['MARCHE','RETENTION','PAIRS_BAS','PERFORMANCE']:
            rec['Competence_N1']=round(float(rng.uniform(3.8,4.7)),2)
            rec['Performance_N1']="Supérieur à l'objectif"
        elif code=='HAUT_PERF_FAIBLE':
            rec['Competence_N1']=2.8
            rec['Performance_N1']="Proche de l'objectif"
        elif code=='ENTREE':
            rec['Competence_N1']=2.7
            rec['Performance_N1']="A l'objectif"
        rec['Positionnement_9BOX']=positionnement_9box(rec['Performance_N1'],rec['Competence_N1'])
        current=round(b['Mid']*ratio*rng.uniform(.98,1.02),2)
        rec['Fixe_Annuel_MAD']=current
        peers=base[(base.Job_Family==f)&(base.Niveau==g)&
                   (base.Anciennete.map(bucket_anciennete)==bucket_anciennete(rec['Anciennete']))]
        peer_key=f'{f} / niveau {g} / ancienneté {bucket_anciennete(rec["Anciennete"])}'
        if len(peers)<15:
            peers=base[(base.Job_Family==f)&(base.Niveau==g)]
            peer_key=f'{f} / niveau {g}'
        if len(peers)<15:
            peers=base[base.Niveau==g]
            peer_median=float(np.median([r.Fixe_Annuel_MAD/bmap[r.Job_Family,g]['Mid'] for r in peers.itertuples()]))*b['Mid']
            peer_key=f'niveau {g}, CompaRatio médian remis à échelle du Mid'
        else:
            peer_median=float(peers.Fixe_Annuel_MAD.median())
        target={
          'SOUS_MIN':b['Min'], 'MARCHE':max(b['Min'],min(m['Median'],b['Max'])),
          'PROMOTION':max(b['Min'],b['Mid']*.95),
          'PAIRS_BAS':max(b['Min'],min(peer_median,b['Max'])),
          'RETENTION':current, 'HORS_MAX':current,
          'ENTREE':min(b['Mid']*.9,current*1.07),
          'PERFORMANCE':min(b['Max'],max(current,b['Mid']*1.16)),
          'HAUT_PERF_FAIBLE':current, 'MOBILITE':current}[code]
        target=round(max(current,target),2)
        cases.append(dict(Matricule=rec['Matricule'],Scenario=code,Cas=label,Job_Family=f,Niveau=g,
          Age=rec['Age'],Anciennete=rec['Anciennete'],Performance_N1=rec['Performance_N1'],
          Competence_N1=rec['Competence_N1'],Fixe_2026_kMAD=current,Min=b['Min'],Mid=b['Mid'],Max=b['Max'],
          Marche_Median_kMAD=m['Median'],Groupe_Pairs=peer_key,Nombre_Pairs=len(peers),
          Reference_Pairs_kMAD=round(peer_median,2),CompaRatio=round(current/b['Mid'],4),
          Ecart_Pairs_Pct=round(current/peer_median-1,4),Decision_Proposee=decision,
          Cible_Proposee_kMAD=target,Cout_Annuel_kMAD=round(target-current,2),
          Justification=reason,Statut='Proposition simulée, non appliquée',
          Date_Revue='2026-11-16'))
        # Parcours reconstitué : événement en 2024, hausses annuelles supposées.
        event_factor={'PROMOTION':1.08,'RETENTION':1.14,'PERFORMANCE':1.09,
                      'MARCHE':1.03,'PAIRS_BAS':1.02}.get(code,1.0)
        annual_factors={2023:1.025,2024:event_factor,2025:1.025,2026:1.025}
        if code in ['SOUS_MIN','HAUT_PERF_FAIBLE','HORS_MAX']:
            annual_factors={2023:1.02,2024:event_factor,2025:1.00,2026:1.00}
        salary_start=current/np.prod(list(annual_factors.values()))
        prior=None
        hist_rows=[]
        for year in range(2022,2027):
            gy=g+1 if code=='PROMOTION' and year<2024 else g-1 if code=='HORS_MAX' and year<2024 else g
            salary=salary_start if year==2022 else prior*annual_factors[year]
            salary=round(current if year==2026 else salary,2)
            by=bmap[f,gy]
            # Hypothèse d'évolution nominale de toutes les grilles : 2,5 % par an.
            growth=1.025**(year-2026)
            event=('Point initial simulé' if year==2022 else
                   'Promotion avec hausse partielle' if code=='PROMOTION' and year==2024 else
                   'Mobilité vers un poste moins large, fixe conservé' if code=='HORS_MAX' and year==2024 else
                   'Mobilité et apprentissage du nouveau poste' if code in ['ENTREE','MOBILITE'] and year==2024 else
                   'Revalorisation de rétention' if code=='RETENTION' and year==2024 else
                   'Maintien du fixe' if annual_factors.get(year)==1 else 'Progression annuelle simulée')
            hist_rows.append(dict(Matricule=rec['Matricule'],Scenario=code,Annee=year,Niveau=gy,
              Age=rec['Age']-(2026-year),Anciennete=rec['Anciennete']-(2026-year),
              Fixe_kMAD=salary,Min_kMAD=round(by['Min']*growth,2),Mid_kMAD=round(by['Mid']*growth,2),
              Max_kMAD=round(by['Max']*growth,2),Marche_Median_kMAD=round(mmap[f,gy]['Median']*growth,2),
              Hausse_Pct=None if prior is None else round(salary/prior-1,4),
              Evenement=event,Statut='Trajectoire entièrement simulée'))
            prior=salary
        # Le passé existe seulement pour ces 200 profils. Pas de faux pairs historiques.
        history.extend(hist_rows)
        rows.append(rec)

emp=pd.DataFrame(rows)
assert len(emp)==8517 and emp.Matricule.is_unique
assert ((emp.Age-emp.Anciennete)>=20).all()
assert (emp.groupby('Job_Title').Hot_job.nunique()==1).all()
assert all(c['Nombre_Pairs']>=15 for c in cases)
assert all(c['Cible_Proposee_kMAD']>=c['Fixe_2026_kMAD'] for c in cases)
assert all(h['Anciennete']>=0 for h in history)
summary={
 'graine':SEED,'base':N,'cas_ajoutes':len(cases),'total':len(emp),'lignes_historique':len(history),
 'femmes_base_pct':round(100*base.Sexe.eq('F').mean(),3),
 'ages_base_pct':{k:round(float(v),3) for k,v in zip(['moins_35','35_55','plus_55'],100*np.bincount(age_group)/N)},
 'anciennete_base_pct':{k:round(float(v),3) for k,v in zip(['moins_5','5_12','plus_12'],100*np.bincount(tenure_group)/N)},
 'effectifs_famille_base':{k:int(v) for k,v in base.Job_Family.value_counts().items()},
 'effectifs_niveau_base':{int(k):int(v) for k,v in base.Niveau.value_counts().sort_index().items()},
 'fixe_mensuel_brut_MAD_base':{k:round(float(v*1000/12),2) for k,v in base.Fixe_Annuel_MAD.describe(percentiles=[.1,.5,.9]).items() if k!='count'},
 'cout_propositions_kMAD':round(sum(c['Cout_Annuel_kMAD'] for c in cases),2),
}
data={'employes':rows,'bands':bands,'market':market,'cas':cases,'historique':history,'bilan':summary}
(OUT/'donnees.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT.parent/'bilan_generation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
