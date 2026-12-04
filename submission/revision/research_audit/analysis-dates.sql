-- Run against td_V2.db, release 2.0.1. Dates use the panel's SQLite time conversion.
SELECT a.PROJECT_ID,
       COUNT(*) AS joined_or_unmatched_rows,
       COUNT(DISTINCT a.rowid) AS analysis_rows,
       COUNT(unixepoch(c.COMMITTER_DATE)) AS rows_with_commit_time,
       SUM(unixepoch(a.DATE) = unixepoch(c.COMMITTER_DATE)) AS equal_to_second
FROM SONAR_ANALYSIS AS a
LEFT JOIN GIT_COMMITS AS c
  ON c.PROJECT_ID = a.PROJECT_ID AND c.COMMIT_HASH = a.REVISION
WHERE a.ANALYSIS_KEY <> ''
  AND a.PROJECT_ID IN (
    'org.apache:dbutils', 'org.apache:commons-fileupload', 'org.apache:commons-exec',
    'org.apache:codec', 'org.apache:archiva', 'org.apache:httpcore', 'org.apache:zookeeper',
    'org.apache:bcel', 'org.apache:collections', 'org.apache:commons-cli',
    'org.apache:commons-io', 'org.apache:commons-jexl', 'org.apache:net'
  )
GROUP BY a.PROJECT_ID
ORDER BY a.PROJECT_ID;
