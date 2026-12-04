"""Post-review sensitivity analyses on the frozen panels and local Git objects."""

import argparse
from bisect import bisect_right
from collections import defaultdict
from datetime import date
from itertools import accumulate
import csv
import json
from math import log1p
from pathlib import Path
from random import Random
import sqlite3
from statistics import mean
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from experiment import HORIZON, score_at_budgets
from review_frozen import fit as original_fit
from modern_replication import git
from paired_recall import block_mean, interval

OUTPUT = ROOT / 'submission/revision/tables'
REPOS = dict(archiva='archiva', codec='commons-codec', dbutils='commons-dbutils',
             httpcore='httpcomponents-core', zookeeper='zookeeper',
             net='commons-net', collections='commons-collections', bcel='commons-bcel',
             **{name:name for name in ('commons-exec','commons-fileupload','commons-io',
                                       'commons-cli','commons-jexl')})
DAY = 86400
EPOCH = date(1970, 1, 1)
MASS = '46aec2fa3e3386eeed9f19e9c17446837978d3f1'


def read(path):
    return json.loads((ROOT / path).read_bytes())


def export(name, rows):
    with (OUTPUT / name).open('w', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def timestamp(value):
    return (date.fromisoformat(value) - EPOCH).days * DAY


def augment(project, groups, db, head):
    repo = ROOT / 'data/repos' / REPOS[project.split(':')[-1]]
    joined = dict(db.execute("""
        SELECT DISTINCT COMMIT_HASH, unixepoch(COMMITTER_DATE)
        FROM GIT_COMMITS WHERE PROJECT_ID=? AND IN_MAIN_BRANCH='True'
        AND unixepoch(COMMITTER_DATE) IS NOT NULL
    """, (project,)))
    commits = git(repo, 'log', '--first-parent', '--reverse', '--format=%H %ct',
                  head).decode().splitlines()
    tree_ids, git_stamps = zip(*(row.split() for row in commits))
    prefix = list(accumulate(map(int, git_stamps), max))
    paths = {row['path'] for group in groups.values() for row in group}
    events = defaultdict(list)
    raw = git(repo, 'log', '--all', '--no-renames', '--numstat', '-z',
              '--format=%x1e%H').decode('utf8')
    for record in raw.split('\x1e')[1:]:
        commit, *changes = record.strip('\0').split('\0')
        if commit not in joined:
            continue
        for change in changes:
            parts = change.lstrip('\n').split('\t', 2)
            if len(parts) != 3 or parts[2] not in paths:
                continue
            added, removed, path = parts
            churn = int(added) + int(removed) if added.isdigit() and removed.isdigit() else 0
            events[path].append((joined[commit], churn))
    histories = {path: sorted(items) for path, items in events.items()}
    timing = {path: [stamp for stamp, _ in items] for path, items in histories.items()}
    output = {}
    diagnostics = []
    for cutoff, group in sorted(groups.items()):
        at = timestamp(cutoff)
        index = bisect_right(prefix, at) - 1
        tree = {}
        if index >= 0:
            for entry in git(repo, 'ls-tree', '-rlz', tree_ids[index]).decode('utf8').split('\0'):
                if entry:
                    metadata, path = entry.split('\t', 1)
                    size = metadata.split()[-1]
                    if path in paths and size.isdigit():
                        tree[path] = int(size)
        eligible = []
        for row in group:
            path = row['path']
            stamps = timing.get(path, [])
            end = bisect_right(stamps, at)
            start = bisect_right(stamps, at - 90 * DAY)
            if row['pastChanges'] != end - start:
                raise ValueError(f'History reconstruction mismatch for {project} {cutoff} {path}')
            if path not in tree:
                continue
            size = tree[path]
            recency = (at - stamps[end - 1]) / DAY
            age = (at - stamps[0]) / DAY
            churn = sum(value for _, value in histories[path][start:end])
            eligible.append(dict(row, rich=(log1p(end-start), log1p(recency),
                                             log1p(churn), log1p(age)),
                                 size=log1p(size), density=row['debtCount']/max(size, 1)*1024))
        output[cutoff] = eligible
        diagnostics.append(dict(project=project, date=cutoff, tree=tree_ids[index] if index >= 0 else '',
                                original=len(group), present=len(eligible),
                                positive_original=sum(r['futureChanges'] > 0 for r in group),
                                positive_present=sum(r['futureChanges'] > 0 for r in eligible)))
    return output, diagnostics


def warning(row):
    return log1p(row['debtCount']), row['severity']/5, log1p(row['oldestDebtDays'])/5


MODELS = {
    'M0': lambda row: row['rich'][:1],
    'M1': lambda row: row['rich'],
    'M2': lambda row: (*row['rich'], row['size']),
    'M3': lambda row: (*row['rich'], row['size'], *warning(row)),
    'M3_density': lambda row: (*row['rich'], row['size'], log1p(row['density']), *warning(row)[1:]),
    'M3_interaction': lambda row: (*row['rich'], row['size'], *warning(row),
                                   warning(row)[0]*warning(row)[1]),
    'M3_no_severity': lambda row: (*row['rich'], row['size'], warning(row)[0], warning(row)[2]),
}


def fit(train, features, penalty):
    x = np.array([features(row) for row in train])
    center = x.mean(axis=0)
    spread = x.std(axis=0)
    spread[spread == 0] = 1
    x = np.column_stack((np.ones(len(x)), (x-center)/spread))
    y = np.array([row['futureChanges'] > 0 for row in train])
    regularizer = np.diag([0, *([penalty]*(x.shape[1]-1))])
    weights = np.zeros(x.shape[1])
    for iteration in range(1, 101):
        p = 1/(1+np.exp(-np.clip(x@weights, -700, 700)))
        gradient = x.T@(p-y)/len(x) + regularizer@weights
        if np.max(np.abs(gradient)) < 1e-8:
            def score(row):
                return float(weights[0]+((np.asarray(features(row))-center)/spread)@weights[1:])
            return score, weights, iteration
        hessian = (x.T*(p*(1-p)))@x/len(x) + regularizer
        weights -= np.linalg.solve(hessian, gradient)
    raise RuntimeError('Logistic fit did not converge')


def scores(groups, development, keys):
    results, coefficients = [], []
    cache = {}
    for project, cutoff in sorted(keys):
        group = groups[project][cutoff]
        limit = (date.fromisoformat(cutoff)-HORIZON).isoformat()
        train = [row for row in development if row['date'] < limit]
        if len(group) < 20 or not any(r['futureChanges'] for r in group):
            continue
        if len({r['futureChanges'] > 0 for r in train}) < 2:
            continue
        for model, features in MODELS.items():
            for penalty in (0.001, 0.01, 0.1) if model in ('M2','M3') else (0.01,):
                key = (len(train), model, penalty)
                if key not in cache:
                    cache[key] = fit(train, features, penalty)
                scorer, weights, iteration = cache[key]
                for metric in score_at_budgets(group, scorer):
                    results.append(dict(project=project, date=cutoff, model=model,
                                        penalty=penalty, **metric))
                if penalty == 0.01 and model == 'M3':
                    coefficients.append(dict(project=project, date=cutoff, iterations=iteration,
                                             **dict(zip(['intercept','frequency','recency','churn','age',
                                                         'size','count','severity','warning_age'], weights))))
    return results, coefficients


def cutoff_sensitivity(groups, development, keys):
    """Refit the frozen model specification after applying the tree filter."""
    fits = {}
    records = []
    for project, cutoff in sorted(keys):
        group = groups[project][cutoff]
        if len(group) < 20 or not any(r['futureChanges'] for r in group):
            continue
        limit = (date.fromisoformat(cutoff)-HORIZON).isoformat()
        train = [r for r in development if r['date'] < limit]
        if len({r['futureChanges'] > 0 for r in train}) < 2:
            continue
        if len(train) not in fits:
            fits[len(train)] = {
                'git': lambda row: row['pastChanges'],
                'sonar': original_fit(train, warning),
                'combined': original_fit(train, lambda row: (log1p(row['pastChanges']), *warning(row))),
            }
        for model, scorer in fits[len(train)].items():
            for metric in score_at_budgets(group,scorer):
                records.append(dict(project=project,date=cutoff,model=model,**metric))
    return records


def summarize(rows):
    per_project = defaultdict(list)
    for row in rows:
        per_project[row['model'], row['penalty'], row['fraction'], row['project']].append(row)
    summaries = []
    for (model, penalty, fraction, project), values in per_project.items():
        summaries.append(dict(model=model, penalty=penalty, fraction=fraction, project=project,
                              snapshots=len(values), recall=mean(r['recall'] for r in values)))
    return summaries


def paired(rows):
    by_key = {(r['model'],r['penalty'],r['fraction'],r['project'],r['date']): r['recall'] for r in rows}
    output = []
    for model, base in [('M1','M0'),('M2','M1'),('M3','M2'),('M3_density','M2'),
                        ('M3_interaction','M3'),('M3_no_severity','M2')]:
        for penalty in (0.001,0.01,0.1) if model == 'M3' else (0.01,):
            for fraction in (0.05,0.10,0.20):
                groups = defaultdict(list)
                for (name, reg, budget, project, cutoff), recall in by_key.items():
                    if (name,reg,budget)==(model,penalty,fraction):
                        groups[project].append(recall-by_key[base,penalty,fraction,project,cutoff])
                rng = Random(20261129)
                draws = [mean(block_mean(values,3,rng) for values in groups.values()) for _ in range(5000)]
                low, high = interval(draws)
                output.append(dict(model=model,baseline=base,penalty=penalty,fraction=fraction,
                                   snapshots=sum(map(len,groups.values())),
                                   project_pp=100*mean(map(mean,groups.values())),
                                   snapshot_pp=100*mean(d for values in groups.values() for d in values),
                                   lower_pp=100*low,upper_pp=100*high))
    return output


def modern_sensitivity():
    repo = ROOT/'data/repos/jfreechart'
    paths = set(git(repo,'show','--format=','--name-only',MASS).decode().splitlines())
    rows = [r for r in read('results/modern/panel.json') if r['project']=='jfreechart']
    groups = defaultdict(list)
    for row in rows:
        groups[row['date']].append(row)
    patch = git(repo,'show','--format=','--unified=0',MASS,'--','src/main/java').decode()
    changed = [line[1:].lstrip() for line in patch.splitlines()
               if line.startswith(('+','-')) and not line.startswith(('+++','---'))]
    assert changed and all(line.startswith(('*','/*','//')) for line in changed)
    result = []
    for policy in ('original','exclude_header_commit'):
        for cutoff, group in sorted(groups.items()):
            if policy == 'exclude_header_commit' and cutoff == '2022-01-01':
                group = [dict(r,futureChanges=r['futureChanges']-int(r['path'] in paths)) for r in group]
                assert min(r['futureChanges'] for r in group) >= 0
                assert sum(r['futureChanges'] > 0 for r in group) == 43
            for method in ('pastChanges','debtCount','severity'):
                for metric in score_at_budgets(group, lambda r:r[method]):
                    result.append(dict(policy=policy,date=cutoff,method=method,**metric))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extended', action='store_true', help='Evaluate the six new holdouts')
    extended = parser.parse_args().extended
    if extended:
        paths = ('submission/revision/supplementary/historical-extension',)
        outputs = ('evaluation',)
        prefix = 'review-extension-'
    else:
        paths = ('results/holdout', 'results/external-cohort')
        outputs = ('codec','evaluation')
        prefix = 'review-'
    development = read('results/panel.json')
    keys = {(r['project'],r['date']) for folder,name in zip(paths,outputs)
            for r in read(f'{folder}/{name}.json')['records']}
    raw = defaultdict(lambda: defaultdict(list))
    training_projects = {r['project'] for r in development}
    for row in development:
        raw[row['project']][row['date']].append(row)
    for folder in paths:
        for row in read(f'{folder}/panel.json'):
            if row['project'] not in training_projects:
                raw[row['project']][row['date']].append(row)
    manifest_path = OUTPUT/(prefix+'git-heads.json')
    if manifest_path.exists():
        heads = json.loads(manifest_path.read_text())
    else:
        heads = {}
        for project in raw:
            p = project.split(':')[-1]
            heads[p] = git(ROOT/'data/repos'/REPOS[p],'rev-parse','HEAD').decode().strip()
        manifest_path.write_text(json.dumps(heads,indent=2)+'\n')
    data, eligibility = {}, []
    with sqlite3.connect((ROOT/'data/td_V2.db').as_uri()+'?mode=ro',uri=True) as db:
        for project, groups in raw.items():
            print('Reconstructing',project,flush=True)
            data[project], audit = augment(project,groups,db,heads[project.split(':')[-1]])
            eligibility.extend(audit)
    training = [r for p in sorted(training_projects) for group in data[p].values() for r in group]
    metrics, coefficients = scores(data,training,keys)
    export(prefix+'eligibility.csv',eligibility)
    if not extended:
        export('review-cutoff-sensitivity.csv',cutoff_sensitivity(data,training,keys))
    export(prefix+'rich-scores.csv',metrics)
    export(prefix+'rich-summary.csv',summarize(metrics))
    export(prefix+'rich-paired.csv',paired(metrics))
    export(prefix+'rich-coefficients.csv',coefficients)
    if not extended:
        export('review-pmd-sensitivity.csv',modern_sensitivity())


if __name__ == '__main__':
    main()

