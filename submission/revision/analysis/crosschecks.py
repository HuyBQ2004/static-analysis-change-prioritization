"""Independent eligibility reconstruction and expanded evidence map."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import ROOT,D,read,csvout,by,mean
import csv,hashlib,json,math
from datetime import date,timedelta
def records(path):
    with path.open(encoding='utf-8-sig') as stream:return list(csv.DictReader(stream))
def same(a,b):
    return a==b or isinstance(a,(float,int)) and isinstance(b,(float,int)) and math.isclose(a,b,abs_tol=1e-12)
def main():
    dev=read('results/panel.json')
    recorded=set()
    for folder,stem in [('holdout','codec'),('external-cohort','evaluation')]:
        scores=read(f'results/{folder}/{stem}.json')
        selected=scores['held_out'];selected={selected} if isinstance(selected,str) else set(selected)
        groups=by(read(f'results/{folder}/panel.json'),['project','date'])
        actual={(r['project'],r['date']) for r in scores['records']}
        expected=set()
        for (p,t),rows in groups.items():
            if p not in selected:continue
            end=date.fromisoformat(t)-timedelta(days=90)
            labels={r['futureChanges']>0 for r in dev if date.fromisoformat(r['date'])<end}
            if len(labels)==2 and any(r['futureChanges']>0 for r in rows):expected.add((p,t))
        assert expected==actual and not actual&recorded
        recorded|=actual
    keys=['project','date','validation','method','fraction']
    js=by(read('results/baseline.json'),keys);py=by(read('results/python/baseline.json'),keys)
    assert js.keys()==py.keys() and len(js)==2145
    for k in js:
        a,b=js[k][0],py[k][0]
        assert all(same(a[field],b[field]) for field in a.keys()&b.keys())
    nested=[]
    for path in sorted((ROOT/'results').rglob('*.json')):
        fields=set()
        def walk(value, prefix):
            if isinstance(value,list):
                for v in value:walk(v,prefix+'[]')
            elif isinstance(value,dict):
                for k,v in value.items():walk(v,prefix+'.'+k)
            else:fields.add((prefix,type(value).__name__))
        walk(read(path),'$')
        nested.extend(dict(file=path.relative_to(ROOT).as_posix(),field=k,type=t) for k,t in sorted(fields))
    csvout('research_audit/field-catalog.csv',nested)
    claims=records(D/'research_audit/claims.csv')
    def add(label,path,field,calc,value,status):
        claims.append(dict(claim=label,source=path,fields=field,calculation=calc,verified_value=value,status=status))
    for r in records(D/'tables/budget-summary.csv'):
        add(f"{r['method']} vs history at {r['fraction']}",'tables/budgets.csv','recall,method,fraction,project','equal snapshots within each project, equal projects (pp)',r['delta_vs_history_pp'],'new secondary analysis')
    for r in records(D/'tables/aggregation.csv'):
        if r['block']=='3':add(r['contrast'],'tables/aggregation.csv','snapshot_pp','equal weight per eligible date (pp)',r['snapshot_pp'],'new secondary analysis')
    for r in records(D/'tables/omissions.csv'):
        add(r['contrast']+' omitting '+r['omitted'],'results/external-cohort/paired-recall.json','block_results.3.leaveOneProjectOut','mean over three retained projects (pp)',r['pp'],'stored original estimate')
    add('Maturity and project exclusions','results/{holdout,external-cohort}/panel.json','project,date,futureChanges','independent membership reconstruction for all candidate dates',len(recorded),'independently recalculated')
    add('Pilot baseline JS vs Python','results/{baseline,python/baseline}.json','all common fields','join keyed records, compare numerical fields',len(js),'independently compared')
    csvout('research_audit/evidence.csv',claims)
if __name__=='__main__':main()

