"""Fit matched Git and Git-plus-warning models on the expanded PMD cohort."""

from collections import defaultdict
from datetime import date
from math import log1p
from statistics import mean

from review import HORIZON, MASS, ROOT, export, fit, git, read, score_at_budgets

DIRECTORY = 'submission/revision/supplementary/pmd-quarterly'


def git_features(row):
    return (log1p(row['pastChanges']),)


def warning_features(row):
    return (*git_features(row), log1p(row['debtCount']), row['severity']/5)


def evaluate(panel):
    groups = defaultdict(list)
    for row in panel:
        groups[row['project'],row['date']].append(row)
    output = []
    for (project, cutoff), group in sorted(groups.items()):
        limit = (date.fromisoformat(cutoff)-HORIZON).isoformat()
        train = [r for r in panel if r['project'] != project and r['date'] < limit]
        if len({r['futureChanges'] > 0 for r in train}) < 2 or not any(r['futureChanges'] for r in group):
            continue
        scorers = {'Git count': lambda r:r['pastChanges'],
                   'PMD count': lambda r:r['debtCount']}
        for name, features in [('Git logistic',git_features),('Git + PMD',warning_features)]:
            scorers[name], _, _ = fit(train,features,0.01)
        for name, scorer in scorers.items():
            for metric in score_at_budgets(group,scorer):
                output.append(dict(project=project,date=cutoff,method=name,train_rows=len(train),
                                   last_training_date=max(r['date'] for r in train),**metric))
    return output


def summarize(output):
    recall = defaultdict(list)
    for r in output:
        recall[r['project'],r['fraction'],r['method']].append(r['recall'])
    return [dict(project=p,fraction=b,method=m,snapshots=len(r),recall=mean(r))
            for (p,b,m),r in recall.items()]


def main():
    panel = read(f'{DIRECTORY}/panel.json')
    scores = evaluate(panel)
    export('review-pmd-quarterly-scores.csv',scores)
    export('review-pmd-quarterly-summary.csv',summarize(scores))
    repo = ROOT/'data/repos/jfreechart'
    paths = set(git(repo,'show','--format=','--name-only',MASS).decode().splitlines())
    for row in panel:
        if row['project']=='jfreechart' and row['date']=='2022-01-01' and row['path'] in paths:
            row['futureChanges'] -= 1
            assert row['futureChanges'] >= 0
    scores = evaluate(panel)
    export('review-pmd-quarterly-header-sensitivity.csv',scores)
    export('review-pmd-quarterly-header-summary.csv',summarize(scores))


if __name__=='__main__':
    main()
