"""Paired validation of the quarterly pilot. Requires Python 3.10+ and NumPy."""
import csv, json, sys
from collections import defaultdict
from datetime import date, timedelta
from math import log1p, exp, sqrt
from pathlib import Path
from statistics import mean, stdev
from hashlib import sha256

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT/'data/paper-tools/deps'))
import numpy as np

HORIZON = timedelta(days=90)
OUT = ROOT/'results/paired-pmd'
CACHE = ROOT/'results/y-audit/pmd_y0_y3_cache.json'

# Original diagnostic feature transforms, fractional recall and regularized fit.
def feat_m2(row):
    return (
        log1p(row["pastChanges"]),
        log1p(row["recency"]),
        log1p(row["churn"]),
        log1p(row["age"]),
        log1p(row["bytes"]),
    )


def feat_m3(row):
    return (
        *feat_m2(row),
        log1p(row["debtCount"]),
        row["severity"] / 5.0,
        log1p(row["density"]),
    )


def recall_fc(group, score_fn, pos_fn, frac=0.10):
    items = sorted(((score_fn(r), 1 if pos_fn(r) else 0) for r in group), reverse=True)
    positives = sum(y for _, y in items)
    budget = int(len(items) * frac)
    if not budget or not positives:
        return None
    cutoff = items[budget - 1][0]
    above = [y for v, y in items if v > cutoff]
    tied = [y for v, y in items if v == cutoff]
    w = (budget - len(above)) / len(tied)
    return (sum(above) + w * sum(tied)) / positives


def recall_ea(group, prob_fn, pos_fn, frac=0.10):
    total_bytes = sum(r["bytes"] for r in group)
    positives = sum(1 for r in group if pos_fn(r))
    if not positives or total_bytes <= 0:
        return None
    scored = sorted(
        ((prob_fn(r) / max(r["bytes"], 1.0), r["bytes"], 1 if pos_fn(r) else 0) for r in group),
        reverse=True,
    )
    budget = frac * total_bytes
    used = 0.0
    cap = 0.0
    i = 0
    while i < len(scored):
        j = i
        while j < len(scored) and scored[j][0] == scored[i][0]:
            j += 1
        chunk = scored[i:j]
        gb = sum(c[1] for c in chunk)
        gp = sum(c[2] for c in chunk)
        if used + gb <= budget:
            used += gb
            cap += gp
        else:
            rem = max(0.0, budget - used)
            if gb > 0 and rem > 0:
                cap += gp * (rem / gb)
            break
        i = j
    return cap / positives


def fit_logistic_custom(train, features, pos_fn, penalty=0.01):
    x = np.array([features(r) for r in train])
    center = x.mean(axis=0)
    spread = x.std(axis=0)
    spread[spread == 0] = 1
    x_norm = np.column_stack((np.ones(len(x)), (x - center) / spread))
    y = np.array([1.0 if pos_fn(r) else 0.0 for r in train])
    reg = np.diag([0, *([penalty] * (x_norm.shape[1] - 1))])
    w = np.zeros(x_norm.shape[1])
    for _ in range(1, 101):
        p = 1.0 / (1.0 + np.exp(-np.clip(x_norm @ w, -700, 700)))
        grad = x_norm.T @ (p - y) / len(x_norm) + reg @ w
        if np.max(np.abs(grad)) < 1e-8:
            def score_logit(row):
                return float(w[0] + ((np.asarray(features(row)) - center) / spread) @ w[1:])

            def score_prob(row):
                z = score_logit(row)
                return 1.0 / (1.0 + exp(-max(-50.0, min(50.0, z))))

            return score_logit, score_prob
        hess = (x_norm.T * (p * (1 - p))) @ x_norm / len(x_norm) + reg
        w -= np.linalg.solve(hess, grad)
    raise ArithmeticError("logistic regression failed to converge")


TARGETS = dict(A=lambda r:r['outcome']!='Y0',
               B=lambda r:r['outcome'] in ('Y2','Y3_overlap'),
               C=lambda r:r['outcome']=='Y3_overlap',
               D=lambda r:r['y3_resolved'])
FEATURES = dict(Count=lambda r:(log1p(r['debtCount']),),
                M2=feat_m2, M2Count=lambda r:feat_m3(r)[:6],
                M2Sloc=lambda r:feat_m2(r)+(log1p(r['sloc']),),
                M3=feat_m3)
METHODS = [*FEATURES,'RawCount','Blend','Dynamic','BAWP','Oracle']


def evaluate(panel):
    groups = defaultdict(list)
    for r in panel:
        groups[r['project'],date.fromisoformat(r['date'])].append(r)
    rows, coverage = [], []
    history = defaultdict(list)
    for (p,t),g in sorted(groups.items()):
        train = [r for (q,s),grp in groups.items() if q!=p and s+HORIZON<t for r in grp]
        for name,pos in TARGETS.items():
            n = sum(map(pos,g))
            reason = ('small' if len(g)<20 else 'no_positive' if not n else
                      'no_train' if len(set(map(pos,train)))<2 else 'ok')
            base = dict(project=p,date=t,target=name,files=len(g),positive=n,train=len(train))
            coverage.append(dict(**base,status=reason))
            if reason!='ok':
                continue
            models = {k:fit_logistic_custom(train,f,pos) for k,f in FEATURES.items()}
            def blend(r):
                return (models['M2'][1](r)+models['M3'][1](r))/2
            models['Blend'] = blend,blend
            def raw_count(r):
                return r['debtCount']
            models['RawCount'] = raw_count,raw_count
            for metric,fn,index in [('FC',recall_fc,0),('EA',recall_ea,1)]:
                scores = {k:fn(g,m[index],pos) for k,m in models.items()}
                hist = history[p,name,metric]
                d = [delta for s,delta in hist if s+HORIZON<t]
                gate = len(d)>=3 and mean(d) > 0.5*stdev(d)/sqrt(len(d))
                dynamic = bool(d) and mean(d)>0
                scores.update(Dynamic=scores['M3' if dynamic else 'M2'],
                              BAWP=scores['M3' if gate else 'M2'],
                              Oracle=max(scores['M2'],scores['M3']))
                hist.append((t,scores['M3']-scores['M2']))
                rows.append(dict(**base,metric=metric,history=len(d),use_M3=int(gate),**scores))
    return rows,coverage


def summarize(rows):
    sets = [{(r['project'],r['date']) for r in rows if r['target']==k} for k in TARGETS]
    common = set.intersection(*sets)
    for scope in ('original','common'):
        for name in TARGETS:
            for metric in ('FC','EA'):
                by = defaultdict(list)
                for r in rows:
                    if r['target']==name and r['metric']==metric:
                        if scope=='original' or (r['project'],r['date']) in common:
                            by[r['project']].append(r)
                for p in [*by,'MACRO']:
                    groups = list(by.values()) if p=='MACRO' else [by[p]]
                    flat = sum(groups,[])
                    if not flat:
                        continue
                    scores = {m:100*mean(mean(x[m] for x in g) for g in groups) for m in METHODS}
                    delta = {m+'_pp':scores[m]-scores['M2'] for m in METHODS if m!='M2'}
                    losses = {m+'_losses':sum(x[m]<x['M2']-1e-12 for x in flat)
                              for m in ('M3','BAWP','Dynamic','Blend')}
                    yield dict(scope=scope,target=name,metric=metric,project=p,snapshots=len(flat),
                               positives=sum(x['positive'] for x in flat),gate_M3=sum(x['use_M3'] for x in flat),
                               **{k:round(v,5) for k,v in (scores|delta).items()},**losses)


def sensitivity(rows):
    """Reweight fixed predictions. Omitting an evaluation date does not refit the gate."""
    for metric in ('FC','EA'):
        selected = [r for r in rows if r['target']=='D' and r['metric']==metric]
        for omit in [None,*selected]:
            by = defaultdict(list)
            for r in selected:
                if r is not omit:
                    by[r['project']].append(r)
            for weight in (['equal','positives'] if omit is None else ['equal']):
                def avg(group,m):
                    weights = [r['positive'] if weight=='positives' else 1 for r in group]
                    return sum(w*r[m] for w,r in zip(weights,group))/sum(weights)
                score = {m:100*mean(avg(g,m) for g in by.values()) for m in METHODS}
                yield dict(metric=metric,weight=weight,omit_project=omit['project'] if omit else '',
                           omit_date=omit['date'] if omit else '',**{m+'_pp':round(v-score['M2'],5)
                           for m,v in score.items() if m!='M2'})


def write(name,rows):
    with (OUT/name).open('w',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    data = CACHE.read_bytes()
    panel = json.loads(data)
    assert len({(r['project'],r['date'],r['path']) for r in panel})==len(panel)
    assert all(not r['y3_resolved'] or r['outcome']=='Y3_overlap' for r in panel)
    rows,coverage = evaluate(panel)
    assert all(0<=r[m]<=1.00000001 for m in METHODS for r in rows)
    assert all(r['BAWP']<=r['Oracle'] and (not r['use_M3'] or r['history']>=3) for r in rows)
    write('snapshots.csv',rows)
    write('coverage.csv',coverage)
    write('summary.csv',list(summarize(rows)))
    write('sensitivity.csv',list(sensitivity(rows)))
    print(len(panel),sha256(data).hexdigest(),np.__version__)
