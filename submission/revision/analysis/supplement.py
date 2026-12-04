"""Export the supporting editable tables, literature comparison and reviewer memo."""
from pathlib import Path
import sys,csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import ROOT,D,read,by,csvout,mean
from docx import Document
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
def records(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def report(path,title,sections):
    doc=Document();doc.add_heading(title,0)
    for heading,body in sections:
        doc.add_heading(heading,1);doc.add_paragraph(body)
    doc.save(D/path)
doc=Document();doc.add_heading('Supplementary tables',0)
def tbl(title,cols,rows,note):
    doc.add_heading(title,2);doc.add_paragraph(note);t=doc.add_table(rows=1,cols=len(cols));t.style='Light Shading Accent 1'
    for c,label in zip(t.rows[0].cells,cols):c.text=label
    for row in rows:
        for c,v in zip(t.add_row().cells,row):c.text=str(v)
def short(s):return s.split(':')[-1]
cov={}
for folder in ('','holdout/','external-cohort/'):
    for r in read('results/'+folder+'coverage.json'):cov[r['project']]=r
tbl('S1. Cohort screening',['Project','Git found / recorded','Warnings usable / queried','Selected'],
    [(short(p),f"{r['commitsFound']} / {r['commits']}",f"{r['matchedIssues']} / {r['issues']}",r['selected']) for p,r in sorted(cov.items())],
    'Screening uses the extraction rule in the historical study. Repeated development projects are counted once.')
methods={'recentChanges':'Raw prior commit count','debtCount':'Raw open warning count','severity':'Raw maximum stored severity','history':'Log history','historyAge':'Log history and scaled log age','historyCount':'Log history and log count','historySeverity':'Log history and scaled severity','sonarOnly':'Log count, scaled severity and scaled log age','all':'All four transformed features'}
tbl('S2. Ranking functions',['Output key','Inputs'],methods.items(),'First three rows are direct rankings. Remaining rows use the same penalized logistic optimizer and intercept.')
budget=records(D/'tables/performance.csv')
delta=[]
for b in ('0.05','0.1','0.2'):
    for m in methods:
        ms=lambda key:mean(float(r['recall_pct']) for r in budget if r['method']==key and r['fraction']==b)
        delta.append(dict(fraction=b,method=m,macro_recall_pct=ms(m),delta_vs_history_pp=ms(m)-ms('history')))
csvout('tables/budget-summary.csv',delta)
tbl('S3. Feature ablation and inspection fraction',['Ranking','5%','10%','20%'],[(m,*[f"{r['delta_vs_history_pp']:+.2f}" for r in delta if r['method']==m]) for m in methods],'Equal-project mean difference from history logistic, percentage points. The same 112 dates contribute at every budget.')
om=records(D/'tables/omissions.csv'); ps=sorted({r['omitted'] for r in om})
tbl('S4. Leave-one-project-out aggregation',['Contrast',*[short(p) for p in ps]],[(k[0],*[f"{float(next(r['pp'] for r in seq if r['omitted']==p)):+.2f}" for p in ps]) for k,seq in by(om,['contrast']).items()],'Each column omits the indicated project after training. Entries are mean recall differences in percentage points.')
agg=records(D/'tables/aggregation.csv')
tbl('S5. Dependence and weighting',['Contrast','Macro','Dates','Block 1','Block 3','Block 6'],[(k[0],f"{float(seq[0]['project_pp']):+.2f}",f"{float(seq[0]['snapshot_pp']):+.2f}",*[f"[{float(r['lo']):.2f}, {float(r['hi']):.2f}]" for r in seq]) for k,seq in by(agg,['contrast']).items()],'Macro weights projects equally. Dates weights snapshots equally. Intervals are conditional 95% intervals for the macro difference (pp).')
tr=records(D/'tables/transfer-components.csv')
tbl('S6. Pilot training composition',['Project','Dates','Size','Time','Class','Joint'],[(short(r['project']),r['comparedSnapshots'],*[f"{100*float(r[k]):+.2f}" for k in ('sizeOnly','timeOnly','classOnly','stratified')]) for r in tr],'Cross minus within recall (pp), matched data size, 730-day strata. Different training draws can contain different files.')
rr=records(D/'tables/closure.csv')
tbl('S7. Alternative unresolved-closure rule',['Contrast','Original','Retained'],[(k[0],*[f"{mean(float(r[s]) for r in seq):+.2f}" for s in ('original_pp','retained_pp')]) for k,seq in by(rr,['contrast']).items()],'Seven fixed repositories, training and testing reconstructed. Both policies are evaluated at the same 112 held-out dates. Values are macro differences in percentage points.')
new = records(D/'tables/review-rich-paired.csv')
tbl('S8. Rich history controls', ['Contrast','Budget','Project mean','Date mean','95% interval'],
    [(r['model']+' vs '+r['baseline'],f"{100*float(r['fraction']):.0f}%",
      f"{float(r['project_pp']):+.2f}",f"{float(r['snapshot_pp']):+.2f}",
      f"[{float(r['lower_pp']):+.2f}, {float(r['upper_pp']):+.2f}]")
     for r in new if r['penalty']=='0.01'],
    'Recall differences in percentage points on the cutoff-tree-filtered original cohort.')
extra = read('submission/revision/supplementary/historical-extension/evaluation.json')['summary']
tbl('S9. Additional historical holdouts', ['Project','Dates','Git','Count','Sonar-only','Combined'],
    [(short(r['project']),r['snapshots'],*[f"{100*r['meanRecall'][m]:.2f}" for m in
       ('history','debtCount','sonarOnly','all')]) for r in extra],
    'Recall at the 10% budget with the original model specification.')
pmd = records(D/'tables/review-pmd-quarterly-summary.csv')
tbl('S10. Quarterly PMD model comparison', ['Project','Dates','Method','Recall at 10%'],
    [(r['project'],r['snapshots'],r['method'],f"{100*float(r['recall']):.2f}%")
     for r in pmd if r['fraction']=='0.1'],
    'Held-out projects and disjoint training windows. The CSV includes all three budgets.')
doc.save(D/'supplementary/Tables.docx')
book=Workbook();book.remove(book.active)
for p in sorted((D/'tables').glob('*.csv')):
    rr=records(p);sheet=book.create_sheet(p.stem[:31]);sheet.append(list(rr[0]))
    for r in rr:
        values=[]
        for v in r.values():
            try:values.append(float(v))
            except ValueError:values.append(v)
        sheet.append(values)
    sheet.freeze_panes='B2';sheet.auto_filter.ref=sheet.dimensions
    for i,col in enumerate(sheet[1],1):sheet.column_dimensions[get_column_letter(i)].width=min(38,max(15,len(col.value)+3))
book.save(D/'tables/Results.xlsx')
cols=['Study','Prediction unit','Outcome','Data source','Comparator','Validation design','Budget','Limitation for this question','Relationship']
studies=[
('lenarduzzi2020','Class','Changes and faults','SonarQube and repository histories','Affected vs unaffected classes','Observational comparison','No fixed file capacity in comparison','Between-group association','Conditions on flagged population'),
('classchange','Class','Change proneness','Object-oriented metrics and code smells','Metrics alone vs combined','Nested cross-validation, AUC','No fixed file capacity in metric','AUC covers every threshold','Direct precedent for incremental smell prediction'),
('topics','Warning','True-positive warning','Topics of bug-related change sets','Warning prioritization techniques','Empirical warning ranking','Warning-level selection','Different unit and positive event','Precedent for combining repository history and warnings'),
('palomba','Class / release','Change and fault proneness','395 releases, 30 projects','Smelly and non-smelly classes','Longitudinal group comparison','No fixed file capacity in comparison','Smell types and units differ','Distinguishes association from ranking'),
('tsoukalas2024','Class','Debt forecast and priority','Java histories and Kafka Jira','Forecasting alternatives and issue ordering','Walk-forward and Kafka case','Forecast error and rank correlation','No common positive-file recall endpoint','Closest prioritization precedent'),
('lomio2022','Commit','Fault-inducing commit','SonarQube and development metrics','Different feature families','Cross-project prediction','Different endpoint','SZZ label and commit unit','Closest cross-project feature comparison'),
('yang2016','Change','Defect discovery','Project change histories','Simple vs learned rankings','Retrospective comparison','Inspection effort','Cost unit differs','Motivates inexpensive baseline'),
('kamei','Change','Defect-inducing change','Six open and five commercial projects','Process measures','Change-level prediction','Effort-aware inspection','Different event and cost unit','Motivates budget-constrained evaluation'),
('latency','Change','Defect label availability','Historical JIT defect datasets','Waiting and retrospective labels','Time-aware evaluation','Outside scope','Defects can be reported late','Distinguishes feature and label clocks'),
('cost','Prediction decision','Potential cost savings','Defect prediction datasets','Performance vs cost metrics','Empirical comparison','Economic cost model','Review time unavailable here','Limits utility interpretation'),
('mining','Repository','Validity of repository measures','GitHub','Platform data vs developer activity','Empirical mining study','Outside scope','Platform-specific mechanisms','Motivates auditing joins and sampling'),
('dataset','Repository records','Linked research data','Apache, SonarQube, Git, issues','Data construction','Dataset descriptor','Outside scope','Release and cohort dependent','Upstream data provenance')]
meta=read(D/'research_audit/crossref.json')
csvout('research_audit/literature.csv',[dict(zip(cols,row),DOI=meta[row[0]]['DOI']) for row in studies])
report('research_audit/Assessment.docx','Kiểm toán phương pháp và đóng góp',[
('Nguồn dữ liệu','Tệp đính kèm mới chứa hướng dẫn. Trong workspace, PDF tám trang mang tên submission/Manuscript.pdf. Tất cả JSON dưới results/ đã được đối chiếu trực tiếp với từng mục tương ứng trong Research_Workspace.zip. inventory.csv ghi SHA-256 và cấu trúc của từng tệp.'),
('Đơn vị và truy vết','Hai panel holdout đều chứa đúng 2.828 dòng phát triển, trùng từng trường và thứ tự. Chỉ ghép phần kiểm thử sau khi loại ba mã dự án phát triển. claims.csv truy vết các kết luận chính. embargo.csv ghi ngày huấn luyện cuối của từng lần đánh giá. Không dùng các liên kết SZZ làm nhãn cho nghiên cứu này.'),
('Nghiên cứu gần nhất','Lenarduzzi và cộng sự khảo sát liên hệ giữa cảnh báo, lỗi và thay đổi. Tsoukalas và cộng sự đã dự báo nợ cấp lớp và đối chiếu thứ hạng với Jira. Đóng góp có thể bảo vệ là ước lượng mức tăng recall khi cùng một nhóm tệp đã có cảnh báo được xếp hạng ở cùng ngân sách. Đây là đối chiếu có mục tiêu, chưa phải tổng quan hệ thống.'),
('Phép thử đã chạy','Chạy lại sáu mô hình và ba baseline ở ba ngân sách. Tất cả điểm ở 10% khớp kết quả gốc trong sai số 1e-12. Dựng lại panel theo quy tắc giữ mở cảnh báo thiếu commit đóng. Chia thời gian, tập dự án, lịch snapshot và nhãn mục tiêu tuân theo thiết kế gốc.'),
('Giới hạn','[METHODOLOGICAL CONCERN] Giữ mở có thể kéo dài tuổi cảnh báo sau khi cảnh báo thật đã hết. Hai quy tắc không tạo ra biên toán học cho recall. [ADDITIONAL ANALYSIS REQUIRED] Kiểm tra lịch sử severity và đo công sức thực nếu muốn diễn giải lợi ích thực hành.'),
('Bố cục bài','Giới thiệu quyết định chọn tệp, đối chiếu nghiên cứu trước, đặt bốn RQ, mô tả nguồn dữ liệu và phân chia thời gian, báo cáo giá trị tăng thêm và độ nhạy, thảo luận mức suy rộng. Phụ lục đi từ trung bình gộp đến từng ngày và từng dự án.'),
('Thư mục tra cứu','literature.csv ghi đơn vị, nhãn, baseline, thiết kế và phạm vi đối chiếu. crossref.json lưu metadata đăng ký DOI. Truy vấn tập trung vào thay đổi tương lai, ưu tiên nợ, hiệu quả cảnh báo, dự báo liên dự án, độ trễ nhãn, chi phí và khai phá kho mã. Nguồn chính là bài gốc và nhà xuất bản.'),
('Tình trạng nộp bài','Định hướng Journal of Systems and Software. Chưa xác nhận được yêu cầu riêng về kích thước hình qua trang hướng dẫn chính thức. Đã xuất vector PDF, SVG và PNG 500 dpi. [INFORMATION REQUIRED] Tác giả, đóng góp, tài trợ, lợi ích liên quan, quyết định lưu trữ công khai và duyệt bản cuối.')])
report('reviewer_report/Decision.docx','Revision response and remaining author actions',[
('Contribution and heterogeneity','The title, abstract, introduction and discussion now frame the paper as an empirical study. Both weighting schemes and per-project contrasts are reported. Six additional historical projects add 228 scored dates. File size and feature correlations characterize the differences observed in ZooKeeper.'),
('History and cutoff-time controls','The cutoff-tree analysis checks exact-path availability. Logistic comparisons control for Git frequency, recency, churn, observed file age and file size. The supplement includes convergence, coefficient, penalty, density, interaction and severity-exclusion analyses. Stored historical severity has limited provenance.'),
('Outcomes and PMD','Eight historical patches were inspected. The JFreeChart header change is evaluated separately. Four quarterly PMD project histories provide 61 scans and 38 scored model dates. The fit uses time-eligible data from other projects and compares Git against Git plus PMD warning information.'),
('Statistical interpretation','Project and snapshot means are shown together. Circular block intervals remain conditional on the observed projects. The analysis reports uncertainty without a practical equivalence claim.'),
('Reproduction and submission','The local overlay includes the manuscript, tables, outputs, verification hashes and rebuild scripts. Authors still need to confirm declarations and approve public archive deposition.')])
