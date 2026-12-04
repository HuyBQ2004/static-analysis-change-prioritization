"""Run from the unzipped workspace. Writes descriptive outputs with original precision."""
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import sys
import zipfile

D = Path(__file__).resolve().parents[1]
ROOT = D.parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'manuscript'),str(ROOT/'data/paper-tools/deps')]
from analysis_code import verify
import numpy as np

def read(p):
    return json.loads((ROOT/p).read_bytes())

def csvout(path, rows):
    with (D/path).open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def by(rows, keys):
    groups=defaultdict(list)
    for row in rows:
        groups[tuple(row[k] for k in keys)].append(row)
    return groups

def main():
    verify()
    files=[]
    for p in sorted((ROOT/'results').rglob('*.json')):
        obj=read(p)
        files.append(dict(file=p.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                          entries=len(obj),fields=' | '.join(obj if isinstance(obj,dict) else obj[0])))
    csvout('research_audit/inventory.csv',files)
    inputs=['results/holdout/codec.json','results/external-cohort/evaluation.json']
    scores=sum((read(p)['records'] for p in inputs),[])
    source=' + '.join(inputs)
    trace=[]
    def claim(name,path,fields,calculation,value,status='independently recalculated'):
        trace.append(dict(claim=name,source=path,fields=fields,calculation=calculation,verified_value=value,status=status))
    pilot=read('results/panel.json')
    panels=[read('results/'+n+'/panel.json') for n in ('holdout','external-cohort')]
    dev={r['project'] for r in pilot}
    assert all([r for r in panel if r['project'] in dev]==pilot for panel in panels)
    panel=pilot+[r for panel in panels for r in panel if r['project'] not in dev]
    assert len(by(panel,['project','date','path']))==len(panel)
    claim('Repeated development observations','results/{holdout,external-cohort}/panel.json','project,date,path and features','rowwise equality with development panel in each file',len(pilot))
    claim('Held-out observations before filtering','results/{holdout,external-cohort}/panel.json','project','remove development IDs before concatenation',len(panel)-len(pilot))
    claim('Eligible historical dates',source,'records.project,date','distinct project and date',len(scores))
    csvout('research_audit/embargo.csv',[{k:r[k] for k in ('project','date','lastTrainingDate','trainingProjects','trainRows')} for r in scores])
    eligible={(r['project'],r['date']) for r in scores}
    groups=by(panel,['project','date'])
    snaps=[dict(project=p,date=d,candidates=len(rows),positive=sum(r['futureChanges']>0 for r in rows),evaluated=(p,d) in eligible) for (p,d),rows in sorted(groups.items())]
    csvout('tables/snapshots.csv',snaps)
    cohorts=[]; features=[]
    for (p,),rows in sorted(by(panel,['project']).items()):
        sub=[r for r in snaps if r['project']==p]
        cohorts.append(dict(project=p,rows=len(rows),snapshots=len(sub),eligible_holdout=sum(r['evaluated'] for r in sub),
            positive_pct=100*mean(r['futureChanges']>0 for r in rows),median_snapshot_positive_pct=median(100*r['positive']/r['candidates'] for r in sub)))
        for key in ('debtCount','oldestDebtDays','severity','pastChanges'):
            a=np.array([r[key] for r in rows])
            features.append(dict(project=p,variable=key,n=len(a),minimum=a.min(),q25=np.quantile(a,.25),median=np.median(a),q75=np.quantile(a,.75),maximum=a.max()))
    csvout('tables/cohorts.csv',cohorts);csvout('tables/features.csv',features)
    contrasts=read('results/external-cohort/paired-recall.json')['block_results']
    robust=[]; omissions=[]; pairs=[]
    for r in contrasts['3']:
        m,b=r['model'],r['baseline']
        ds=[v['recall'][m]-v['recall'][b] for v in scores]
        mac=mean(mean(v['recall'][m]-v['recall'][b] for v in seq) for seq in by(scores,['project']).values())
        assert abs(mac-r['macroDelta'])<1e-12
        name=m+' - '+b
        claim(name,source,'records.recall.'+m+' and '+b,'mean paired difference within project, then mean across four projects (pp)',mac*100)
        for block,items in contrasts.items():
            c=next(x for x in items if x['model']==m and x['baseline']==b)
            robust.append(dict(contrast=name,block=block,project_pp=100*mac,snapshot_pp=100*mean(ds),lo=100*c['macroInterval'][0],hi=100*c['macroInterval'][1]))
        for p,v in r['leaveOneProjectOut'].items():
            omissions.append(dict(contrast=name,omitted=p,pp=100*v))
        for item in r['projects']:
            pairs.append(dict(contrast=name,**item))
    csvout('tables/aggregation.csv',robust);csvout('tables/omissions.csv',omissions);csvout('tables/project_pairs.csv',pairs)
    alt=read(D/'supplementary/retained/scores.json')['records']
    test=by(alt,['project','date'])
    altpanel=read(D/'supplementary/retained/panel.json')
    assert len(set(eligible)&set(test))==112
    closure=[]
    for r in contrasts['3']:
        m,b=r['model'],r['baseline']
        for (p,),seq in by(scores,['project']).items():
            ds=[test[p,v['date']][0]['recall'] for v in seq]
            closure.append(dict(project=p,contrast=m+' - '+b,n=len(seq),original_pp=100*mean(v['recall'][m]-v['recall'][b] for v in seq),retained_pp=100*mean(v[m]-v[b] for v in ds)))
    csvout('tables/closure.csv',closure)
    for (name,),seq in by(closure,['contrast']).items():
        claim(name+' retaining unresolved closures','supplementary/retained/scores.json','records.recall','compare on 112 common dates, macro pp',mean(v['retained_pp'] for v in seq),'new secondary analysis')
    for label, n in [('all alternative panel rows',len(altpanel)),('alternative eligible dates',len(test))]:
        claim(label,'supplementary/retained','panel and records','count',n,'new secondary analysis')
    for (p,),seq in by(read('results/modern/evaluation.json')['summary'],['project']).items():
        vals={v['method']:v['recall'] for v in seq}
        claim(p+' count minus Git','results/modern/evaluation.json','summary.recall','paired means at ten percent (pp)',100*(vals['warningCount']-vals['recentChanges']))
    for path in ('transfer-components','stratified-transfer','stratified-transfer-365','matched-transfer'):
        csvout('tables/'+path+'.csv',read('results/python/'+path+'.json')['summary'])
    csvout('research_audit/claims.csv',trace)
    print('Closure:',len(altpanel),len(test),[(k,round(mean(i['retained_pp'] for i in seq),3)) for k,seq in by(closure,['contrast']).items()])

if __name__=='__main__': main()
