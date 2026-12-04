"""Archive a reproducible supplementary bibliographic search using Crossref."""
from pathlib import Path
import csv,json,time
from urllib.parse import urlencode
from urllib.request import urlopen, Request
D=Path(__file__).resolve().parents[1]/'research_audit'
queries=['SonarQube warnings code changes fault proneness Apache','technical debt prioritization change proneness class forecasting',
         'static analysis warning prioritization software repository change history','software change prediction change prone source files history hotspots',
         'effort aware defect prediction simple unsupervised baseline','cross project software prediction negative transfer empirical replication',
         'temporal validation data leakage just in time software prediction','mining software repositories reproducibility repository selection perils',
         'code smell evolution software change proneness longitudinal','static analysis warnings incremental predictive value Git review budget']
def main():
    rows=[]
    for query in queries:
        params=urlencode({'query.bibliographic':query,'rows':15,'select':'DOI,title,issued,container-title','sort':'relevance'})
        url='https://api.crossref.org/works?'+params
        for attempt in range(3):
            try:
                req=Request(url,headers={'User-Agent':'EmpiricalRepositoryStudy/1.0'})
                with urlopen(req,timeout=15) as response:items=json.load(response)['message']['items']
                for i,item in enumerate(items):
                    rows.append(dict(query=query,rank=i+1,doi=item['DOI'],title=next(iter(item.get('title',[])),''),year=item['issued']['date-parts'][0][0]))
                break
            except (OSError,IndexError,KeyError) as error:
                if attempt==2:rows.append(dict(query=query,rank='',doi='',title=str(error),year=''))
                time.sleep(1+attempt)
    with (D/'search-hits.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(len(rows),'rows')
if __name__=='__main__':main()

