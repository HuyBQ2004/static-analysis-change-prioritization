"""Build 90-day outcomes from first-parent path histories, Git diff and PMD."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from quarterly import *
from hashlib import sha256
from bisect import bisect_right
def java_tokens_and_sloc(source_text: str):
    tokens = []
    sloc_lines = set()
    i = 0
    n = len(source_text)
    line = 1
    while i < n:
        ch = source_text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch.isspace():
            i += 1
            continue
        if ch == "/" and i + 1 < n and source_text[i + 1] == "/":
            i += 2
            while i < n and source_text[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and source_text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (source_text[i] == "*" and source_text[i + 1] == "/"):
                if source_text[i] == "\n":
                    line += 1
                i += 1
            i += 2
            continue
        if ch in ('"', "'"):
            quote = ch
            start = i
            i += 1
            while i < n:
                if source_text[i] == "\\":
                    i += 2
                    continue
                if source_text[i] == "\n":
                    line += 1
                    i += 1
                    break
                if source_text[i] == quote:
                    i += 1
                    break
                i += 1
            tokens.append(source_text[start:i])
            sloc_lines.add(line)
            continue
        if ch.isalnum() or ch in ("_", "$"):
            start = i
            while i < n and (source_text[i].isalnum() or source_text[i] in ("_", "$")):
                i += 1
            tokens.append(source_text[start:i])
            sloc_lines.add(line)
            continue
        tokens.append(ch)
        sloc_lines.add(line)
        i += 1
    return tokens,len(sloc_lines)

def history(repo,head):
    cache=out/(repo.name+'.events.gz')
    if cache.exists():
        data=load(cache)
        assert data['head']==head
        return data['events']
    raw=git(repo,'log','--first-parent','--diff-merges=first-parent','--no-renames','--numstat','-z','--format=%x1e%H%x00%ct',head,'--',':(glob)**/src/main/java/**/*.java')
    timestamps={}
    t=0
    for line in git(repo,'log','--reverse','--first-parent','--format=%H %ct',head).decode().splitlines():
        sha,when=line.split()
        t=max(t,int(when))
        timestamps[sha]=t
    events=defaultdict(list)
    for entry in reversed(raw.split(b'\x1e')[1:]):
        sha,ts,*records=entry.split(b'\0')
        t=timestamps[sha.decode()]
        for record in records:
            if not record.strip():continue
            adds,removes,path=record.lstrip(b'\n').split(b'\t',2)
            events[path.decode()].append((t,sum(int(x) for x in (adds,removes) if x.isdigit())))
    dump(cache,dict(head=head,events=events))
    print(repo.name,'history',len(events),flush=True)
    return events

def ranges(repo,a,b):
    raw=git(repo,'-c','core.quotePath=false','diff','--no-color','--no-renames','--no-ext-diff','--no-textconv','-U0',a,b,'--',':(glob)**/src/main/java/**/*.java')
    result=defaultdict(list)
    for chunk in raw.split(b'diff --git a/')[1:]:
        name=chunk.split(b'\n',1)[0]
        name=name[:(len(name)-3)//2].decode('utf8')
        for x,y in re.findall(rb'^@@ -(\d+)(?:,(\d+))? ',chunk,re.M):
            start,n=int(x),int(y or 1)
            result[name].append((start,start+n-1 if n else start+1))
    return result

def build(spec):
    key=spec['repo'].split('/')[1]
    repo=repos/key
    result=out/(key+'.panel.gz')
    if result.exists():return
    events=history(repo,spec['head'])
    path=out/(key+'.scan.gz')
    if not path.exists():return
    data=load(path)
    assert data['head']==spec['head']
    trees,scores=data['trees'],data['scores']
    need=set()
    for a,b in data['cuts'].values():
        for p,v in trees[a].items():
            if scores[v]:
                need.add(v[:40])
                if p in trees[b]:need.add(trees[b][p][:40])
    meta={}
    stack=sorted(need)
    for i in range(0,len(stack),500):
        for oid,raw in blobs(repo,stack[i:i+500]).items():
            tok,sloc=java_tokens_and_sloc(raw.decode('utf8','replace'))
            meta[oid]=(len(raw),max(1,sloc),sha256(repr(tok).encode()).digest())
    panel=[]
    coverage=[]
    for d,(a,b) in data['cuts'].items():
        t=stamp(d)
        old,new=trees[a],trees[b]
        cand={p:scores[v] for p,v in old.items() if scores[v]}
        bad=sum(scores[v] is None for v in old.values())
        bad_end=sum(p in new and scores[new[p]] is None for p in cand)
        status='pmd_error' if bad or bad_end else 'small' if len(cand)<40 else 'ok'
        info=dict(project=key,date=d,c0=a,c_end=b,files=len(old),candidates=len(cand),bad_start=bad,bad_end=bad_end,status=status)
        coverage.append(info)
        if status!='ok':continue
        hunks=ranges(repo,a,b)
        counts=Counter()
        for p,w in cand.items():
            ev=events.get(p,[])
            stamps=[v[0] for v in ev]
            j,k,l=[bisect_right(stamps,t+x*86400) for x in (-90,0,90)]
            size,sloc,token=meta[old[p][:40]]
            deleted=p not in new
            if deleted or new[p]!=old[p]:
                assert l>k,(key,d,p,'missing history')
            outcome='Y0'
            reduced=[]
            if l>k:
                if deleted:outcome='Y2'
                elif token==meta[new[p][:40]][2]:outcome='Y1'
                else:
                    assert hunks[p],(key,d,p,'missing diff')
                    near={v['rule'] for v in w if any(y>=v['beginline']-2 and x<=v['endline']+2 for x,y in hunks[p])}
                    outcome='Y3_overlap' if near else 'Y2'
                    before=Counter(v['rule'] for v in w)
                    after=Counter(v['rule'] for v in scores[new[p]])
                    reduced=sorted(r for r in near if after[r]<before[r])
            counts[outcome]+=1
            counts['D']+=bool(reduced)
            panel.append(dict(project=key,date=d,path=p,pastChanges=k-j,recency=(t-stamps[k-1])/86400 if k else 3650,
                churn=sum(v[1] for v in ev[j:k]),age=(t-stamps[0])/86400 if k else 3650,
                bytes=size,sloc=sloc,debtCount=len(w),severity=max(6-int(x['priority']) for x in w),
                density=100*len(w)/sloc,futureChanges=l-k,outcome=outcome,deleted=deleted,y3_resolved=bool(reduced),reduced=reduced))
        info.update({label:counts[label] for label in ['Y0','Y1','Y2','Y3_overlap','D']})
    dump(result,dict(panel=panel,coverage=coverage))
    print(key,'panel',len(panel),flush=True)

if __name__=='__main__':
    for spec in specs:
        build(spec)
