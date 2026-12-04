"""Refit original models on the frozen development panel and export all budgets."""
from pathlib import Path
from collections import defaultdict
from datetime import date
from functools import partial
import csv
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from feature_ablation import MODELS, select_features
from experiment import HORIZON, fit, score_at_budgets

def read(path):
    return json.loads((ROOT / path).read_bytes())

def main():
    development = read('results/panel.json')
    fits = {}
    output = []
    for folder, filename in [('holdout', 'codec'), ('external-cohort', 'evaluation')]:
        groups = defaultdict(list)
        for row in read(f'results/{folder}/panel.json'):
            groups[row['project'], row['date']].append(row)
        for record in read(f'results/{folder}/{filename}.json')['records']:
            key = record['lastTrainingDate']
            if key not in fits:
                limit = date.fromisoformat(record['date']) - HORIZON
                train = [r for r in development if date.fromisoformat(r['date']) < limit]
                assert len(train) == record['trainRows'] and max(r['date'] for r in train) == key
                fits[key] = {name: fit(train, partial(select_features, indices=indices))
                             for name, indices in MODELS.items()}
            scorers = dict(fits[key], recentChanges=lambda r:r['pastChanges'],
                           debtCount=lambda r:r['debtCount'], severity=lambda r:r['severity'])
            for method, score in scorers.items():
                for result in score_at_budgets(groups[record['project'], record['date']], score):
                    if result['fraction'] == .1:
                        assert abs(record['recall'][method] - result['recall']) < 1e-12
                    output.append(dict(project=record['project'], date=record['date'], method=method, **result))
    with (ROOT/'submission/revision/tables/budgets.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)

if __name__ == '__main__':
    main()

