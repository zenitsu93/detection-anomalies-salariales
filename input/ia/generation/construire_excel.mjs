import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';

const here=path.dirname(fileURLToPath(import.meta.url));
const out=path.dirname(here);
const data=JSON.parse(await fs.readFile(path.join(here,'donnees.json'),'utf8'));
const esg='https://www.attijariwafabank.com/sites/default/files/2025-12/Rapport%20ESG%202025_0.pdf';
const sal='https://xpertize.africa/fr/articles/2026-07-02-salaire-cadre-secteur-bancaire-maroc';
const prefix='Données entièrement synthétiques, aucune donnée individuelle réelle. Scénario au 01/11/2026. ';
const units='Montants en kMAD annuels BRUTS FIXES, hors variable et avantages. 120 = 120 000 MAD/an = 10 000 MAD/mois. Devise MAD, échelle 1 000. ';
const col=n=>{let s='';for(n++;n;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s;};

function note(wb,sh,cell,text){
  wb.notes.add({id:`${sh.name}:${cell}`,target:{cell:{sheetName:sh.name,sheetId:sh.sheetId,address:cell}},authorId:'',createdAt:'',body:{plainText:text}});
}
function writeTable(wb,name,records){
  const sh=wb.worksheets.add(name);
  const headers=Object.keys(records[0]);
  const values=records.map(row=>headers.map(h=>h.startsWith('Date_') ? new Date(`${row[h]}T00:00:00Z`) : row[h]));
  sh.getRangeByIndexes(0,0,1,headers.length).values=[headers];
  for(let start=0;start<values.length;start+=1000){
    const chunk=values.slice(start,start+1000);
    sh.getRangeByIndexes(start+1,0,chunk.length,headers.length).values=chunk;
  }
  const used=sh.getRangeByIndexes(0,0,values.length+1,headers.length);
  used.format.font={name:'Arial',size:10,color:'#242424'};
  used.format.rowHeight=20;
  used.format.verticalAlignment='center';
  const header=sh.getRangeByIndexes(0,0,1,headers.length);
  header.format={fill:'#22374A',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:42,horizontalAlignment:'center',verticalAlignment:'center'};
  headers.forEach((h,i)=>{
    const r=sh.getRangeByIndexes(0,i,values.length+1,1);
    let width=Math.max(14,Math.min(31,h.length+3));
    if(['Job_Title','Entite_N1','Entite_N2','Cat_Ecole_Max','Cas','Decision_Proposee','Groupe_Pairs','Evenement'].includes(h))width=40;
    if(['Justification'].includes(h))width=65;
    if(['Statut','Performance_N1','Positionnement_9BOX'].includes(h))width=32;
    r.format.columnWidth=width;
    const cells=sh.getRangeByIndexes(1,i,values.length,1);
    cells.format.horizontalAlignment=typeof records[0][h]==='number'?'right':'left';
    if(['Fixe_Annuel_MAD','Min','Mid','Max','P25','Median','P75'].includes(h)||h.includes('kMAD')){
      cells.setNumberFormat('#,##0.00');
      note(wb,sh,`${col(i)}1`,units+'Valeurs simulées. Voir RECHERCHE_ET_METHODE.md.');
    }else if(h.includes('Pct'))cells.setNumberFormat('0.0%');
    else if(h==='CompaRatio')cells.setNumberFormat('0.00');
    else if(h.startsWith('Date_'))cells.setNumberFormat('dd/mm/yyyy');
    else if(h==='Competence_N1')cells.setNumberFormat('0.00');
    else if(typeof records[0][h]==='number')cells.setNumberFormat('0');
    if(['Justification','Cas','Decision_Proposee','Evenement','Groupe_Pairs','Job_Title','Entite_N1','Entite_N2','Statut','Performance_N1','Positionnement_9BOX','Cat_Ecole_Max'].includes(h))cells.format.wrapText=true;
  });
  if(name==='Cas')sh.getRange(`A2:Y${values.length+1}`).format.rowHeight=74;
  else if(name==='Historique')used.format.rowHeight=40;
  else if(name==='Employes')sh.getRange(`A2:U${values.length+1}`).format.rowHeight=34;
  sh.tables.add(`A1:${col(headers.length-1)}${values.length+1}`,true,`Table_${name}`);
  sh.freezePanes.freezeRows(1);
  sh.showGridLines=false;
  note(wb,sh,'A1',prefix+'Base : 8 317 profils calibrés sur des marges démographiques 2024, auxquels sont ajoutés 200 cas pédagogiques. Source des marges : rapport ESG 2024 p.73 '+esg);
  return sh;
}

for(const [file,sheet,key] of [['bands','Bands','bands'],['market','Market','market'],['cas_remuneration','Cas','cas'],['employes','Employes','employes']]){
  const wb=Workbook.create();
  const sh=writeTable(wb,sheet,data[key]);
  if(file==='bands'||file==='market'){
    note(wb,sh,'B1',prefix+'13 familles et niveaux 1 (haut) à 7 (bas) du projet. Grilles et percentiles hypothétiques, non publiés par AWB. Repères partiels de salaires bruts mensuels 2026 : '+sal+'. Interpolations documentées dans RECHERCHE_ET_METHODE.md.');
  }
  if(file==='cas_remuneration'){
    const n=data.cas.length+1;
    for(const [column,formula] of [['R','=J2/L2'],['S','=J2/Q2-1'],['V','=U2-J2']]){
      sh.getRange(`${column}2`).formulas=[[formula]];
      sh.getRange(`${column}2:${column}${n}`).fillDown();
    }
    const hs=writeTable(wb,'Historique',data.historique);
    for(let i=0;i<data.historique.length;i++){
      if(data.historique[i].Annee!==2022)hs.getRange(`L${i+2}`).formulas=[[`=G${i+2}/G${i+1}-1`]];
    }
    note(wb,hs,'A1',prefix+'Parcours fictifs de 2022 à 2026. Revalorisation des grilles supposée de 2,5 %/an. Aucune série historique de paie AWB utilisée. Les pairs sont comparés uniquement à la date 2026.');
    const guide=wb.worksheets.add('Lecture');
    guide.getRange('A1:B12').values=[
      ['Point','Définition'],
      ['Nature','200 cas entièrement fictifs, présents aussi dans employes.xlsx.'],
      ['Unité',units],
      ['Situation observée','Fixe_2026_kMAD est le salaire simulé actuel. La cible proposée ne le remplace pas.'],
      ['Décision','Cible_Proposee_kMAD est une proposition illustrative au 16/11/2026.'],
      ['Coût','Différence annuelle de fixe, hors charges, bonus, avantages et prorata de date.'],
      ['Pairs','Comparaison avec les seuls 8 317 profils de base, hors 200 cas ajoutés.'],
      ['Repli','Métier + niveau + ancienneté, puis métier + niveau, puis CompaRatio du niveau si moins de 15 pairs.'],
      ['Historique','5 observations par cas. Passé imaginé et évolution nominale des grilles supposée à 2,5 %/an.'],
      ['Positionnement bas','Peut refléter apprentissage ou rattrapage différé. La justification est propre à chaque scénario.'],
      ['Positionnement haut','Peut refléter expertise rare ou salaire historique. Aucune diminution du fixe n’est proposée.'],
      ['Évaluation IA','Les scénarios ne sont pas des étiquettes de vérité réelles. Ne pas injecter ce classeur dans les variables du modèle.'],
    ];
    guide.getRange('A1:B12').format={font:{name:'Arial',size:11},wrapText:true,verticalAlignment:'center',rowHeight:55};
    guide.getRange('A1:B1').format={fill:'#22374A',font:{bold:true,color:'#FFFFFF'},rowHeight:28};
    guide.getRange('A1:A12').format.columnWidth=25;
    guide.getRange('B1:B12').format.columnWidth=110;
    guide.showGridLines=false;
  }
  wb.recalculate();
  const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:10},summary:'Contrôle erreurs'});
  console.log(file,errors.ndjson);
  // Contrôle visuel d'un échantillon de chaque feuille, plus les colonnes clés des salariés/cas.
  const ranges=file==='cas_remuneration'?[['Cas','A1:H7'],['Cas','J1:N7'],['Cas','T1:Y5'],['Historique','A1:N7'],['Lecture','A1:B12']]:
               file==='employes'?[['Employes','A1:H8'],['Employes','I1:U8']]:[[sheet,'A1:G10']];
  for(let i=0;i<ranges.length;i++){
    const [sheetName,range]=ranges[i];
    const preview=await wb.render({sheetName,range,scale:1,format:'png'});
    await fs.writeFile(path.join(here,`apercu_${file}_${i}.png`),new Uint8Array(await preview.arrayBuffer()));
  }
  await (await SpreadsheetFile.exportXlsx(wb)).save(path.join(out,`${file}.xlsx`));
  console.log(`Exporté ${file}.xlsx : ${data[key].length} lignes`);
}
