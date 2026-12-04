import { readFileSync, writeFileSync } from 'node:fs';

const read = name => JSON.parse(readFileSync('results/' + name + '.json', 'utf8'));
const rows = read('panel');
const groups = Map.groupBy(rows, row => JSON.stringify([row.project, row.date]));
const baseline = read('baseline');
const bySnapshot = Map.groupBy(baseline, row => JSON.stringify([row.project, row.date, row.fraction]));
const mean = values => values.reduce((sum, value) => sum + value, 0) / values.length;
const pairs = [];
for (const evaluations of bySnapshot.values()) {
  const { project, date, fraction, positives, candidates } = evaluations[0];
  if (!positives) continue;
  const byValidation = Map.groupBy(evaluations, row => row.validation);
  const within = byValidation.get('temporal');
  const cross = byValidation.get('cross-project-temporal');
  if (!within || !cross) continue;
  const lookup = records => Object.fromEntries(records.map(row => [row.method, row.recall]));
  const a = lookup(within);
  const b = lookup(cross);
  const files = groups.get(JSON.stringify([project, date]));
  pairs.push({
    project, date, fraction, candidates, positives,
    noRecentActivity: files.filter(row => row.pastChanges === 0).length / candidates,
    withinTrainRows: within[0].trainRows, crossTrainRows: cross[0].trainRows,
    withinCombined: a.combined, crossCombined: b.combined,
    transferDelta: b.combined - a.combined,
    withinGainOverHistoryModel: a.combined - a.historyModel,
    crossGainOverHistoryModel: b.combined - b.historyModel,
    withinGainOverDebtCount: a.combined - a.debtCount,
    crossGainOverDebtCount: b.combined - b.debtCount,
  });
}
if (!pairs.length) throw new Error('No shared evaluation snapshots with positive outcomes');
const summary = [];
for (const [key, records] of Map.groupBy(pairs, row => JSON.stringify([row.project, row.fraction]))) {
  const [project, fraction] = JSON.parse(key);
  const avg = field => mean(records.map(row => row[field]));
  summary.push({
    project, fraction, snapshots: records.length, first: records[0].date, last: records.at(-1).date,
    meanPrevalence: mean(records.map(row => row.positives / row.candidates)),
    meanNoRecentActivity: avg('noRecentActivity'),
    meanWithinTrainRows: avg('withinTrainRows'), meanCrossTrainRows: avg('crossTrainRows'),
    withinCombined: avg('withinCombined'), crossCombined: avg('crossCombined'),
    transferDelta: avg('transferDelta'),
    withinGainOverHistoryModel: avg('withinGainOverHistoryModel'),
    crossGainOverHistoryModel: avg('crossGainOverHistoryModel'),
    withinGainOverDebtCount: avg('withinGainOverDebtCount'),
    crossGainOverDebtCount: avg('crossGainOverDebtCount'),
  });
}
writeFileSync('results/transfer.json', JSON.stringify({ summary, pairs }, null, 2));
console.log(JSON.stringify(summary.filter(row => row.fraction === 0.1), null, 2));
