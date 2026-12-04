import { readFileSync, writeFileSync } from 'node:fs';

const rows = JSON.parse(readFileSync(process.argv[2] ?? 'results/panel.json', 'utf8'));
const groups = Map.groupBy(rows, row => JSON.stringify([row.project, row.date]));
const severity = row => row.severity;
const history = row => Math.log1p(row.pastChanges);
const combined = row => [history(row), Math.log1p(row.debtCount), severity(row) / 5,
  Math.log1p(row.oldestDebtDays ?? 0) / 5];

function fit(rows, features) {
  const examples = rows.map(row => ({
    x: [1, ...features(row)], label: Number(row.futureChanges > 0),
  }));
  const weights = Array(examples[0].x.length).fill(0);
  const logit = x => x.reduce((total, value, i) => total + value * weights[i], 0);
  for (let step = 0; step < 250; step++) {
    const gradient = Array(weights.length).fill(0);
    for (const { x, label } of examples) {
      const error = 1 / (1 + Math.exp(-logit(x))) - label;
      x.forEach((value, i) => { gradient[i] += error * value; });
    }
    weights.forEach((value, i) => {
      weights[i] -= 0.08 * (gradient[i] / examples.length + (i ? 0.01 * value : 0));
    });
  }
  return row => logit([1, ...features(row)]);
}

const report = [];
for (const group of groups.values()) {
  const { project, date } = group[0];
  const positives = group.filter(row => row.futureChanges > 0).length;
  const touches = group.reduce((sum, row) => sum + row.futureChanges, 0);
  const trainingEnd = new Date(Date.parse(date) - 90 * 86400000).toISOString().slice(0, 10);
  for (const validation of ['temporal', 'cross-project-temporal']) {
    const train = rows.filter(row => row.date < trainingEnd &&
      (validation === 'temporal' ? row.project === project : row.project !== project));
    if (!train.some(row => row.futureChanges > 0) || !train.some(row => row.futureChanges === 0)) continue;
    const methods = {
      severity,
      debtCount: row => row.debtCount,
      history,
      historyModel: fit(train, row => [history(row)]),
      combined: fit(train, combined),
    };
    for (const [method, score] of Object.entries(methods)) {
      const sorted = group.map(row => ({ row, score: score(row) }))
        .sort((a, b) => b.score - a.score || a.row.path.localeCompare(b.row.path, 'en'));
      for (const fraction of [0.05, 0.1, 0.2]) {
        const budget = Math.floor(group.length * fraction);
        const cutoffScore = sorted[budget - 1]?.score;
        const above = sorted.filter(entry => entry.score > cutoffScore);
        const tied = sorted.filter(entry => entry.score === cutoffScore);
        const tieWeight = tied.length ? (budget - above.length) / tied.length : 0;
        const total = (entries, value) => entries.reduce((sum, { row }) => sum + value(row), 0);
        const expected = value => total(above, value) + tieWeight * total(tied, value);
        const captured = expected(row => Number(row.futureChanges > 0));
        const capturedTouches = expected(row => row.futureChanges);
        report.push({
          project, date, validation, method, candidates: group.length, positives, fraction,
          budget, captured, touches, capturedTouches, trainRows: train.length,
          recall: positives ? captured / positives : null,
          precision: budget ? captured / budget : null,
          touchShare: touches ? capturedTouches / touches : null,
          expectedRandomRecall: positives ? budget / group.length : null,
        });
      }
    }
  }
}
if (!report.length) throw new Error('No eligible held-out evaluation groups');
writeFileSync('results/baseline.json', JSON.stringify(report, null, 2));
const atTenPercent = report.filter(row => row.fraction === 0.1 && row.recall !== null);
const summary = [...Map.groupBy(atTenPercent, row =>
  JSON.stringify([row.validation, row.project, row.method]))].map(([key, records]) => {
  const [validation, project, method] = JSON.parse(key);
  const mean = field => records.reduce((sum, row) => sum + row[field], 0) / records.length;
  return { validation, project, method, snapshots: records.length,
    meanRecall: mean('recall'), meanPrecision: mean('precision'), meanTouchShare: mean('touchShare') };
});
writeFileSync('results/summary.json', JSON.stringify(summary, null, 2));
console.log(JSON.stringify({ evaluations: report.length, summary }, null, 2));
