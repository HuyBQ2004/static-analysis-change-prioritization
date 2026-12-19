"""Frozen first-parent snapshots and PMD cache keyed by Java filename and Git blob."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from screen import *
from collections import defaultdict
from datetime import date,timedelta
out=root/'results/quarterly'
out.mkdir(exist_ok=True)
specs=json.loads((dest/'manifest.json').read_bytes())
dates=[date(y,m,1) for y in range(2023,2026) for m in (1,4,7,10)]
def dump(path,obj):
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt',encoding='utf8',compresslevel=3) as f:
        json.dump(obj,f,separators=(',',':'))
    tmp.replace(path)
def load(path):
    with gzip.open(path) as f:
        return json.load(f)
def blobs(repo,oids):
    if not oids:return {}
    result=sp.run(['git','--git-dir',str(repo),'cat-file','--batch'],input=('\n'.join(oids)+'\n').encode(),stdout=sp.PIPE,check=True).stdout
    pos=0
    files={}
    for oid in oids:
        end=result.index(b'\n',pos)
        sha,kind,n=result[pos:end].split()
        assert sha.decode()==oid and kind==b'blob'
        pos=end+1
        files[oid]=result[pos:pos+int(n)]
        pos+=int(n)+1
    return files
def inspect_batch(repo,keys):
    files=blobs(repo,list(dict.fromkeys(k[:40] for k in keys)))
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)/'src'
        for i,k in enumerate(keys):
            name=k[41:]
            assert not any(c in name for c in '/\\:')
            p=src/str(i)/name
            p.parent.mkdir(parents=True)
            p.write_bytes(files[k[:40]])
        report=Path(tmp)/'out.json'
        proc=sp.run([str(pmd),'check','-d',str(src),'-R','rulesets/java/quickstart.xml','-f','json','-r',str(report),'--no-cache','-t','3'],env=env,capture_output=True)
        if not report.exists() or proc.returncode not in (0,4,5):
            raise RuntimeError(str(proc.stderr[-500:]))
        data=json.loads(report.read_bytes())
        assert data['pmdVersion']=='7.21.0' and not data.get('configurationErrors') and not data.get('configErrors')
        scores=dict.fromkeys(keys,[])
        for item in data['files']:
            scores[keys[int(Path(item['filename']).parent.name)]]=item['violations']
        errors={}
        for e in data.get('processingErrors',[])+data.get('errors',[]):
            k=keys[int(Path(e['filename']).parent.name)]
            scores[k]=None
            errors[k]=e['message'][:300]
        assert proc.returncode!=5 or errors
        return scores,errors
def prepare(spec):
    key=spec['repo'].split('/')[1]
    path=out/(key+'.scan.gz')
    if path.exists():return
    repo=repos/key
    hist=[(int(t),sha) for t,sha in (x.split() for x in git(repo,'log','--first-parent','--format=%ct %H',spec['head']).decode().splitlines())]
    def at(d):
        ts=stamp(d.isoformat())
        return hist[max((i for i,(t,_) in enumerate(hist) if t>ts),default=-1)+1][1]
    assert at(dates[0])==spec['baseline'] and hist[0][0]>=stamp('2025-12-30')
    cuts={d.isoformat():[at(d),at(d+timedelta(days=90))] for d in dates}
    trees={}
    for sha in dict.fromkeys(x for pair in cuts.values() for x in pair):
        tree={}
        for line in git(repo,'ls-tree','-rz',sha).split(b'\0'):
            if not line:continue
            meta,name=line.split(b'\t',1)
            if meta.startswith(b'100') and re.search(rb'(^|/)src/main/java/.+\.java$',name):
                tree[name.decode()]=meta.split()[-1].decode()+' '+name.decode().split('/')[-1]
        trees[sha]=tree
    base=load(dest/(key+'.json.gz'))
    assert base['commit']==spec['baseline'] and set(trees[base['commit']])==set(base['paths'])
    scores={v:base['warnings'].get(p,[]) for p,v in trees[base['commit']].items()}
    new=sorted({v for tree in trees.values() for v in tree.values()}-scores.keys())
    print(key,len(new),'new blobs',flush=True)
    errors={}
    for i in range(0,len(new),1400):
        batch=new[i:i+1400]
        cache=out/(key+f'.part{i}.gz')
        if cache.exists():
            result,bad=load(cache)
            assert set(result)==set(batch)
        else:
            result,bad=inspect_batch(repo,batch)
            dump(cache,[result,bad])
        errors.update(bad)
        scores.update(result)
    dump(path,dict(head=spec['head'],cuts=cuts,trees=trees,scores=scores,errors=errors))
    print(key,'done',len(errors),'errors',flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(prepare,specs))
