"""Select a small, reproducible set of historical file changes for patch review."""

from collections import defaultdict
from random import Random
import sqlite3

from review import DAY, REPOS, ROOT, export, git, read, timestamp


def main():
    keys = {(r['project'],r['date']) for p in ['holdout/codec','external-cohort/evaluation']
            for r in read(f'results/{p}.json')['records']}
    panels = defaultdict(list)
    for p in ('holdout','external-cohort'):
        for r in read(f'results/{p}/panel.json'):
            if (r['project'],r['date']) in keys and r['futureChanges']:
                panels[r['project']].append(r)
    rng = Random(20261203)
    out = []
    with sqlite3.connect((ROOT/'data/td_V2.db').as_uri()+'?mode=ro',uri=True) as db:
        for project, candidates in sorted(panels.items()):
            repo = ROOT/'data/repos'/REPOS[project.split(':')[-1]]
            revisions = {}
            for key,hash_,time in db.execute("""
                    SELECT a.ANALYSIS_KEY,a.REVISION,unixepoch(c.COMMITTER_DATE)
                    FROM SONAR_ANALYSIS a JOIN GIT_COMMITS c
                    ON a.PROJECT_ID=c.PROJECT_ID AND a.REVISION=c.COMMIT_HASH
                    WHERE a.PROJECT_ID=? AND unixepoch(c.COMMITTER_DATE) IS NOT NULL""",(project,)):
                revisions[key] = (hash_,time)
            issues = defaultdict(list)
            for component,rule,line,opened,closed in db.execute("""
                    SELECT COMPONENT,RULE,START_LINE,CREATION_ANALYSIS_KEY,CLOSE_ANALYSIS_KEY
                    FROM SONAR_ISSUES WHERE PROJECT_ID=? AND TYPE='CODE_SMELL'""",(project,)):
                if opened in revisions and closed in revisions:
                    path=component.rsplit(':',1)[-1]
                    issues[path].append((rule,line,revisions[opened][1],*revisions[closed]))
            commits = dict(db.execute("""
                    SELECT COMMIT_HASH,unixepoch(COMMITTER_DATE) FROM GIT_COMMITS
                    WHERE PROJECT_ID=? AND IN_MAIN_BRANCH='True'""",(project,)))
            ordered = sorted(candidates,key=lambda r:(r['date'],r['path']))
            rng.shuffle(ordered)
            found = set()
            for r in ordered:
                at=timestamp(r['date'])
                path=r['path']
                closings=[v for v in issues[path] if v[2]<=at<v[4]<=at+90*DAY]
                stratum='matched_closure' if closings else 'without_matched_closure'
                if stratum in found:
                    continue
                history=git(repo,'log','--all','--full-history','--no-renames','--format=%H','--',path)
                hashes=[h for h in history.decode().splitlines()
                        if commits.get(h) is not None and at<commits[h]<=at+90*DAY]
                if not hashes:
                    continue
                if closings:
                    matching=[v for v in closings if v[3] in hashes]
                    if not matching:
                        continue
                    rule,line,_,commit,_=sorted(matching,key=lambda v:(v[4],v[0],str(v[1])))[0]
                else:
                    rule,line='', ''
                    commit=min(hashes,key=lambda h:(commits[h],h))
                out.append(dict(project=project,date=r['date'],path=path,stratum=stratum,
                                commit=commit,rule=rule,stored_line=line))
                found.add(stratum)
                if len(found)==2:
                    break
    export('review-patch-sample.csv',out)


if __name__=='__main__':
    main()
