import { DatabaseSync } from 'node:sqlite';
import { existsSync, mkdirSync, statSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';

const input = process.argv[2] ?? 'data/td_V2.db';
const retainUnresolved = process.env.TD_UNRESOLVED_CLOSE === 'retain';
const output = process.argv[3] ?? 'results';
const limit = Number(process.argv[4] ?? '3');
if (!Number.isInteger(limit) || limit < 1) throw new Error('Project limit must be a positive integer');
const projectFilter = new Set(process.argv.slice(5));
if (statSync(input).size !== 1542533120) throw new Error('Expected complete release 2.0.1');
const db = new DatabaseSync(input, { readOnly: true });
const day = 86400;
const window = 90 * day;
const date = seconds => new Date(seconds * 1000).toISOString().slice(0, 10);
const severity = new Map(['INFO', 'MINOR', 'MAJOR', 'CRITICAL', 'BLOCKER']
  .map((value, index) => [value, index + 1]));
const rows = [];
const coverage = [];
const szzAudit = [];
const followUpDays = [30, 90, 180, 365];
try {
  const candidates = db.prepare(`
    SELECT i.PROJECT_ID AS project, p.GIT_LINK AS remote, COUNT(*) AS count
    FROM SONAR_ISSUES i JOIN PROJECTS p USING (PROJECT_ID)
    WHERE i.TYPE = 'CODE_SMELL'
    GROUP BY i.PROJECT_ID HAVING COUNT(*) >= 100
    ORDER BY count, project
  `).all();
  const commitsQuery = db.prepare(`
    SELECT DISTINCT COMMIT_HASH AS hash, unixepoch(COMMITTER_DATE) AS at
    FROM GIT_COMMITS
    WHERE PROJECT_ID = ? AND IN_MAIN_BRANCH = 'True'
      AND unixepoch(COMMITTER_DATE) IS NOT NULL
  `);
  const issuesQuery = db.prepare(`
    SELECT DISTINCT i.COMPONENT AS component, i.SEVERITY AS severity,
           unixepoch(opened.COMMITTER_DATE) AS opened,
           unixepoch(closed.COMMITTER_DATE) AS closed,
           NULLIF(i.CLOSE_ANALYSIS_KEY, '') AS closeKey, NULLIF(i.CLOSE_DATE, '') AS closeDate,
           i.ISSUE_KEY AS issueKey, i.RULE AS rule, i.START_LINE AS line
    FROM SONAR_ISSUES i
    LEFT JOIN SONAR_ANALYSIS a ON a.PROJECT_ID = i.PROJECT_ID AND a.ANALYSIS_KEY = NULLIF(i.CREATION_ANALYSIS_KEY, '')
    LEFT JOIN SONAR_ANALYSIS b ON b.PROJECT_ID = i.PROJECT_ID AND b.ANALYSIS_KEY = NULLIF(i.CLOSE_ANALYSIS_KEY, '')
    LEFT JOIN GIT_COMMITS opened ON opened.COMMIT_HASH = a.REVISION
      AND opened.PROJECT_ID = i.PROJECT_ID
    LEFT JOIN GIT_COMMITS closed ON closed.COMMIT_HASH = b.REVISION
      AND closed.PROJECT_ID = i.PROJECT_ID
    WHERE i.PROJECT_ID = ? AND i.TYPE = 'CODE_SMELL' AND i.COMPONENT LIKE '%.java'
  `);
  const lastAnalysisQuery = db.prepare(`
    SELECT MAX(unixepoch(c.COMMITTER_DATE)) AS last
    FROM SONAR_ANALYSIS a JOIN GIT_COMMITS c
      ON c.PROJECT_ID = a.PROJECT_ID AND c.COMMIT_HASH = a.REVISION
    WHERE a.PROJECT_ID = ? AND a.ANALYSIS_KEY <> ''
  `);
  const szzQuery = db.prepare(`
    SELECT COUNT(*) AS links, COUNT(DISTINCT s.FAULT_INDUCING_COMMIT_HASH) AS inducing,
           COUNT(DISTINCT f.COMMIT_HASH) AS joinedFixes,
           COUNT(DISTINCT i.COMMIT_HASH) AS joinedInducing,
           SUM(CASE WHEN unixepoch(f.COMMITTER_DATE) > unixepoch(i.COMMITTER_DATE) THEN 1 ELSE 0 END) AS strictlyOrderedLinks
    FROM SZZ_FAULT_INDUCING_COMMITS s
    LEFT JOIN GIT_COMMITS f ON f.PROJECT_ID = s.PROJECT_ID
      AND f.COMMIT_HASH = s.FAULT_FIXING_COMMIT_HASH
    LEFT JOIN GIT_COMMITS i ON i.PROJECT_ID = s.PROJECT_ID
      AND i.COMMIT_HASH = s.FAULT_INDUCING_COMMIT_HASH
    WHERE s.PROJECT_ID = ?
  `);
  const szzPairsQuery = db.prepare(`
    SELECT DISTINCT FAULT_INDUCING_COMMIT_HASH AS inducing, FAULT_FIXING_COMMIT_HASH AS fix
    FROM SZZ_FAULT_INDUCING_COMMITS WHERE PROJECT_ID = ?
  `);
  const jiraFixesQuery = db.prepare(`
    SELECT DISTINCT KEY AS issue, NULLIF(TRIM(HASH), '') AS hash
    FROM JIRA_ISSUES WHERE PROJECT_ID = ? AND LOWER(TYPE) = 'bug' AND LOWER(RESOLUTION) = 'fixed'
  `);
  for (const { project, remote } of candidates) {
    if (projectFilter.size && !projectFilter.has(project)) continue;
    const repository = 'data/repos/' + remote.split('/').at(-1).replace(/\.git$/, '');
    if (!existsSync(repository + '/HEAD')) continue;
    const commits = commitsQuery.all(project);
    const dateByHash = new Map(commits.map(({ hash, at }) => [hash, at]));
    const found = new Set();
    const changes = [];
    const seen = new Set();
    const log = execFileSync('git', ['--git-dir=' + repository, 'log', '--all',
      '--format=%x00%H', '--name-only', '-z', '--no-renames'], {
      encoding: 'utf8', maxBuffer: 64 * 1024 * 1024,
    });
    let hash;
    for (const token of log.split('\0')) {
      const value = token.replace(/^\n/, '');
      if (/^[0-9a-f]{40}$/.test(value)) {
        hash = value;
        if (dateByHash.has(hash)) found.add(hash);
      } else if (value.endsWith('.java') && dateByHash.has(hash)) {
        const key = hash + '\0' + value;
        if (seen.has(key)) continue;
        seen.add(key);
        changes.push({ hash, path: value, at: dateByHash.get(hash) });
      }
    }
    if (!changes.length) {
      coverage.push({ project, selected: false, commits: commits.length, commitsFound: found.size,
        reason: 'No Java changes in joined commits' });
      continue;
    }
    const changesByPath = Map.groupBy(changes, change => change.path);
    const changesByTime = changes.map(change => change.at).sort((a, b) => a - b);
    const first = changesByTime[0];
    const last = changesByTime.at(-1);
    const lastAnalysis = lastAnalysisQuery.get(project).last;
    const issues = issuesQuery.all(project);
    const usable = issues.flatMap(issue => {
      const path = issue.component.slice(issue.component.lastIndexOf(':') + 1);
      if (!changesByPath.has(path) || issue.opened === null ||
          (!retainUnresolved && (issue.closeKey || issue.closeDate) && issue.closed === null) ||
          (issue.closed !== null && issue.closed < issue.opened)) return [];
      return [{ ...issue, path }];
    });
    const panel = [];
    const gridWarnings = retainUnresolved ? usable.filter(i => !((i.closeKey || i.closeDate) && i.closed === null)) : usable;
    const observedFrom = gridWarnings.reduce((start, issue) => Math.min(start, issue.opened), Infinity);
    for (let cutoff = Math.ceil(Math.max(first, observedFrom) / day) * day + window;
      cutoff <= lastAnalysis && cutoff + window <= last; cutoff += window) {
      const active = usable.filter(issue => issue.opened <= cutoff &&
        (issue.closed === null || issue.closed > cutoff));
      const observed = active.filter(issue => changesByPath.get(issue.path).some(event => event.at <= cutoff));
      const activeFiles = Map.groupBy(observed, issue => issue.path);
      if (activeFiles.size < 20) continue;
      for (const [path, debts] of activeFiles) {
        const events = changesByPath.get(path);
        panel.push({
          project, date: date(cutoff), path,
          severity: Math.max(...debts.map(issue => severity.get(issue.severity) ?? 0)),
          debtCount: debts.length,
          oldestDebtDays: Math.floor((cutoff - Math.min(...debts.map(issue => issue.opened))) / day),
          pastChanges: events.filter(event => event.at > cutoff - window && event.at <= cutoff).length,
          futureChanges: events.filter(event => event.at > cutoff && event.at <= cutoff + window).length,
        });
      }
    }
    const snapshots = new Set(panel.map(row => row.date)).size;
    const selected = snapshots >= 4 && issues.length > 0 &&
      usable.length >= issues.length / 2 && found.size >= 0.99 * commits.length;
    coverage.push({ project, commits: commits.length, commitsFound: found.size, distinctChanges: changes.length, issues: issues.length,
      matchedIssues: usable.length, snapshots, selected, firstChange: date(first),
      lastChange: date(last), lastAnalysis: lastAnalysis === null ? null : date(lastAnalysis),
      szz: szzQuery.get(project) });
    if (selected) {
      for (const row of panel) rows.push(row);
      const changesByHash = Map.groupBy(changes, change => change.hash);
      const fixByEvent = new Map();
      const delays = [];
      let orderedPairs = 0;
      let pairsSharingJavaPaths = 0;
      for (const { inducing, fix } of szzPairsQuery.all(project)) {
        const inducedAt = dateByHash.get(inducing);
        const fixedAt = dateByHash.get(fix);
        if (inducedAt === undefined || fixedAt === undefined || fixedAt <= inducedAt) continue;
        orderedPairs++;
        delays.push((fixedAt - inducedAt) / day);
        const fixedPaths = new Set(changesByHash.get(fix)?.map(change => change.path));
        const shared = (changesByHash.get(inducing) ?? []).filter(change => fixedPaths.has(change.path));
        if (shared.length) pairsSharingJavaPaths++;
        for (const event of shared) {
          fixByEvent.set(event, Math.min(fixByEvent.get(event) ?? Infinity, fixedAt));
        }
      }
      delays.sort((a, b) => a - b);
      const observedThrough = Math.max(...[...dateByHash].filter(([hash]) => found.has(hash)).map(([, at]) => at));
      const jiraFixes = jiraFixesQuery.all(project);
      const jiraHashes = new Set(jiraFixes.map(row => row.hash).filter(hash => hash && found.has(hash)));
      const jiraPositive = panel.filter(row => {
        const cutoff = Date.parse(row.date) / 1000;
        return changesByPath.get(row.path).some(event =>
          event.at > cutoff && event.at <= cutoff + window && jiraHashes.has(event.hash));
      });
      const followUp = followUpDays.map(days => {
        const lag = days * day;
        const eligible = panel.filter(row => Date.parse(row.date) / 1000 + window + lag <= observedThrough);
        const positive = eligible.filter(row => {
          const cutoff = Date.parse(row.date) / 1000;
          return changesByPath.get(row.path).some(event => event.at > cutoff && event.at <= cutoff + window &&
            (fixByEvent.get(event) ?? Infinity) <= event.at + lag);
        });
        return {
          days, eligibleRows: eligible.length, positiveRows: orderedPairs ? positive.length : null,
          eligibleSnapshots: new Set(eligible.map(row => row.date)).size,
          positiveSnapshots: orderedPairs ? new Set(positive.map(row => row.date)).size : null,
        };
      });
      szzAudit.push({
        project, orderedPairs, pairsSharingJavaPaths, exactPathEvents: fixByEvent.size,
        observedThrough: date(observedThrough),
        delayDays: Object.fromEntries([0.5, 0.9, 0.95].map(q =>
          [q, delays[Math.ceil(q * delays.length) - 1] ?? null])),
        followUp,
        jiraFixProxy: {
          fixedIssues: new Set(jiraFixes.map(row => row.issue)).size,
          issuesWithJoinedHash: new Set(jiraFixes.filter(row => jiraHashes.has(row.hash)).map(row => row.issue)).size,
          commitsWithJavaChanges: [...jiraHashes].filter(hash => changesByHash.has(hash)).length,
          positiveRows: jiraHashes.size ? jiraPositive.length : null,
          positiveSnapshots: jiraHashes.size ? new Set(jiraPositive.map(row => row.date)).size : null,
        },
      });
    }
    if (coverage.filter(record => record.selected).length === limit) break;
  }
} finally {
  db.close();
}
mkdirSync(output, { recursive: true });
writeFileSync(output + '/coverage.json', JSON.stringify(coverage, null, 2));
if (!projectFilter.size && coverage.filter(record => record.selected).length !== limit) {
  throw new Error('Fewer than ' + limit + ' projects met coverage criteria; see ' + output + '/coverage.json');
}
if (!rows.length) throw new Error('No eligible projects; see ' + output + '/coverage.json');
writeFileSync(output + '/panel.json', JSON.stringify(rows));
writeFileSync(output + '/szz-audit.json', JSON.stringify(szzAudit, null, 2));
console.log(JSON.stringify({ rows: rows.length, coverage }, null, 2));
