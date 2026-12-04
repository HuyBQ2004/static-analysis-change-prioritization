"""Publication figures and project-level summaries from the scored snapshots."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import D, read, csvout, by, np, mean
import csv
from datetime import date
import matplotlib.pyplot as plt
plt.rcParams.update({'font.size':9,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
def table(name):
    with (D/'tables'/name).open() as f:return list(csv.DictReader(f))
def save(fig,name):
    for ext in ['pdf','svg','png']:
        fig.savefig(D/'figures'/f'{name}.{ext}',dpi=500,bbox_inches='tight')
    plt.close(fig)
def chart(size=(6.6,3.0)):
    return plt.subplots(figsize=size,layout='constrained')
names={'history':'Git logistic','recentChanges':'Git count','debtCount':'Count','severity':'Severity','historyCount':'Git + count','historySeverity':'Git + severity','historyAge':'Git + age','sonarOnly':'Sonar only','all':'Combined'}
projects={'archiva':'Archiva','codec':'Codec','httpcore':'HttpCore','zookeeper':'ZooKeeper'}
def pname(p): return projects.get(p.split(':')[-1],p.split(':')[-1])
def field(s):return ' vs '.join(names[k] for k in s.split(' - '))
colors={'historyAge':'#0072B2','sonarOnly':'#D55E00','all':'#009E73','historyCount':'#882255','historySeverity':'#585858'}
budget=table('budgets.csv')
groups=by(budget,['project','fraction','method'])
means={k:100*mean(float(r['recall']) for r in v) for k,v in groups.items()}
csvout('tables/performance.csv',[dict(project=p,fraction=b,method=m,recall_pct=v,n=len(groups[p,b,m])) for (p,b,m),v in sorted(means.items())])
ps=sorted({r['project'] for r in budget})
fig,ax=chart((7.0,3))
matrix=np.array([[means[p,'0.1',m] for m in names] for p in ps])
im=ax.imshow(matrix,aspect='auto',vmin=0,cmap='Blues')
ax.set_xticks(range(len(names)),names.values(),rotation=32,ha='right')
ax.set_yticks(range(len(ps)),[pname(p) for p in ps])
for (i,j),v in np.ndenumerate(matrix):ax.text(j,i,f'{v:.1f}',ha='center',va='center',color='white' if v>matrix.max()*.58 else 'black')
fig.colorbar(im,ax=ax,label='Recall (%)');save(fig,'rankings')
fig,ax=chart()
for m in colors:
    vals=[mean(means[p,b,m]-means[p,b,'history'] for p in ps) for b in ('0.05','0.1','0.2')]
    ax.plot([5,10,20],vals,'o-',label=names[m],color=colors[m])
ax.set(xticks=[5,10,20],xlabel='Flagged files inspected (%)',ylabel='Gain over Git logistic (pp)')
ax.axhline(0,c='.45',lw=.7);ax.legend(frameon=False,ncol=2,fontsize=8);save(fig,'budget-ablation')
pair=[r for r in table('aggregation.csv') if r['block']=='3']
fig,ax=chart()
for i,r in enumerate(pair):
    m=r['contrast'].split(' - ')[0]
    ax.plot([float(r['lo']),float(r['hi'])],[i,i],color=colors[m]);ax.plot(float(r['project_pp']),i,'o',c=colors[m])
ax.set_yticks(range(len(pair)),[field(r['contrast']) for r in pair]);ax.invert_yaxis();ax.axvline(0,c='.4',ls=':',lw=.8);ax.set_xlabel('Paired recall difference (pp), conditional 95% interval');save(fig,'forest')
fig,ax=chart()
for m in ['historyAge','sonarOnly','all']:
    rr=sorted([r for r in table('omissions.csv') if r['contrast']==m+' - history'],key=lambda r:r['omitted'])
    ax.plot([pname(r['omitted']) for r in rr],[float(r['pp']) for r in rr],marker='o',c=colors[m],label=names[m],ls='none')
ax.axhline(0,c='.4',ls=':');ax.legend(frameon=False);ax.set(xlabel='Project omitted from aggregation',ylabel='Gain over Git logistic (pp)');save(fig,'omissions')
fig,axes=plt.subplots(2,2,figsize=(7,4.4),sharey=True,layout='constrained')
data=read('results/holdout/codec.json')['records']+read('results/external-cohort/evaluation.json')['records']
for i,(ax,p) in enumerate(zip(axes.flat,ps)):
    seq=sorted([r for r in data if r['project']==p],key=lambda r:r['date'])
    ax.scatter([date.fromisoformat(r['date']) for r in seq],[100*(r['recall']['sonarOnly']-r['recall']['history']) for r in seq],s=9,c=colors['sonarOnly'])
    ax.axhline(0,c='.5',lw=.7);ax.set_title(f'({chr(97+i)}) {pname(p)}, n = {len(seq)}',loc='left',fontsize=9);ax.tick_params(axis='x',labelsize=7,rotation=20)
fig.supylabel('Sonar only minus Git logistic (pp)',fontsize=9);save(fig,'dates')
fig,ax=chart()
seq=table('transfer-components.csv')
for i,(k,label) in enumerate([('sizeOnly','Size'),('timeOnly','Size + time'),('classOnly','Size + class'),('stratified','Joint strata')]):
    ax.scatter(np.arange(len(seq))+(i-1.5)*.12,[100*float(r[k]) for r in seq],label=label)
ax.set_xticks(range(len(seq)),[pname(r['project']) for r in seq]);ax.legend(frameon=False,ncol=2);ax.axhline(0,c='.4',ls=':');ax.set_ylabel('Cross minus local recall (pp)');save(fig,'transfer')
fig,ax=chart((6.8,2.3))
ax.set(xlim=(-210,105),ylim=(-.2,2.2),yticks=[],xlabel='Days relative to the held-out cutoff')
for y,x1,x2,label,col in [(1.5,-200,-110,'Development outcome window','#0072B2'),(.45,-90,0,'Git history','#009E73'),(.45,0,90,'Test outcome','#D55E00')]:
    ax.plot([x1,x2],[y,y],lw=6,color=col);ax.text((x1+x2)/2,y+.18,label,ha='center',fontsize=8)
ax.axvline(0,c='.3',ls=':');ax.set_xticks([-200,-110,-90,0,90]);ax.text(-55,1.48,'Label must mature before day 0',ha='center',fontsize=8);save(fig,'timeline')
fig,ax=chart((7.1,2.5));ax.set(xlim=(0,1),ylim=(0,1));ax.axis('off')
for y,labels in [(.75,['SonarQube + Git','Open warnings\nat cutoff','Mature labels\nfrom three projects','Rank held-out files']),(.22,['Pinned Git + PMD','Flag files at\nrecent snapshots','Rank by count,\npriority or history','Score paired recall'])]:
    for i,label in enumerate(labels):
        x=.12+i*.247;ax.text(x,y,label,ha='center',va='center',bbox=dict(boxstyle='round,pad=.42',fc='#eef4f6',ec='#547180'),fontsize=8)
        if i<3:ax.annotate('',xy=(x+.155,y),xytext=(x+.087,y),arrowprops=dict(arrowstyle='->',color='.4'))
save(fig,'workflow')
fig,ax=chart()
modern=read('results/modern/evaluation.json')['comparisons']
for p in ['jsoup','jfreechart']:
    seq=[r for r in modern if r['project']==p and r['method']=='warningCount']
    ax.plot([r['fraction']*100 for r in seq],[r['delta']*100 for r in seq],marker='o',label=f"{p} (n={seq[0]['snapshots']})")
ax.legend(frameon=False);ax.axhline(0,c='.4',ls=':');ax.set(xticks=[5,10,20],xlabel='Flagged files inspected (%)',ylabel='PMD count minus Git recall (pp)');save(fig,'pmd-budgets')
fig,axes=plt.subplots(1,2,sharey=True,figsize=(7,2.8),layout='constrained')
paired=read('results/external-cohort/paired-recall.json')['block_results']['3']
for ax,m,letter in zip(axes,['historyAge','sonarOnly'],'ab'):
    res=next(r for r in paired if r['model']==m and r['baseline']=='history')
    for i,r in enumerate(res['projects']):
        ax.plot([100*x for x in r['interval']],[i,i],color=colors[m]);ax.plot(r['delta']*100,i,'o',c=colors[m])
    ax.set_yticks(range(len(ps)),[f"{pname(r['project'])} ({r['snapshots']})" for r in res['projects']]);ax.set_title(f'({letter}) {names[m]} vs Git');ax.axvline(0,c='.45',ls=':');ax.set_xlabel('Recall difference (pp)')
save(fig,'historical-contrasts')

