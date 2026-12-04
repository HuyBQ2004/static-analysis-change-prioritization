import { DatabaseSync } from 'node:sqlite';
import { statSync } from 'node:fs';

const path = process.argv[2] ?? 'data/td_V2.db';
const bytes = statSync(path).size;
if (bytes !== 1542533120) {
  throw new Error(`Expected 1542533120 bytes for release 2.0.1, got ${bytes}`);
}
const database = new DatabaseSync(path, { readOnly: true });
try {
  const tables = database.prepare(
    "SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name"
  ).all();
  const quote = name => '"' + name.replaceAll('"', '""') + '"';
  const schema = Object.fromEntries(tables.map(({ name }) => [
    name, database.prepare(`PRAGMA table_info(${quote(name)})`).all()
      .map(column => [column.name, column.type])
  ]));
  const check = database.prepare("PRAGMA quick_check(1)").get().quick_check;
  if (check !== "ok") throw new Error(check);
  const profile = {
    branchFlags: database.prepare(
      'SELECT IN_MAIN_BRANCH AS flag, COUNT(*) AS count FROM GIT_COMMITS GROUP BY IN_MAIN_BRANCH'
    ).all(),
    commitDates: database.prepare(
      'SELECT COUNT(*) AS total, COUNT(unixepoch(COMMITTER_DATE)) AS valid FROM GIT_COMMITS'
    ).get(),
    javaFileRecords: database.prepare(
      "SELECT COUNT(*) AS total, SUM(instr(FILE, '/') > 0) AS withSlash FROM GIT_COMMITS_CHANGES WHERE FILE LIKE '%.java'"
    ).get(),
    sonarProjects: database.prepare(
      'SELECT COUNT(DISTINCT PROJECT_ID) AS count FROM SONAR_ANALYSIS'
    ).get().count,
    blankAnalysisKeys: database.prepare(
      "SELECT COUNT(*) AS count FROM SONAR_ANALYSIS WHERE COALESCE(ANALYSIS_KEY, '') = ''"
    ).get().count,
    duplicateAnalysisKeys: database.prepare(`
      SELECT COUNT(*) AS count FROM (
        SELECT PROJECT_ID, ANALYSIS_KEY FROM SONAR_ANALYSIS
        WHERE ANALYSIS_KEY <> ''
        GROUP BY PROJECT_ID, ANALYSIS_KEY HAVING COUNT(*) > 1
      )
    `).get().count,
  };
  console.log(JSON.stringify({ bytes, check, schema, profile }, null, 2));
} finally {
  database.close();
}
