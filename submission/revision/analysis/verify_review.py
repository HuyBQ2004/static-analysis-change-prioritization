"""Audit the post-review score tables and record their exact input hashes."""

from collections import Counter
import csv
from datetime import date
from hashlib import sha256
import json
from statistics import mean

from review import HORIZON, OUTPUT, ROOT, read


def records(name):
    with (OUTPUT/name).open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def run():
    historical_paths = ['results/holdout/codec.json','results/external-cohort/evaluation.json',
                        'submission/revision/supplementary/historical-extension/evaluation.json']
    original, extra = [], []
    for index,path in enumerate(historical_paths):
        target = extra if index==2 else original
        target.extend(read(path)['records'])
    for rows, count, project_count in ((original,112,4),(extra,228,6)):
        assert len(rows)==count and len({r['project'] for r in rows})==project_count
        assert len({(r['project'],r['date']) for r in rows})==count
        for row in rows:
            assert row['project'] not in row['trainingProjects']
            assert date.fromisoformat(row['lastTrainingDate'])+HORIZON < date.fromisoformat(row['date'])
    assert {r['project'] for r in original}.isdisjoint(r['project'] for r in extra)
    for prefix, expected in (('review-',112),('review-extension-',223)):
        data = records(prefix+'rich-scores.csv')
        selected = [r for r in data if r['fraction']=='0.1' and r['penalty']=='0.01']
        groups=Counter((r['project'],r['date']) for r in selected)
        assert len(groups)==expected and set(groups.values())=={7}
        estimates=records(prefix+'rich-paired.csv')
        contrast=next(r for r in estimates if r['model']=='M3' and r['fraction']=='0.1' and r['penalty']=='0.01')
        m2={(r['project'],r['date']):float(r['recall']) for r in selected if r['model']=='M2'}
        m3={(r['project'],r['date']):float(r['recall']) for r in selected if r['model']=='M3'}
        assert m2.keys()==m3.keys()
        assert abs(100*mean(m3[k]-m2[k] for k in m2)-float(contrast['snapshot_pp']))<1e-12
    modern=records('review-pmd-quarterly-scores.csv')
    counts=Counter((r['project'],r['date'],r['fraction']) for r in modern)
    assert set(counts.values())=={4}
    for r in modern:
        assert date.fromisoformat(r['last_training_date'])+HORIZON < date.fromisoformat(r['date'])
    quarterly=read('submission/revision/supplementary/pmd-quarterly/evaluation.json')
    scanned=[r for r in quarterly['coverage'] if not r.get('excluded')]
    original_rows=read('results/modern/panel.json')
    old_dates={(r['project'],r['date']) for r in original_rows}
    new_rows=[r for r in read('submission/revision/supplementary/pmd-quarterly/panel.json')
              if (r['project'],r['date']) in old_dates]
    assert new_rows==original_rows
    artifact_paths=[*historical_paths,'results/modern/panel.json',
                    'submission/revision/supplementary/pmd-quarterly/panel.json',
                    'submission/revision/supplementary/pmd-quarterly/evaluation.json']
    artifact_paths.extend(p.relative_to(ROOT).as_posix() for p in sorted(OUTPUT.glob('review-*.csv')))
    summary=dict(original_historical_dates=len(original),additional_historical_dates=len(extra),
                 pmd_scanned_dates=len(scanned),pmd_model_dates=len(counts)//3,
                 original_pmd_rows_reproduced=len(original_rows),
                 sha256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in artifact_paths})
    verification=OUTPUT.parent/'research_audit/review-verification.json'
    verification.write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in summary.items() if k!='sha256'},indent=2))


if __name__=='__main__':
    run()
