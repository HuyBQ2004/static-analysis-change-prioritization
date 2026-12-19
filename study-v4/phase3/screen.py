from pathlib import Path
from datetime import datetime, timezone
import csv, json, os, subprocess as sp, tempfile, sys, time, re, gzip
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
root=Path(__file__).resolve().parents[1]
dest=root/'results/phase3'
repos=root/'data/phase3'
jre=root/'data/modern/jdk-21.0.13.1+2-jre'
pmd=root/'data/modern/pmd-bin-7.21.0/bin/pmd.bat'
env=dict(os.environ,JAVA_HOME=str(jre),PATH=str(jre/'bin')+';'+os.environ['PATH'])
slugs=[slug for name in ('projects','reserve') for slug in (root/f'phase3/{name}.txt').read_text().splitlines()]
dest.mkdir(parents=True,exist_ok=True)
lock=root/'phase3/heads.json'
pins=json.loads(lock.read_bytes()) if lock.exists() else {}
def stamp(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())

def git(repo,*args):
    return sp.check_output(['git','--git-dir',str(repo),*args],stderr=sp.PIPE)

def scan(repo,sha,key):
    tree=git(repo,'ls-tree','-rz',sha).split(b'\0')
    files={}
    for line in tree:
        if not line:
            continue
        meta,name=line.split(b'\t',1)
        if meta.startswith(b'100') and re.search(rb'(^|/)src/main/java/.+\.java$',name):
            files[name.decode()]=meta.split()[-1]
    if not files:
        return 0,0,0
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'src'
        folder.mkdir()
        batch=sp.run(['git','--git-dir',str(repo),'cat-file','--batch'],input=b'\n'.join(files.values())+b'\n',stdout=sp.PIPE,check=True)
        pos=0
        names=list(files)
        for idx,name in enumerate(names):
            end=batch.stdout.index(b'\n',pos)
            oid,kind,size=batch.stdout[pos:end].split()
            assert oid==files[name] and kind==b'blob'
            pos=end+1
            # Preserve Java filenames, avoiding extracted repository paths on Windows.
            base=name.split('/')[-1]
            if any(c in base for c in ':\\'):
                raise ValueError(name)
            path=folder/str(idx)/base
            path.parent.mkdir()
            path.write_bytes(batch.stdout[pos:pos+int(size)])
            pos+=int(size)+1
        report=Path(tmp)/'report.json'
        proc=sp.run([str(pmd),'check','-d',str(folder),'-R','rulesets/java/quickstart.xml','-f','json','-r',str(report),'--no-cache','-t','3'],env=env,capture_output=True)
        if not report.exists():
            raise RuntimeError(proc.stderr[-400:])
        data=json.loads(report.read_bytes())
        assert data['pmdVersion']=='7.21.0'
        problems=[x for field in ('configurationErrors','processingErrors','errors','configErrors') for x in data.get(field,[])]
        if problems or proc.returncode not in (0,4):
            raise RuntimeError(str(len(problems))+' PMD errors '+str(problems[:1])[:250])
        details={names[int(Path(f['filename']).parent.name)]:f['violations'] for f in data['files'] if f['violations']}
        with gzip.open(dest/(key+'.json.gz'),'wt',encoding='utf8') as stream:
            json.dump(dict(commit=sha,paths=names,warnings=details),stream)
        return len(files),len(details),sum(map(len,details.values()))

def screen(slug):
    key=slug.split('/')[1]
    repo=repos/key
    row=dict(repo=slug,head='',baseline='',active='',quarters='',files='',candidates='',warnings='',status='',error='')
    try:
        head=pins.get(slug) or git(repo,'rev-parse','HEAD').decode().strip()
        row['head']=head
        hist=[(int(t),sha) for t,sha in (x.split() for x in git(repo,'log','--first-parent','--format=%ct %H',head).decode().splitlines())]
        idx=max((i for i,(t,_) in enumerate(hist) if t>stamp('2023-01-01')),default=-1)+1
        sha=hist[idx][1]
        row['baseline']=sha
        log=git(repo,'log','--first-parent','--diff-merges=first-parent','--no-renames','--name-only','--format=%x1e%ct','--since-as-filter=2019-12-30',sha,'--',':(glob)**/src/main/java/**/*.java')
        q=Counter()
        for item in log.split(b'\x1e')[1:]:
            ts,_,paths=item.partition(b'\n')
            d=datetime.fromtimestamp(int(ts),timezone.utc)
            if paths.strip() and 2020<=d.year<=2022:
                q[(d.year-2020)*4+(d.month-1)//3]+=1
        row.update(active=len(q),quarters=' '.join(str(q[i]) for i in range(12)))
        if hist[0][0]<stamp('2025-12-30') or hist[-1][0]>stamp('2020-01-01'):
            row['status']='coverage'
        elif len(q)<8:
            row['status']='inactive'
        else:
            n,c,w=scan(repo,sha,key)
            row.update(files=n,candidates=c,warnings=w,status='eligible' if c>=40 else 'small')
    except Exception as ex:
        row.update(status='error',error=str(ex)[:350])
    print(key,row['active'],row['candidates'],row['status'],row['error'],flush=True)
    (dest/(key+'.json')).write_text(json.dumps(row,indent=2),encoding='utf8')
    return row

def aggregate():
    rows=[]
    for slug in slugs:
        f=dest/(slug.split('/')[1]+'.json')
        if f.exists():
            rows.append(json.loads(f.read_bytes()))
    if rows:
        with (dest/'screen.csv').open('w',newline='',encoding='utf8') as out:
            w=csv.DictWriter(out,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        (dest/'manifest.json').write_text(json.dumps([r for r in rows if r['status']=='eligible'],indent=2))
if __name__=='__main__':
    with ThreadPoolExecutor(1) as pool:
        while True:
            ready=[]
            for slug in slugs:
                key=slug.split('/')[1]
                if not (dest/(key+'.json')).exists() and (repos/key/'HEAD').exists():
                    if sp.run(['git','--git-dir',str(repos/key),'rev-parse','--verify','HEAD'],capture_output=True).returncode==0:
                        ready.append(slug)
            list(pool.map(screen,ready))
            aggregate()
            if '--watch' not in sys.argv or all((dest/(s.split('/')[1]+'.json')).exists() for s in slugs):
                break
            time.sleep(8)
