"""Generate manuscript tables from the post-review evaluation outputs."""

from collections import defaultdict
import csv
from itertools import combinations
from statistics import correlation, mean, median

from review import OUTPUT, export, read

PAPER = OUTPUT.parent


def records(name):
    with (OUTPUT/name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def table(name, headers, rows, caption, label=None):
    out = [r'\begin{table}[htbp]\centering\small',r'\begin{tabular}{l'+'r'*(len(headers)-1)+'}',
           r'\toprule',' & '.join(headers)+r' \\',r'\midrule']
    out.extend(' & '.join(map(str,row))+r' \\' for row in rows)
    out.extend([r'\bottomrule',r'\end{tabular}',r'\caption{'+caption+'}',
                r'\label{tab:'+(label or name)+'}',r'\end{table}'])
    (OUTPUT/f'{name}.tex').write_text('\n'.join(out)+'\n',encoding='utf8')


def original_summary():
    group = defaultdict(list)
    for r in records('budgets.csv'):
        if r['fraction']=='0.1':
            group[r['project'].split(':')[-1],r['method']].append(r)
    rows = []
    for project in sorted({project for project,_ in group}):
        data = group[project,'recentChanges']
        rows.append((project,len(data),f"{100*mean(float(r['expectedRandomRecall']) for r in data):.2f}",
                     *[f"{100*mean(float(r['recall']) for r in group[project,method]):.2f}"
                       for method in ('recentChanges','debtCount','sonarOnly','all')]))
    table('review-random',['Project','Dates','Random','Git','Count','Sonar-only','Combined'],rows,
          r'Recall (\%) at the 10\% budget. Random is the mean of $\lfloor 0.10N\rfloor/N$ over the same dates.')


def rich_summary():
    rows=[]
    for r in records('review-rich-paired.csv'):
        if r['penalty']=='0.01' and (r['fraction']=='0.1' or r['model']=='M3'):
            model = {'M3_density':'M3 density','M3_interaction':'M3 interaction',
                     'M3_no_severity':'M3 without severity'}.get(r['model'],r['model'])
            rows.append((f"{model} $-$ {r['baseline']}",rf"{100*float(r['fraction']):.0f}\%",
                         f"{float(r['project_pp']):+.2f}",f"{float(r['snapshot_pp']):+.2f}",
                         f"[{float(r['lower_pp']):+.2f}, {float(r['upper_pp']):+.2f}]"))
    table('review-rich',['Paired contrast','Budget','Project mean','Snapshot mean',r'95\% interval'],rows,
          'Recall differences in percentage points on cutoff-tree-filtered candidates. '
          'Intervals are conditional on the observed projects.')


def quarterly():
    rows=[]
    group=defaultdict(dict)
    for r in records('review-pmd-quarterly-summary.csv'):
        if r['fraction']=='0.1':
            group[r['project']][r['method']]=r
    for p, methods in sorted(group.items()):
        scores=[float(methods[m]['recall']) for m in ('Git count','PMD count','Git logistic','Git + PMD')]
        rows.append((p,methods['Git + PMD']['snapshots'],*[f'{100*v:.2f}' for v in scores],
                     f'{100*(scores[-1]-scores[-2]):+.2f}'))
    table('review-pmd-quarterly',['Project','Dates','Git count','PMD count','Git model','Git+PMD',r'$\Delta$'],
          rows, r'Quarterly PMD holdouts. Recall (\%) and paired difference (pp) at 10\% '
          'on dates with positive candidates and eligible training labels.')


def historical_extension():
    group=defaultdict(list)
    for r in read('submission/revision/supplementary/historical-extension/evaluation.json')['records']:
        group[r['project']].append(r)
    rows=[]
    for p, tests in sorted(group.items()):
        avg={m:100*mean(r['recall'][m] for r in tests)
             for m in ('history','debtCount','sonarOnly','all')}
        rows.append((p.split(':')[-1],len(tests),*[f'{v:.2f}' for v in avg.values()],
                     f"{avg['all']-avg['history']:+.2f}"))
    table('review-extension',['Project','Dates','Git','Count','Sonar-only','Combined',r'$\Delta$'],
          rows, r'Additional historical holdouts. Recall (\%) and combined minus Git (pp) at the 10\% budget.')


def project_models():
    models = ('M0', 'M1', 'M2', 'M3')
    rows = []
    for cohort, filename in [('Original', 'review-rich-summary.csv'),
                             ('Extension', 'review-extension-rich-summary.csv')]:
        by_project = defaultdict(dict)
        for r in records(filename):
            if r['penalty'] == '0.01' and r['fraction'] == '0.1' and r['model'] in models:
                by_project[r['project']][r['model']] = r
        for project, scores in sorted(by_project.items()):
            values = [100 * float(scores[m]['recall']) for m in models]
            rows.append((cohort, project.split(':')[-1], scores['M0']['snapshots'],
                         *[f'{v:.2f}' for v in values], f'{values[3]-values[2]:+.2f}'))
    table('review-project-models', ['Cohort', 'Project', 'Dates', *models, 'M3 $-$ M2'],
          rows, r'Mean recall (\%) by held-out project at the 10\% budget on cutoff-tree-filtered candidates. The last column gives the paired difference in percentage points at the primary penalty of 0.01.')


def project_diagnostics():
    scored={(r['project'],r['date']) for r in records('budgets.csv')}
    panels=defaultdict(list)
    for folder in ('holdout','external-cohort'):
        for r in read(f'results/{folder}/panel.json'):
            if (r['project'],r['date']) in scored:
                panels[r['project']].append(r)
    diagnostics=[]
    associations=[]
    features=('pastChanges','debtCount','oldestDebtDays','severity')
    for project, group in sorted(panels.items()):
        dates=defaultdict(list)
        for r in group:
            dates[r['date']].append(r)
        diagnostics.append(dict(project=project,start=min(dates),end=max(dates),dates=len(dates),
                                median_candidates=median(map(len,dates.values())),
                                mean_positive_rate=mean(mean(r['futureChanges']>0 for r in g)
                                                        for g in dates.values()),
                                **{'median_'+k:median(r[k] for r in group) for k in features}))
        for x,y in combinations(features,2):
            u=[r[x] for r in group]
            v=[r[y] for r in group]
            value=correlation(u,v,method='ranked') if min(u)!=max(u) and min(v)!=max(v) else None
            associations.append(dict(project=project,first=x,second=y,spearman=value))
    export('review-project-diagnostics.csv',diagnostics)
    export('review-feature-correlation.csv',associations)


if __name__=='__main__':
    original_summary()
    rich_summary()
    project_diagnostics()
    if (OUTPUT/'review-pmd-quarterly-summary.csv').exists():
        quarterly()
    if (PAPER/'supplementary/historical-extension/evaluation.json').exists():
        historical_extension()
        project_models()
