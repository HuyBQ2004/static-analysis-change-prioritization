"""Conservative same-file PMD tracking. No claim of genuine remediation."""
from pathlib import Path
from collections import Counter, defaultdict
import csv, difflib, re, subprocess as sp
root=Path(__file__).resolve().parents[1]
audit=root/'results/y-audit'
dest=root/'results/phase3'
def read(name):
    with (audit/name).open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))

def pair(old,new,before,after):
    # Match unique rule + message + mapped span on unchanged blocks.
    blocks=difflib.SequenceMatcher(None,old,new,autojunk=False).get_matching_blocks()
    lines={a+i+1:b+i+1 for a,b,n in blocks for i in range(n)}
    markers={i+1 for i,s in enumerate(new) if re.search(r'\bNOPMD\b|@SuppressWarnings\b',s) and i+1 not in lines.values()}
    def signature(w):
        return w['rule'],w['message'],int(w['begin']),int(w['end'])
    future=Counter(map(signature,after))
    earlier=Counter(map(signature,before))
    for w in before:
        rule,msg,b,e=signature(w)
        same=(b in lines and e in lines and lines[e]-lines[b]==e-b and
              all(lines.get(i)==lines[b]+i-b for i in range(b,e+1)))
        mapped=(rule,msg,lines.get(b),lines.get(e))
        if same and future[mapped]==1 and earlier[signature(w)]==1:
            status='mapped_unchanged'
        elif markers:
            status='review_suppression_in_file'
        elif not any(v['rule']==rule for v in after):
            status='rule_absent_in_file'
        else:
            status='review_ambiguous'
        yield dict(rule=rule,begin=b,end=e,near_diff=w['near_diff'],status=status,
                   mapped_begin=lines[b] if status=='mapped_unchanged' else '',
                   markers=' '.join(map(str,sorted(markers))))

def main():
    warnings=defaultdict(list)
    for w in read('warnings.csv'):
        warnings[w['id'],w['side']].append(w)
    keys={r['id']:r for r in read('key.csv')}
    rows=[]
    for r in read('review.csv'):
        k=r['id']
        a,b=re.findall(r'\b[0-9a-f]{40}\b',r['command'])
        def load(sha):
            return sp.check_output(['git','--git-dir',str(root/'data/repos'/r['project']),'show',
                                    sha+':'+r['path']]).decode('utf8','replace').splitlines()
        for match in pair(load(a),load(b),warnings[k,'before'],warnings[k,'after']):
            rows.append(dict(id=k,D=keys[k]['D'],**match))
    assert len(rows)==sum(1 for w in read('warnings.csv') if w['side']=='before')
    with (dest/'instance-audit.csv').open('w',newline='',encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows),Counter(r['status'] for r in rows))
    print(Counter(r['status'] for r in rows if r['near_diff']=='True' and r['D']=='True'))
    print([r for r in rows if r['id'] in ['S12','S14','S18'] and r['near_diff']=='True'][:6])
if __name__=='__main__':
    main()
